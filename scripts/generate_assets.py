from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"

BG_TILE = (17, 17, 19, 255)
BORDER_TILE = (63, 63, 70, 255)
ORANGE = (249, 115, 22, 255)
ORANGE_LIGHT = (251, 146, 60, 255)
WHITE = (248, 250, 252, 255)
BLUE = (96, 165, 250, 255)


def _rounded_bar(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float], radius: float, fill) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill)


def render_logo(size: int = 256) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))

    glow = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((s * 0.22, s * 0.18, s * 0.88, s * 0.84), fill=(249, 115, 22, 90))
    glow = glow.filter(ImageFilter.GaussianBlur(s * 0.09))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    margin = int(s * 0.06)
    draw.rounded_rectangle(
        (margin, margin, s - margin, s - margin),
        radius=int(s * 0.22),
        fill=BG_TILE,
        outline=BORDER_TILE,
        width=max(2, int(s * 0.012)),
    )

    bar_w = s * 0.11
    gap = s * 0.07
    x0 = s * 0.24
    base_y = s * 0.72
    heights = [s * 0.18, s * 0.30, s * 0.44]
    for i, h in enumerate(heights):
        left = x0 + i * (bar_w + gap)
        _rounded_bar(
            draw,
            (left, base_y - h, left + bar_w, base_y),
            radius=bar_w * 0.28,
            fill=ORANGE if i == 2 else (82, 82, 91, 255),
        )

    pts = [
        (x0 + bar_w * 0.5, base_y - heights[0] - s * 0.06),
        (x0 + bar_w + gap + bar_w * 0.5, base_y - heights[1] - s * 0.08),
        (x0 + 2 * (bar_w + gap) + bar_w * 0.5, base_y - heights[2] - s * 0.09),
    ]
    line_w = max(3, int(s * 0.035))
    draw.line(pts, fill=WHITE, width=line_w, joint="curve")

    tip_x, tip_y = pts[-1]
    head = s * 0.09
    draw.polygon(
        [
            (tip_x + head * 0.35, tip_y - head * 0.35),
            (tip_x - head * 0.75, tip_y - head * 0.25),
            (tip_x - head * 0.25, tip_y + head * 0.75),
        ],
        fill=WHITE,
    )

    for px, py in pts[:-1]:
        r = line_w * 0.75
        draw.ellipse((px - r, py - r, px + r, py + r), fill=WHITE)

    dot_r = s * 0.045
    dot_x, dot_y = s * 0.74, s * 0.28
    draw.ellipse((dot_x - dot_r, dot_y - dot_r, dot_x + dot_r, dot_y + dot_r), fill=BLUE)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    logo = render_logo(256)
    logo.save(ASSETS_DIR / "logo.png")
    logo.save(
        ASSETS_DIR / "app_icon.ico",
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Saved {ASSETS_DIR / 'logo.png'} and {ASSETS_DIR / 'app_icon.ico'}")


if __name__ == "__main__":
    main()
