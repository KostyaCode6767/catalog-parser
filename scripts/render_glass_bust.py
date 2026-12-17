import json
import math
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
MESH_PATH = BASE_DIR / "data" / ".cache" / "david.stl.glb"


MESH_URL = "https://raw.githubusercontent.com/jirenmaa/david-3d-head/HEAD/public/models/david.stl.glb"


def ensure_mesh(path: Path) -> None:
    if path.exists():
        return
    import urllib.request

    path.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(MESH_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as response:
        path.write_bytes(response.read())


def load_glb_triangles(path: Path) -> np.ndarray:
    ensure_mesh(path)
    data = path.read_bytes()
    chunk_len, chunk_type = struct.unpack_from("<I4s", data, 12)
    gltf = json.loads(data[20 : 20 + chunk_len].decode("utf-8"))
    bin_offset = 20 + chunk_len + 8

    pos_acc_idx = gltf["meshes"][0]["primitives"][0]["attributes"]["POSITION"]
    acc = gltf["accessors"][pos_acc_idx]
    view = gltf["bufferViews"][acc["bufferView"]]
    start = bin_offset + view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    positions = np.frombuffer(data, dtype="<f4", count=count * 3, offset=start).reshape(-1, 3).astype(np.float64)
    return positions.reshape(-1, 3, 3)


def normalize_mesh(tris: np.ndarray) -> np.ndarray:
    flat = tris.reshape(-1, 3)
    mn, mx = flat.min(axis=0), flat.max(axis=0)
    center = (mn + mx) / 2.0
    scale = (mx - mn).max()
    out = (tris - center) / scale
    out[:, :, 1] -= out[:, :, 1].min()

    volume = np.einsum("ij,ij->i", out[:, 0], np.cross(out[:, 1], out[:, 2])).sum() / 6.0
    if volume < 0:
        out = out[:, [0, 2, 1], :]
    return out


def rotation_matrix(rx: float, ry: float, rz: float = 0.0) -> np.ndarray:
    ax, ay, az = math.radians(rx), math.radians(ry), math.radians(rz)
    Rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    Ry = np.array([[math.cos(ay), 0, math.sin(ay)], [0, 1, 0], [-math.sin(ay), 0, math.cos(ay)]])
    Rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def compute_vertex_normals(tris: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    flat = tris.reshape(-1, 3)
    keys = np.round(flat, decimals=5)
    unique, inverse = np.unique(keys, axis=0, return_inverse=True)

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    face_n = np.cross(v1 - v0, v2 - v0)
    lengths = np.linalg.norm(face_n, axis=1, keepdims=True)
    face_n = face_n / np.maximum(lengths, 1e-12)

    vn = np.zeros((len(unique), 3), dtype=np.float64)
    inv = inverse.reshape(-1, 3)
    for k in range(3):
        np.add.at(vn, inv[:, k], face_n)
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    return unique, vn


def rasterize(
    tris: np.ndarray,
    vn: np.ndarray,
    inv_idx: np.ndarray,
    width: int,
    height: int,
    scale: float,
    center_x: float,
    base_y: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    zbuf = np.full((height, width), np.inf, dtype=np.float64)
    nbuf = np.zeros((height, width, 3), dtype=np.float64)
    pbuf = np.zeros((height, width, 3), dtype=np.float64)

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]
    n0, n1, n2 = vn[inv_idx[:, 0]], vn[inv_idx[:, 1]], vn[inv_idx[:, 2]]

    sx = tris[:, :, 0] * scale + center_x
    sy = -tris[:, :, 1] * scale + base_y
    sz = -tris[:, :, 2]

    xmin = np.maximum(0, np.floor(sx.min(axis=1)).astype(int))
    xmax = np.minimum(width - 1, np.ceil(sx.max(axis=1)).astype(int))
    ymin = np.maximum(0, np.floor(sy.min(axis=1)).astype(int))
    ymax = np.minimum(height - 1, np.ceil(sy.max(axis=1)).astype(int))

    denom = (sy[:, 1] - sy[:, 2]) * (sx[:, 0] - sx[:, 2]) + (sx[:, 2] - sx[:, 1]) * (sy[:, 0] - sy[:, 2])
    valid = np.abs(denom) > 1e-9

    for i in np.nonzero(valid)[0]:
        x0, x1 = xmin[i], xmax[i]
        y0, y1 = ymin[i], ymax[i]
        if x0 > x1 or y0 > y1:
            continue

        xs = np.arange(x0, x1 + 1) + 0.5
        ys = np.arange(y0, y1 + 1) + 0.5
        gx, gy = np.meshgrid(xs, ys)

        d = denom[i]
        w0 = ((sy[i, 1] - sy[i, 2]) * (gx - sx[i, 2]) + (sx[i, 2] - sx[i, 1]) * (gy - sy[i, 2])) / d
        w1 = ((sy[i, 2] - sy[i, 0]) * (gx - sx[i, 2]) + (sx[i, 0] - sx[i, 2]) * (gy - sy[i, 2])) / d
        w2 = 1.0 - w0 - w1

        mask = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not mask.any():
            continue

        z = w0 * sz[i, 0] + w1 * sz[i, 1] + w2 * sz[i, 2]
        sub_z = zbuf[y0 : y1 + 1, x0 : x1 + 1]
        closer = mask & (z < sub_z)
        if not closer.any():
            continue

        sub_z[closer] = z[closer]
        nx = w0 * n0[i, 0] + w1 * n1[i, 0] + w2 * n2[i, 0]
        ny = w0 * n0[i, 1] + w1 * n1[i, 1] + w2 * n2[i, 1]
        nz = w0 * n0[i, 2] + w1 * n1[i, 2] + w2 * n2[i, 2]

        sub_n = nbuf[y0 : y1 + 1, x0 : x1 + 1]
        sub_n[closer, 0] = nx[closer]
        sub_n[closer, 1] = ny[closer]
        sub_n[closer, 2] = nz[closer]

        sub_p = pbuf[y0 : y1 + 1, x0 : x1 + 1]
        for axis in range(3):
            pv = w0 * v0[i, axis] + w1 * v1[i, axis] + w2 * v2[i, axis]
            sub_p[closer, axis] = pv[closer]

    return zbuf, nbuf, pbuf


def make_neon_ring_background(width: int, height: int, center: tuple[float, float], radius: float) -> np.ndarray:
    yy, xx = np.mgrid[0:height, 0:width].astype(np.float64)
    cx, cy = center
    dist = np.hypot(xx - cx, yy - cy)

    bg = np.zeros((height, width, 3), dtype=np.float64)
    bg[:] = (6.0, 8.0, 12.0)

    ring_core = np.exp(-((dist - radius) / 3.2) ** 2)
    ring_glow = np.exp(-((dist - radius) / 28.0) ** 2) * 0.35
    ring_soft = np.exp(-((dist - radius) / 85.0) ** 2) * 0.12

    bg += ring_core[..., None] * np.array([235.0, 240.0, 250.0])
    bg += ring_glow[..., None] * np.array([160.0, 180.0, 220.0])
    bg += ring_soft[..., None] * np.array([70.0, 110.0, 180.0])

    orange_amb = np.exp(-(((xx - width * 0.12) / (width * 0.5)) ** 2 + ((yy - height * 0.15) / (height * 0.5)) ** 2))
    blue_amb = np.exp(-(((xx - width * 0.92) / (width * 0.45)) ** 2 + ((yy - height * 0.85) / (height * 0.5)) ** 2))
    bg += orange_amb[..., None] * np.array([38.0, 14.0, 4.0])
    bg += blue_amb[..., None] * np.array([6.0, 18.0, 42.0])
    return bg


def studio_environment(directions: np.ndarray) -> np.ndarray:
    dx, dy, dz = directions[..., 0], directions[..., 1], directions[..., 2]

    key = np.clip(-dx * 0.55 + dy * 0.75 + dz * 0.35, 0.0, 1.0) ** 3.5
    rim_blue = np.clip(dx * 0.75 - dy * 0.45 + dz * 0.3, 0.0, 1.0) ** 3.0
    top_strip = np.exp(-((dy - 0.72) / 0.16) ** 2) * np.clip(-dx * 0.5 + 0.6, 0.0, 1.0)
    bottom_strip = np.exp(-((dy + 0.65) / 0.2) ** 2) * np.clip(dx * 0.6 + 0.4, 0.0, 1.0)

    env = np.zeros_like(directions)
    env[:] = (22.0, 26.0, 34.0)
    env += key[..., None] * np.array([210.0, 150.0, 105.0])
    env += rim_blue[..., None] * np.array([60.0, 140.0, 255.0])
    env += top_strip[..., None] * np.array([255.0, 244.0, 232.0]) * 1.4
    env += bottom_strip[..., None] * np.array([70.0, 150.0, 255.0]) * 1.3
    return env


def refract_vec(incident: np.ndarray, normal: np.ndarray, eta: float) -> np.ndarray:
    cos_i = -np.sum(incident * normal, axis=-1, keepdims=True)
    sin2_t = eta * eta * (1.0 - cos_i * cos_i)
    cos_t = np.sqrt(np.maximum(0.0, 1.0 - sin2_t))
    return eta * incident + (eta * cos_i - cos_t) * normal


def shade_glass(
    zbuf: np.ndarray,
    nbuf: np.ndarray,
    pbuf: np.ndarray,
    bg: np.ndarray,
) -> Image.Image:
    height, width = zbuf.shape
    hit = np.isfinite(zbuf)

    normals = nbuf[hit]
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    view = np.tile(np.array([0.0, 0.0, 1.0]), (normals.shape[0], 1))
    ndotv = np.clip(np.sum(normals * view, axis=1), 0.0, 1.0)

    incident = -view
    refl = incident - 2.0 * np.sum(incident * normals, axis=1, keepdims=True) * normals
    refl_color = studio_environment(refl)

    fresnel = 0.05 + 0.95 * (1.0 - ndotv) ** 4.2

    yy, xx = np.nonzero(hit)
    thickness = 0.35 + 0.65 * (1.0 - ndotv)
    shift_scale = 34.0 * thickness

    channels = []
    for ior in (1.44, 1.46, 1.49):
        refr = refract_vec(incident, normals, 1.0 / ior)
        sx = np.clip((xx + refr[:, 0] * shift_scale).astype(int), 0, width - 1)
        sy = np.clip((yy - refr[:, 1] * shift_scale).astype(int), 0, height - 1)
        channels.append(bg[sy, sx])

    refr_color = np.stack(
        [channels[0][:, 0], channels[1][:, 1], channels[2][:, 2]], axis=1
    )
    absorption = np.exp(-(1.0 - ndotv)[:, None] * np.array([1.8, 1.5, 1.2]))
    glass_tint = np.array([0.34, 0.38, 0.46]) + absorption * 0.65
    refr_color = refr_color * glass_tint * 1.6

    light_dir = np.array([-0.45, 0.65, 0.62])
    light_dir /= np.linalg.norm(light_dir)
    half_vec = light_dir + view
    half_vec /= np.linalg.norm(half_vec)
    ndoth = np.clip(np.sum(normals * half_vec, axis=1), 0.0, 1.0)
    spec = ndoth ** 36.0
    sheen = ndoth ** 8.0

    fill_dir = np.array([0.55, 0.05, 0.83])
    fill_dir /= np.linalg.norm(fill_dir)
    half_f = fill_dir + view
    half_f /= np.linalg.norm(half_f)
    spec_f = np.clip(np.sum(normals * half_f, axis=1), 0.0, 1.0) ** 24.0

    blue_dir = np.array([0.75, -0.35, 0.55])
    blue_dir /= np.linalg.norm(blue_dir)
    half_b = blue_dir + view
    half_b /= np.linalg.norm(half_b)
    spec_b = np.clip(np.sum(normals * half_b, axis=1), 0.0, 1.0) ** 28.0

    color = (
        fresnel[:, None] * refl_color * 1.45
        + (1.0 - fresnel[:, None]) * refr_color
        + sheen[:, None] * np.array([110.0, 85.0, 68.0]) * 0.55
        + spec[:, None] * np.array([255.0, 244.0, 232.0]) * 1.25
        + spec_f[:, None] * np.array([190.0, 205.0, 230.0]) * 0.55
        + spec_b[:, None] * np.array([100.0, 165.0, 255.0]) * 0.85
    )

    edge_alpha = np.clip(0.78 + fresnel * 0.35 + spec * 0.3 + spec_b * 0.25, 0.0, 1.0)
    out = np.zeros((height, width, 4), dtype=np.float64)
    out[hit, :3] = np.clip(color, 0.0, 255.0)
    out[hit, 3] = edge_alpha * 255.0

    img = Image.fromarray(out.astype(np.uint8), mode="RGBA")
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(0.6))
    img.putalpha(alpha)
    return img


def render_bust(
    mesh_path: Path = MESH_PATH,
    width: int = 900,
    height: int = 1020,
    rot_y: float = -28.0,
    rot_x: float = -3.0,
    ss: int = 2,
) -> Image.Image:
    tris = normalize_mesh(load_glb_triangles(mesh_path))
    rot = rotation_matrix(rot_x, rot_y)
    tris = tris @ rot.T

    vertices, vn = compute_vertex_normals(tris)
    _, inv_idx = np.unique(np.round(tris.reshape(-1, 3), decimals=5), axis=0, return_inverse=True)
    inv_idx = inv_idx.reshape(-1, 3)

    W, H = width * ss, height * ss
    scale = W * 0.86
    zbuf, nbuf, pbuf = rasterize(
        tris,
        vn,
        inv_idx,
        W,
        H,
        scale=scale,
        center_x=W * 0.5,
        base_y=H * 0.985,
    )

    bg = make_neon_ring_background(
        W,
        H,
        center=(W * 0.5, H * 0.36),
        radius=W * 0.40,
    )
    bust = shade_glass(zbuf, nbuf, pbuf, bg)

    ring_only = np.clip(bg - np.array([6.0, 8.0, 12.0]), 0.0, 255.0)
    ring_alpha = np.clip(ring_only.max(axis=2) * 1.1, 0, 255).astype(np.uint8)
    ring_rgba = np.dstack([np.clip(bg * 1.05, 0, 255).astype(np.uint8), ring_alpha])
    ring_img = Image.fromarray(ring_rgba, mode="RGBA")

    composite = Image.alpha_composite(ring_img, bust)
    return composite.resize((width, height), Image.Resampling.LANCZOS)


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    bust = render_bust()
    out = ASSETS_DIR / "glass_bust.webp"
    bust.save(out, format="WEBP", quality=90, method=6)
    preview = Image.new("RGBA", bust.size, (8, 8, 10, 255))
    preview = Image.alpha_composite(preview, bust)
    preview.convert("RGB").save(BASE_DIR / "data" / "_sculpt" / "bust_preview.png")
    print(f"Saved {out} ({out.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
