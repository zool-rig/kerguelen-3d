"""Icônes des familles de toponymes pour Godot, dessinées au QPainter (PySide6).

    python scripts/make_icons.py [--size 128] [--out godot/assets/icons]

Une pastille par famille (Peaks, Relief, Glaciers… comme dans names_to_usd.py) :
disque de la couleur de la famille, liseré sombre, pictogramme blanc. Écrit
<out>/<Famille>.png (RGBA, fond transparent), plus eye_open.png / eye_closed.png
(œil blanc à contour sombre, sans pastille, pour l'état visible / caché), player.png
(flèche de la caméra sur la minimap, pointe vers le haut = nord), map_marker.png et
map_marker_outline.png (épingle du lieu marqué sur la minimap : corps blanc à teinter,
liserés à superposer), et affiche le dictionnaire des couleurs
en GDScript, à coller dans place_labels.gd pour teinter les textes de la même couleur.

Les pictogrammes sont décrits dans un repère 0–100 (centre en 50, 50), mis à
l'échelle de --size : on peut les agrandir sans retoucher les tracés.
"""

import argparse
import math
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")  # pas d'affichage nécessaire

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QGuiApplication, QImage, QPainter,
                           QPainterPath, QPen, QPolygonF)

ROOT = Path(__file__).resolve().parent.parent

COLORS = {
    "Peaks": "#8d5b34",
    "Relief": "#a3826a",
    "Glaciers": "#5fb8dc",
    "Islands": "#3e8e5e",
    "Coast": "#d29a32",
    "Sea": "#1f4e8c",
    "Lakes": "#3a8dde",
    "Rivers": "#2aa3b5",
    "Places": "#c0392b",
    "Land": "#76a83a",
    "Other": "#808080",
}

WHITE = QColor("white")


def poly(*pts):
    return QPolygonF([QPointF(x, y) for x, y in pts])


def wave(p, y, x0=24, x1=76, amp=4, periods=2):
    """Ligne ondulée horizontale (vagues, rivières)."""
    path = QPainterPath(QPointF(x0, y))
    steps = 24
    for k in range(1, steps + 1):
        x = x0 + (x1 - x0) * k / steps
        path.lineTo(x, y - amp * math.sin(2 * math.pi * periods * k / steps))
    p.drawPath(path)


# --- Pictogrammes : p est déjà dans le repère 0–100, plume blanche ----------------

def peaks(p):
    p.setBrush(WHITE)
    p.drawPolygon(poly((18, 74), (42, 30), (66, 74)))
    p.drawPolygon(poly((46, 74), (64, 44), (82, 74)))
    # limite des neiges sur le grand : ligne brisée en couleur de fond
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(p.background().color(), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPolyline(poly((33, 47), (37, 51), (41, 46), (45, 51), (51, 46)))


def relief(p):
    # deux collines et un col
    path = QPainterPath(QPointF(16, 72))
    path.cubicTo(28, 34, 40, 34, 50, 56)
    path.cubicTo(60, 30, 74, 30, 84, 72)
    path.closeSubpath()
    p.setBrush(WHITE)
    p.drawPath(path)


def glaciers(p):
    pen = QPen(WHITE, 6, Qt.SolidLine, Qt.RoundCap)
    p.setPen(pen)
    for k in range(3):
        a = math.pi / 2 + k * math.pi / 3
        dx, dy = 30 * math.cos(a), 30 * math.sin(a)
        p.drawLine(QPointF(50 - dx, 50 - dy), QPointF(50 + dx, 50 + dy))
        for s in (1, -1):  # petites branches aux deux bouts
            ex, ey = 50 + s * dx * 0.62, 50 + s * dy * 0.62
            for t in (0.5, -0.5):
                b = a + t if s > 0 else a + math.pi + t
                p.drawLine(QPointF(ex, ey), QPointF(ex + 11 * math.cos(b), ey + 11 * math.sin(b)))


def islands(p):
    p.setBrush(WHITE)
    path = QPainterPath(QPointF(20, 62))
    path.cubicTo(30, 36, 70, 36, 80, 62)
    path.closeSubpath()
    p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(WHITE, 5, Qt.SolidLine, Qt.RoundCap))
    wave(p, 74, amp=3, periods=3)


def coast(p):
    # phare : tour, galerie, lanterne
    p.setBrush(WHITE)
    p.drawPolygon(poly((40, 80), (44, 40), (56, 40), (60, 80)))
    p.drawRect(QRectF(38, 34, 24, 6))
    p.drawPolygon(poly((43, 34), (50, 22), (57, 34)))
    p.setBrush(p.background())
    p.setPen(Qt.NoPen)
    p.drawRect(QRectF(42.5, 54, 15, 6))


def sea(p):
    pen = QPen(WHITE, 6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(50, 25), 6, 6)           # anneau
    p.drawLine(QPointF(50, 31), QPointF(50, 78))   # verge
    p.drawLine(QPointF(38, 40), QPointF(62, 40))   # jas
    arc = QPainterPath(QPointF(24, 58))
    arc.quadTo(28, 80, 50, 78)
    arc.quadTo(72, 80, 76, 58)
    p.drawPath(arc)                                # bras
    p.drawLine(QPointF(24, 58), QPointF(20, 64))
    p.drawLine(QPointF(76, 58), QPointF(80, 64))


def lakes(p):
    path = QPainterPath(QPointF(50, 18))
    path.cubicTo(58, 34, 72, 46, 72, 60)
    path.cubicTo(72, 73, 62, 82, 50, 82)
    path.cubicTo(38, 82, 28, 73, 28, 60)
    path.cubicTo(28, 46, 42, 34, 50, 18)
    p.setBrush(WHITE)
    p.drawPath(path)


def rivers(p):
    p.setPen(QPen(WHITE, 6, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    for y in (36, 52, 68):
        wave(p, y, x0=22, x1=78, amp=5, periods=1.5)


def places(p):
    p.setBrush(WHITE)
    p.drawPolygon(poly((20, 50), (50, 22), (80, 50), (72, 50), (72, 78),
                       (28, 78), (28, 50)))
    p.setBrush(p.background())
    p.setPen(Qt.NoPen)
    p.drawRect(QRectF(44, 58, 12, 20))             # porte


def land(p):
    p.setPen(QPen(WHITE, 5, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    for cx in (32, 50, 68):
        for dx, top in ((-8, 46), (0, 34), (8, 46)):
            blade = QPainterPath(QPointF(cx, 74))
            blade.quadTo(cx + dx * 0.2, 58, cx + dx, top + (0 if cx == 50 else 8))
            p.drawPath(blade)


def other(p):
    p.setBrush(WHITE)
    p.drawEllipse(QPointF(50, 50), 14, 14)


GLYPHS = {"Peaks": peaks, "Relief": relief, "Glaciers": glaciers, "Islands": islands,
          "Coast": coast, "Sea": sea, "Lakes": lakes, "Rivers": rivers,
          "Places": places, "Land": land, "Other": other}


def draw_icon(family, size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 100, size / 100)

    color = QColor(COLORS[family])
    # pastille : disque coloré + liseré sombre (lisible sur neige comme sur mer)
    p.setPen(QPen(QColor(20, 20, 20, 230), 4))
    p.setBrush(color)
    p.drawEllipse(QPointF(50, 50), 46, 46)

    # pictogramme blanc ; background() = couleur de la pastille, pour les découpes
    p.setBackground(QBrush(color))
    p.setPen(QPen(WHITE, 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    GLYPHS[family](p)
    p.end()
    return img

# --- Œil (visible / caché) : blanc à contour sombre, sans pastille ----------------

DARK = QColor(20, 20, 20, 230)


def outlined(p, path, width, fill=False):
    """Trace path deux fois : contour sombre épais, puis blanc par-dessus."""
    for color, w in ((DARK, width + 6), (WHITE, width)):
        p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(color if fill else Qt.NoBrush)
        p.drawPath(path)


def eye_open(p):
    lids = QPainterPath(QPointF(12, 50))
    lids.quadTo(50, 10, 88, 50)
    lids.quadTo(50, 90, 12, 50)
    outlined(p, lids, 6)
    iris = QPainterPath()
    iris.addEllipse(QPointF(50, 50), 13, 13)
    outlined(p, iris, 2, fill=True)
    p.setPen(Qt.NoPen)
    p.setBrush(DARK)
    p.drawEllipse(QPointF(50, 50), 5, 5)       # pupille


def eye_closed(p):
    lid = QPainterPath(QPointF(12, 44))
    lid.quadTo(50, 80, 88, 44)                  # paupière fermée, arc vers le bas
    for x0, y0, x1, y1 in ((24, 58, 18, 70), (40, 64, 37, 77), (60, 64, 63, 77), (76, 58, 82, 70)):
        lid.moveTo(x0, y0)
        lid.lineTo(x1, y1)                       # cils
    outlined(p, lid, 6)


EYES = {"eye_open": eye_open, "eye_closed": eye_closed}


def draw_eye(name, size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 100, size / 100)
    EYES[name](p)
    p.end()
    return img


# --- Caméra sur la minimap : flèche orange vif, liseré blanc puis sombre ------------
# Lisible sur la mer (bleu), la terre (vert, brun) comme sur les glaciers (blanc) :
# l'orange tranche sur toute la carte, le double liseré la détache des deux extrêmes.
# Pointe vers le haut : rotation 0 = nord ; dans Godot, rotation = −lacet de la caméra.

PLAYER_COLOR = QColor("#ff5a1f")


def draw_player(size):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 100, size / 100)
    # flèche en chevron, centrée sur (50, 50) : le centre de l'image est la position
    arrow = poly((50, 10), (82, 86), (50, 68), (18, 86))
    for color, w in ((DARK, 16), (WHITE, 8)):
        p.setPen(QPen(color, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(color)
        p.drawPolygon(arrow)
    p.setPen(Qt.NoPen)
    p.setBrush(PLAYER_COLOR)
    p.drawPolygon(arrow)
    p.end()
    return img


# --- Lieu marqué sur la minimap : deux images superposées ----------------------------
# modulate teinte toute une image : le corps et les liserés sont donc séparés.
#   map_marker.png          corps blanc seul, teint par self_modulate (couleur de la famille)
#   map_marker_outline.png  liseré blanc extérieur, liseré sombre, trou ; jamais teinté
# Le double liseré détache l'épingle de la mer et du relief sombre comme des glaciers.
# Pointe en bas au centre, en (50, 92) : avec centered, offset = (0, −0,42 × taille)
# pour que la pointe tombe sur le lieu.

def pin_path():
    """Goutte : cercle de rayon 24 centré en (50, 38), raccordé à la pointe (50, 92)."""
    pin = QPainterPath()
    pin.moveTo(50, 92)
    pin.cubicTo(43, 77, 26, 62, 26, 38)
    pin.arcTo(QRectF(26, 14, 48, 48), 180, -180)
    pin.cubicTo(74, 62, 57, 77, 50, 92)
    pin.closeSubpath()
    return pin


def draw_map_marker(size, part):
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 100, size / 100)
    pin = pin_path()
    if part == "fill":
        p.setPen(Qt.NoPen)
        p.setBrush(WHITE)
        p.drawPath(pin)
    else:
        # liseré blanc large, puis sombre, sans remplissage : l'intérieur reste
        # transparent, le corps teinté est dessiné dessous
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(WHITE, 15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(pin)
        p.setPen(QPen(DARK, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(pin)
        p.setPen(Qt.NoPen)
        p.setBrush(DARK)
        p.drawEllipse(QPointF(50, 38), 9, 9)     # trou
    p.end()
    return img


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--size", type=int, default=128, help="côté en pixels (défaut 128)")
    ap.add_argument("--out", type=Path, default=ROOT / "godot/assets/icons")
    args = ap.parse_args()

    app = QGuiApplication([])  # noqa: F841 (requis par QPainter pour certains tracés)
    args.out.mkdir(parents=True, exist_ok=True)
    images = [(f, draw_icon(f, args.size)) for f in COLORS]
    images += [(name, draw_eye(name, args.size)) for name in EYES]
    images.append(("player", draw_player(args.size)))
    images.append(("map_marker", draw_map_marker(args.size, "fill")))
    images.append(("map_marker_outline", draw_map_marker(args.size, "outline")))
    for name, img in images:
        path = args.out / f"{name}.png"
        if not img.save(str(path)):
            raise SystemExit(f"échec de l'écriture de {path}")
        print(f"{path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")

    print("\nconst FAMILY_COLORS := {")
    for family, hex_ in COLORS.items():
        print(f'\t"{family}": Color("{hex_}"),')
    print("}")


if __name__ == "__main__":
    main()
