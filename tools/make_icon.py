"""Draws the integration icon (own artwork, not the kitafino logo).

Usage: python tools/make_icon.py
Writes custom_components/kitafino/brand/icon.png (256 px) and icon@2x.png (512 px).
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

S = 2048  # working size, downsampled for anti-aliasing
ORANGE = (240, 138, 36, 255)
GREEN = (76, 160, 60, 255)
WHITE = (255, 255, 255, 255)
CLEAR = (0, 0, 0, 0)


def u(value: float) -> int:
    """Scale from a 1024 grid to the working size."""
    return round(value * S / 1024)


def draw() -> Image.Image:
    img = Image.new("RGBA", (S, S), CLEAR)
    d = ImageDraw.Draw(img)

    # plate
    d.ellipse((u(32), u(32), u(992), u(992)), fill=ORANGE)

    # fork
    for x in (268, 330, 392):
        d.rounded_rectangle((u(x - 15), u(215), u(x + 15), u(430)), radius=u(15), fill=WHITE)
    d.rounded_rectangle((u(253), u(370), u(407), u(480)), radius=u(55), fill=WHITE)
    d.rounded_rectangle((u(306), u(430), u(354), u(780)), radius=u(24), fill=WHITE)

    # knife
    d.pieslice((u(410), u(215), u(630), u(905)), start=270, end=360, fill=WHITE)
    d.rounded_rectangle((u(520), u(520), u(570), u(780)), radius=u(24), fill=WHITE)

    # balance badge
    cx, cy, r = u(790), u(790), u(190)
    d.ellipse((cx - r - u(26), cy - r - u(26), cx + r + u(26), cy + r + u(26)), fill=CLEAR)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GREEN)
    font = ImageFont.truetype("arialbd.ttf", u(270))
    box = d.textbbox((0, 0), "€", font=font)
    d.text(
        (cx - (box[0] + box[2]) / 2, cy - (box[1] + box[3]) / 2),
        "€",
        font=font,
        fill=WHITE,
    )
    return img


def main() -> None:
    out = Path(__file__).resolve().parent.parent / "custom_components" / "kitafino" / "brand"
    out.mkdir(parents=True, exist_ok=True)
    img = draw()
    img.resize((256, 256), Image.LANCZOS).save(out / "icon.png", optimize=True)
    img.resize((512, 512), Image.LANCZOS).save(out / "icon@2x.png", optimize=True)
    print("written to", out)


if __name__ == "__main__":
    main()
