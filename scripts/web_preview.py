"""Images d'aperçu pour le partage de liens (Open Graph), à partir d'une capture du jeu.

Usage :
    python scripts/web_preview.py [output/doc_renders/godot_rtin_a.png]

Écrit :
    output/web/preview.jpg        1200 × 630, og:image de la version web (build_web.sh)
    output/social_preview.jpg     1280 × 640, aperçu du dépôt GitHub (à déposer à la main :
                                  Settings → General → Social preview ; pas d'API)

La capture (doc_godot.gd, vue du mont Ross sans interface) est recadrée au format, en
gardant le bas (le relief) ; titre et sous-titre sont posés dans le ciel, avec une ombre
douce pour rester lisibles sur les miniatures.
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FONT_BOLD = "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
FONT_REGULAR = "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"

TITLE = "Kerguelen 3D"
SUBTITLE = "Le relief réel de l'archipel, à survoler"
BADGE = "Jouable dans le navigateur"   # précédé d'un triangle « lecture » dessiné


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:  # pas de Noto : police par défaut de Pillow
        return ImageFont.load_default(size)


def crop_to(im: Image.Image, w: int, h: int) -> Image.Image:
    """Recadre au rapport w / h en gardant le bas et le centre, puis redimensionne."""
    sw, sh = im.size
    if sw / sh > w / h:
        cw = round(sh * w / h)
        x0 = (sw - cw) // 2
        im = im.crop((x0, 0, x0 + cw, sh))
    else:
        ch = round(sw * h / w)
        im = im.crop((0, sh - ch, sw, sh))
    return im.resize((w, h), Image.LANCZOS)


def compose(src: Image.Image, w: int, h: int) -> Image.Image:
    im = crop_to(src.convert("RGB"), w, h)
    s = h / 630                                   # échelle des textes
    x, y = round(56 * s), round(44 * s)
    f_title = font(FONT_BOLD, round(84 * s))
    f_sub = font(FONT_REGULAR, round(36 * s))
    f_badge = font(FONT_BOLD, round(28 * s))

    # ombre : textes en noir sur un calque flouté
    shadow = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(shadow)
    d.text((x, y), TITLE, font=f_title, fill=200)
    ty = y + f_title.getbbox(TITLE)[3] + round(10 * s)
    d.text((x, ty), SUBTITLE, font=f_sub, fill=200)
    shadow = shadow.filter(ImageFilter.GaussianBlur(8 * s))
    im.paste((10, 20, 35), (0, 0), shadow)

    d = ImageDraw.Draw(im)
    d.text((x, y), TITLE, font=f_title, fill=(255, 255, 255))
    d.text((x, ty), SUBTITLE, font=f_sub, fill=(235, 242, 250))

    # pastille en bas à droite
    bx0, by0, bx1, by1 = d.textbbox((0, 0), BADGE, font=f_badge)
    pad_x, pad_y = round(22 * s), round(12 * s)
    tri = round(20 * s)                           # côté du triangle, et espace après
    bw, bh = bx1 - bx0 + 2 * pad_x + 2 * tri, by1 - by0 + 2 * pad_y
    px, py = w - bw - round(40 * s), h - bh - round(36 * s)
    pill = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle(
        (px, py, px + bw, py + bh), radius=bh // 2, fill=(20, 32, 48, 215))
    im.paste(pill, (0, 0), pill)
    gold = (255, 214, 102)
    cy, tx = py + bh / 2, px + pad_x
    d.polygon([(tx, cy - tri / 2), (tx, cy + tri / 2), (tx + tri * 0.87, cy)], fill=gold)
    d.text((tx + 2 * tri - bx0, py + pad_y - by0), BADGE, font=f_badge, fill=gold)
    return im


def main() -> None:
    src = Image.open(sys.argv[1] if len(sys.argv) > 1
                     else ROOT / "output/doc_renders/godot_rtin_a.png")
    out = ROOT / "output/web/preview.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    compose(src, 1200, 630).save(out, quality=88, optimize=True, progressive=True)
    compose(src, 1280, 640).save(ROOT / "output/social_preview.jpg", quality=90, optimize=True)
    print(f"{out.relative_to(ROOT)}, output/social_preview.jpg")


if __name__ == "__main__":
    main()
