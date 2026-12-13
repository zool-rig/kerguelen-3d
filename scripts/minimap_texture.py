#!/usr/bin/env python3
"""Texture de la minimap de Godot : carte topographique de l'archipel, mer comprise.

    data/processed/kerguelen_local_30.tif     MNT 30 m (teintes d'altitude, ombrage)
    data/processed/derived/land.tif           terre / mer
    data/processed/derived/sea_dist.tif       distance à la côte en mer (dégradé de bleu)
    data/processed/derived/osm_glaciers.tif   glaciers OSM (blanc)
    output/kerguelen_water_30.png             masque des lacs de splat.py (bleu)
    → godot/assets/terrain/kerguelen_minimap.png   (RGB, 1500 × 1625 par défaut)

Composition sur la grille 30 m, puis réduction par moyenne de blocs (--factor, 4 par
défaut → 120 m par pixel) : la moyenne lisse le trait de côte et les petits lacs au
lieu de les crénerer. Le trait de côte foncé est tracé après réduction (1 à 2 pixels).

Même emprise que le terrain et la texture de la mer : u = (X + 90 000) / 180 000 vers
l'est, v = (Z + 110 000) / 195 000 vers le sud dans Godot (ligne 0 = nord). La carte
n'est pas carrée (180 × 195 km).

Le .import écrit à côté demande des mipmaps : la carte est affichée bien plus petite que
sa taille (≈ 230 px de large), sans mipmaps le trait de côte scintillerait. Côté Godot,
mettre le TextureRect en texture_filter « Linear Mipmap ».

Usage : python scripts/minimap_texture.py [--factor 4]
"""

import argparse
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEM = ROOT / "data/processed/kerguelen_local_30.tif"
D = ROOT / "data/processed/derived"
WATER = ROOT / "output/kerguelen_water_30.png"
OUT = ROOT / "godot/assets/terrain/kerguelen_minimap.png"
RES = 30.0   # m, grille des couches

# Teintes d'altitude (m → sRGB) : vert des côtes, brun des plateaux, gris des sommets.
HYPSO = [
    (0, "#8fae6a"),
    (150, "#a6b878"),
    (400, "#c4b88c"),
    (700, "#ae977a"),
    (1000, "#9b928a"),
    (1400, "#bdbab6"),
    (1900, "#dcdad8"),
]
ICE = "#eef3f7"
LAKE = "#5d9fd3"
# Mer : du bleu clair au rivage au bleu profond au large (distance à la côte, m).
SEA = [
    (0, "#9fd0e6"),
    (1000, "#6eaed4"),
    (4000, "#4a87b8"),
    (12000, "#2f5f8f"),
]
COAST = "#24343c"
COAST_OPACITY = 0.7

# Ombrage : lumière du nord-ouest (convention cartographique, et soleil de la scène),
# relief exagéré pour rester lisible en petit.
SUN_AZIMUTH = 315.0    # degrés, depuis le nord, sens horaire
SUN_ALTITUDE = 40.0    # degrés
Z_FACTOR = 2.0
SHADE_STRENGTH = 0.55  # 0 : pas d'ombrage ; 1 : ombrage pur

IMPORT = """[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=0
mipmaps/generate=true
"""


def rgb(hex_):
    return np.array([int(hex_[i:i + 2], 16) for i in (1, 3, 5)], np.float32) / 255


def ramp(values, stops):
    """Interpolation linéaire par canal d'une rampe [(valeur, couleur hex)…]."""
    xs = [s[0] for s in stops]
    cols = np.stack([rgb(s[1]) for s in stops])
    return np.stack([np.interp(values, xs, cols[:, c]) for c in range(3)], axis=-1).astype(np.float32)


def read(path):
    with rasterio.open(path) as src:
        return src.read(1).astype(np.float32), src.bounds, src.nodata


def hillshade(h):
    """Ombrage classique (Horn simplifié par np.gradient) : cos de l'angle soleil / normale."""
    gy, gx = np.gradient(h * Z_FACTOR, RES)       # gy : vers le sud (ligne suivante)
    az = np.radians(SUN_AZIMUTH)
    alt = np.radians(SUN_ALTITUDE)
    # normale (−dh/dx, +dh/dy vers le nord, 1) ; soleil (sin az cos alt, cos az cos alt, sin alt)
    nx, ny = -gx, gy
    norm = np.sqrt(nx * nx + ny * ny + 1)
    s = (nx * np.sin(az) * np.cos(alt) + ny * np.cos(az) * np.cos(alt) + np.sin(alt)) / norm
    return np.clip(s, 0, 1)


def block_mean(a, f):
    """Réduit a (H, W[, C]) d'un facteur f par moyenne de blocs f × f."""
    h, w = a.shape[0] // f * f, a.shape[1] // f * f
    a = a[:h, :w]
    return a.reshape(h // f, f, w // f, f, *a.shape[2:]).mean(axis=(1, 3))


def shift_max_min(m):
    """Max et min sur le voisinage 3 × 3 (sans scipy)."""
    p = np.pad(m, 1, mode="edge")
    views = [p[1 + dy:1 + dy + m.shape[0], 1 + dx:1 + dx + m.shape[1]]
             for dy in (-1, 0, 1) for dx in (-1, 0, 1)]
    return np.max(views, axis=0), np.min(views, axis=0)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--factor", type=int, default=4, help="réduction de la grille 30 m (défaut 4 → 120 m)")
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args()

    h, bounds, nodata = read(DEM)
    expected = (-90000, -85000, 90000, 110000)
    if tuple(round(b) for b in bounds) != expected:
        raise SystemExit(f"emprise inattendue {tuple(bounds)} (attendu {expected})")
    if nodata is not None:
        h[h == nodata] = 0
    land = read(D / "land.tif")[0] > 0
    sea_dist = read(D / "sea_dist.tif")[0]
    glaciers = read(D / "osm_glaciers.tif")[0] > 0
    lakes = np.asarray(Image.open(WATER), np.float32) / 255
    if lakes.ndim == 3:
        lakes = lakes[..., 0]

    # Terre : teinte d'altitude × ombrage, glaciers en blanc ombré, lacs par-dessus.
    shade = hillshade(h)
    shade_ref = np.sin(np.radians(SUN_ALTITUDE))            # terrain plat → facteur 1
    light = (1 - SHADE_STRENGTH) + SHADE_STRENGTH * shade / shade_ref
    color = ramp(h, HYPSO)
    color = np.where(glaciers[..., None], rgb(ICE), color)
    color *= light[..., None]
    color = color * (1 - lakes[..., None]) + rgb(LAKE) * lakes[..., None]
    # Mer : dégradé selon la distance à la côte.
    color = np.where(land[..., None], color, ramp(sea_dist, SEA))
    del shade, light, sea_dist

    small = block_mean(color, args.factor)
    land_frac = block_mean(land.astype(np.float32), args.factor)
    # Trait de côte : pixels dont le voisinage 3 × 3 contient terre et mer.
    is_land = land_frac > 0.5
    vmax, vmin = shift_max_min(is_land.astype(np.uint8))
    coast = (vmax != vmin) & is_land
    small[coast] = small[coast] * (1 - COAST_OPACITY) + rgb(COAST) * COAST_OPACITY

    img = Image.fromarray((np.clip(small, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    img.save(args.out, optimize=True)
    imp = args.out.with_name(args.out.name + ".import")
    if not imp.exists() or "mipmaps/generate=true" not in imp.read_text():
        imp.write_text(IMPORT)
    rel = args.out.relative_to(ROOT) if args.out.is_relative_to(ROOT) else args.out
    print(f"{rel}  {img.width} × {img.height}  {args.out.stat().st_size / 1e6:.1f} Mo")


if __name__ == "__main__":
    main()
