import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"

WIDTH = 1920
HEIGHT = 1200
ORANGE = (249, 115, 22)
BLUE = (59, 130, 246)
WHITE = (226, 232, 240)


def _make_glass_orb(radius: int, intensity: float = 1.0) -> Image.Image:
    pad = int(radius * 0.9)
    size = (radius + pad) * 2
    cx = cy = size / 2
    r = float(radius)

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse(
        (cx - r * 1.05, cy - r * 1.05, cx + r * 1.05, cy + r * 1.05),
        outline=(*ORANGE, int(110 * intensity)),
        width=int(r * 0.16),
    )
    glow = glow.filter(ImageFilter.GaussianBlur(r * 0.16))

    blue_glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(blue_glow)
    bd.ellipse(
        (cx - r * 1.02, cy - r * 0.92, cx + r * 1.08, cy + r * 1.08),
        outline=(*BLUE, int(120 * intensity)),
        width=int(r * 0.14),
    )
    blue_glow = blue_glow.filter(ImageFilter.GaussianBlur(r * 0.14))

    body = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    body_px = body.load()
    for y in range(size):
        dy = y - cy
        for x in range(size):
            dx = x - cx
            dist = math.hypot(dx, dy)
            if dist > r:
                continue

            nx, ny = dx / r, dy / r
            nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))

            rim = max(0.0, (dist / r - 0.86) / 0.14) ** 1.6
            light_dir = (-nx * 0.75 - ny * 0.65)
            blue_dir = (nx * 0.65 + ny * 0.75)

            orange_w = rim * max(0.0, light_dir) * 1.5
            blue_w = rim * max(0.0, blue_dir) * 1.4
            white_w = rim * max(0.0, -light_dir - 0.2) * 0.35

            base_r = 13 + 10 * nz
            base_g = 15 + 12 * nz
            base_b = 22 + 18 * nz

            red = min(255, int(base_r + ORANGE[0] * orange_w * intensity + BLUE[0] * blue_w * 0.6 * intensity + 255 * white_w))
            green = min(255, int(base_g + ORANGE[1] * orange_w * intensity + BLUE[1] * blue_w * 0.8 * intensity + 255 * white_w))
            blue = min(255, int(base_b + ORANGE[2] * orange_w * intensity + BLUE[2] * blue_w * intensity + 255 * white_w))

            spec = max(0.0, (-nx * 0.6 - ny * 0.8) - 0.75) * 4.0 * nz
            red = min(255, int(red + 180 * spec))
            green = min(255, int(green + 190 * spec))
            blue = min(255, int(blue + 210 * spec))

            alpha = int(235 * (0.55 + 0.45 * nz))
            body_px[x, y] = (red, green, blue, alpha)

    ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rd.arc(
        (cx - r, cy - r, cx + r, cy + r),
        start=135,
        end=265,
        fill=(*ORANGE, int(220 * intensity)),
        width=max(2, int(r * 0.018)),
    )
    rd.arc(
        (cx - r, cy - r, cx + r, cy + r),
        start=-45,
        end=85,
        fill=(*BLUE, int(220 * intensity)),
        width=max(2, int(r * 0.018)),
    )
    ring = ring.filter(ImageFilter.GaussianBlur(r * 0.012))

    out = Image.alpha_composite(glow, blue_glow)
    out = Image.alpha_composite(out, body)
    out = Image.alpha_composite(out, ring)
    return out


def build_background() -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT))
    px = img.load()
    for y in range(HEIGHT):
        t = y / HEIGHT
        for x in range(WIDTH):
            tx = x / WIDTH
            px[x, y] = (
                int(7 + 4 * t + 2 * tx),
                int(8 + 6 * t + 2 * tx),
                int(11 + 12 * t + 4 * tx),
            )

    grid = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grid)
    for x in range(0, WIDTH, 160):
        gd.line((x, 0, x, HEIGHT), fill=(255, 255, 255, 7), width=1)
    img = Image.alpha_composite(img.convert("RGBA"), grid)

    bust_path = ASSETS_DIR / "glass_bust.webp"
    if bust_path.exists():
        bust = Image.open(bust_path).convert("RGBA")
        bust_w = 960
        bust_h = int(bust.height * (bust_w / bust.width))
        bust = bust.resize((bust_w, bust_h), Image.Resampling.LANCZOS)
        from PIL import ImageEnhance

        bust = ImageEnhance.Brightness(bust).enhance(1.35)

        bust_glow = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        gd = ImageDraw.Draw(bust_glow)
        gd.ellipse(
            (WIDTH * 0.68, HEIGHT * 0.12, WIDTH * 1.08, HEIGHT * 0.78),
            fill=(40, 90, 200, 36),
        )
        bust_glow = bust_glow.filter(ImageFilter.GaussianBlur(90))
        img = Image.alpha_composite(img, bust_glow)
        img.alpha_composite(bust, (int(WIDTH * 0.60), 20))
    else:
        ring_layer = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ring_layer)
        ring_box = (WIDTH * 0.62, -HEIGHT * 0.28, WIDTH * 1.02, HEIGHT * 0.42)
        rd.ellipse(ring_box, outline=(226, 232, 240, 38), width=10)
        ring_layer = ring_layer.filter(ImageFilter.GaussianBlur(6))
        img = Image.alpha_composite(img, ring_layer)

        orb_main = _make_glass_orb(radius=270, intensity=1.45)
        img.alpha_composite(orb_main, (int(WIDTH * 0.86 - 270 * 1.9), int(HEIGHT * 0.22 - 270 * 1.9)))

    vignette = Image.new("L", (WIDTH, HEIGHT), 0)
    vp = vignette.load()
    center_x = WIDTH * 0.42
    half_content = 520
    fade_end = WIDTH * 0.78
    for y in range(HEIGHT):
        for x in range(WIDTH):
            dist_center = abs(x - center_x)
            if dist_center < half_content:
                factor = 0.62
            else:
                edge_t = min(1.0, (dist_center - half_content) / (fade_end - half_content))
                factor = 0.62 * (1.0 - edge_t * 0.88)
            vp[x, y] = int(255 * factor)

    dark_overlay = Image.new("RGBA", (WIDTH, HEIGHT), (5, 6, 9, 255))
    img = Image.composite(dark_overlay, img, vignette)

    return img.convert("RGB")


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    bg = build_background()
    out_path = ASSETS_DIR / "bg_art.webp"
    bg.save(out_path, format="WEBP", quality=84, method=6)
    print(f"Saved {out_path} ({out_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
