#!/usr/bin/env python3
"""Quadtree de tuiles pour Godot : altitudes et albedo de plus en plus fins vers les feuilles.

    data/processed/kerguelen_local_30.tif   (MNT 30 m, build_lods.sh)
    output/udim/kerguelen_albedo_x4.*.png   (albedo 7,5 m, hires_textures.py)
    → godot/assets/tiles/tiles.json
      godot/assets/tiles/L<niveau>/<tx>_<ty>.height   altitudes, float32
      godot/assets/tiles/L<niveau>/<tx>_<ty>.jpg      albedo, 1024 × 1024 (+ son .import)

Découpage
---------
Une tuile a toujours TILE_CELLS × TILE_CELLS cellules (257 × 257 sommets) et une texture de
TEX_PX px ; chaque niveau divise la taille des tuiles par 2. Les feuilles (niveau LEVELS - 1)
sont au pas du MNT (30 m) et l'albedo y est à 7,5 m :

    niveau      0       1      2      3      4      5
    pas (m)   960     480    240    120     60     30
    tuile (km) 245,8  122,9   61,4   30,7   15,4    7,7

La racine couvre 8192 × 8192 pixels du MNT à partir du coin nord-ouest de l'emprise -te ;
au-delà du MNT (est, sud), c'est la mer. Les tuiles sans terre ne sont pas écrites : un
enfant absent de tiles.json est de la mer, il n'y a rien à afficher.

Sommets : comme dans les maillages USD, au centre des pixels du MNT. Le sommet (i, j) de la
tuile (tx, ty) du niveau L est au pixel (tx·256 + i)·s, (ty·256 + j)·s, s = 2^(LEVELS-1-L) :
les sommets d'un niveau sont un sous-ensemble de ceux du niveau suivant (pas d'altitude
moyennée), les bords de deux tuiles voisines coïncident, et entre deux niveaux il ne manque
que les sommets intermédiaires (fissures à masquer par des jupes).

Fichier .height : (TILE_CELLS + 3)² float32 little-endian, sans en-tête, ligne 0 au nord.
Les sommets i, j = -1 … TILE_CELLS + 1 : la tuile plus un anneau de sommets voisins, pour
calculer des normales sans couture au bord. Valeur (j + 1) · (TILE_CELLS + 3) + (i + 1).
La mer (altitude < SEA_LEVEL dans le MNT, ou hors du MNT) vaut SEA_DEPTH : la côte plonge
sous le plan de la mer au lieu de se confondre avec lui.

Repère Godot (X est, Y haut, -Z nord) : le sommet (0, 0) de la tuile est en
    X = ORIGIN_X + tx · tile_size,  Z = ORIGIN_Z + ty · tile_size
avec ORIGIN_X = -90 000 + 15, ORIGIN_Z = -110 000 + 15 (centre du pixel nord-ouest) et
tile_size = TILE_CELLS · pas ; le sommet (i, j) est à (i · pas, h, j · pas) de ce coin.
UV de la texture : u = i / TILE_CELLS, v = j / TILE_CELLS (v vers le sud, comme l'image) ;
la texture couvre donc la tuile de sommet à sommet, texel au centre de sa case.

Albedo : les feuilles sont recopiées des UDIM 7,5 m (le centre du pixel nord-ouest du MNT
est 2 texels après le coin de l'emprise), puis chaque parent est la réduction 2 × 2 de
la mosaïque de ses quatre enfants (comme une mipmap) ; un enfant absent est de la mer,
remplie avec SEA_ALBEDO.

Usage : python scripts/make_tiles.py [--levels 6] [--quality 90]
"""

import argparse
import json
import shutil
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from dem_to_normalmap import read_dem

Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parent.parent
DEM = ROOT / "data/processed/kerguelen_local_30.tif"
UDIM = ROOT / "output/udim/kerguelen_albedo_x4.{}.png"
OUT = ROOT / "godot/assets/tiles"

TILE_CELLS = 256
TEX_PX = 1024
DEM_RES = 30.0
EXTENT_W, EXTENT_N = -90000.0, 110000.0   # coin nord-ouest de l'emprise -te
ORIGIN_X = EXTENT_W + DEM_RES / 2
ORIGIN_Z = -EXTENT_N + DEM_RES / 2
SEA_LEVEL = 1.0
SEA_DEPTH = -20.0
SEA_ALBEDO = (40, 60, 70)

UDIM_FACTOR = 4                       # texels de l'albedo par pixel du MNT
UDIM_W, UDIM_H = 6000, 6500           # taille d'une tuile UDIM
UDIM_COLS, UDIM_ROWS = 4, 4
TEX_OFFSET = UDIM_FACTOR // 2         # texels entre le coin de l'emprise et le 1er sommet

# Réglages d'import Godot : compression VRAM (S3TC / BPTC) et mipmaps, pour une texture 3D.
IMPORT_TEMPLATE = """[remap]

importer="texture"
type="CompressedTexture2D"

[params]

compress/mode=2
compress/high_quality=false
mipmaps/generate=true
"""


def dem_grid(levels):
    """MNT 30 m sur la grille de la racine (+ anneau), mer à SEA_DEPTH."""
    h, *_ = read_dem(DEM, SEA_LEVEL)
    n = TILE_CELLS * 2 ** (levels - 1)
    # pixels -s … n + s pour l'anneau du niveau le plus grossier : marge de 2 ** (levels-1)
    pad = 2 ** (levels - 1)
    g = np.full((n + 1 + 2 * pad, n + 1 + 2 * pad), SEA_DEPTH, np.float32)
    rows, cols = h.shape
    g[pad:pad + rows, pad:pad + cols] = np.where(h < SEA_LEVEL, SEA_DEPTH, h)
    return g, pad


@lru_cache(maxsize=8)
def udim_tile(a, b):
    path = Path(str(UDIM).format(1001 + a + 10 * b))
    return np.asarray(Image.open(path).convert("RGB"))


def albedo_region(p0, q0, size):
    """Texels [q0, q0 + size) × [p0, p0 + size) de l'albedo 7,5 m global (ligne 0 au nord)."""
    out = np.empty((size, size, 3), np.uint8)
    out[:] = SEA_ALBEDO
    total_w, total_h = UDIM_W * UDIM_COLS, UDIM_H * UDIM_ROWS
    q = q0
    while q < min(q0 + size, total_h):
        row = q // UDIM_H
        q_end = min(q0 + size, (row + 1) * UDIM_H, total_h)
        b = UDIM_ROWS - 1 - row   # rangée UDIM depuis le sud
        p = max(p0, 0)
        while p < min(p0 + size, total_w):
            a = p // UDIM_W
            p_end = min(p0 + size, (a + 1) * UDIM_W, total_w)
            src = udim_tile(a, b)
            out[q - q0:q_end - q0, p - p0:p_end - p0] = \
                src[q - row * UDIM_H:q_end - row * UDIM_H, p - a * UDIM_W:p_end - a * UDIM_W]
            p = p_end
        q = q_end
    return out


def save_jpg(img, path, quality):
    Image.fromarray(img).save(path, quality=quality)
    path.with_name(path.name + ".import").write_text(IMPORT_TEMPLATE)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--levels", type=int, default=6)
    ap.add_argument("--quality", type=int, default=90, help="qualité JPEG de l'albedo")
    args = ap.parse_args()
    levels = args.levels
    leaf = levels - 1

    if OUT.exists():
        shutil.rmtree(OUT)
    g, pad = dem_grid(levels)
    tiles = {}   # (L, tx, ty) → [min, max]

    # Altitudes : chaque niveau échantillonne le MNT tous les s pixels.
    for level in range(levels):
        s = 2 ** (leaf - level)
        n_tiles = 2 ** level
        (OUT / f"L{level}").mkdir(parents=True)
        for ty in range(n_tiles):
            for tx in range(n_tiles):
                i0 = (tx * TILE_CELLS - 1) * s + pad
                j0 = (ty * TILE_CELLS - 1) * s + pad
                n = TILE_CELLS + 3
                hh = g[j0:j0 + n * s:s, i0:i0 + n * s:s]
                # Existence et min / max sur l'emprise au 30 m, pas sur les seuls sommets du
                # niveau : un îlot entre deux sommets du parent existe chez l'enfant, il
                # faut donc le parent (tout enfant a son parent), et la boîte englobante
                # doit contenir le relief des descendants.
                full = g[j0 + s:j0 + s + TILE_CELLS * s + 1, i0 + s:i0 + s + TILE_CELLS * s + 1]
                if not (full > SEA_LEVEL).any():
                    continue
                hh.astype("<f4").tofile(OUT / f"L{level}" / f"{tx}_{ty}.height")
                tiles[(level, tx, ty)] = [float(full.min()), float(full.max())]
        print(f"niveau {level} : pas {s * DEM_RES:.0f} m, "
              f"{sum(1 for k in tiles if k[0] == level)} tuiles")

    # Albedo : feuilles depuis les UDIM, puis réduction 2 × 2 vers la racine.
    images = {}
    leaf_tiles = sorted((k for k in tiles if k[0] == leaf), key=lambda k: (k[2], k[1]))
    for k, (_, tx, ty) in enumerate(leaf_tiles):
        img = albedo_region(TEX_OFFSET + tx * TEX_PX, TEX_OFFSET + ty * TEX_PX, TEX_PX)
        images[(tx, ty)] = img
        save_jpg(img, OUT / f"L{leaf}" / f"{tx}_{ty}.jpg", args.quality)
        print(f"\ralbedo niveau {leaf} : {k + 1} / {len(leaf_tiles)}", end="", flush=True)
    print()
    for level in range(leaf - 1, -1, -1):
        parents = {}
        for (_, tx, ty) in (k for k in tiles if k[0] == level):
            mosaic = np.empty((2 * TEX_PX, 2 * TEX_PX, 3), np.uint8)
            for dy in (0, 1):
                for dx in (0, 1):
                    child = images.get((2 * tx + dx, 2 * ty + dy))
                    block = mosaic[dy * TEX_PX:(dy + 1) * TEX_PX, dx * TEX_PX:(dx + 1) * TEX_PX]
                    block[:] = SEA_ALBEDO if child is None else child
            img = mosaic.reshape(TEX_PX, 2, TEX_PX, 2, 3).mean(axis=(1, 3)).round().astype(np.uint8)
            parents[(tx, ty)] = img
            save_jpg(img, OUT / f"L{level}" / f"{tx}_{ty}.jpg", args.quality)
        images = parents
        print(f"albedo niveau {level} : {len(parents)} tuiles")

    index = {
        "version": 1,
        "levels": levels,
        "tile_cells": TILE_CELLS,
        "texture_px": TEX_PX,
        "leaf_spacing": DEM_RES,
        "origin": [ORIGIN_X, ORIGIN_Z],
        "sea_depth": SEA_DEPTH,
        "tiles": {f"{l}/{x}/{y}": mm for (l, x, y), mm in sorted(tiles.items())},
    }
    (OUT / "tiles.json").write_text(json.dumps(index, indent=1))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"Écrit : {OUT.relative_to(ROOT)} ({len(tiles)} tuiles, {size / 1e6:.0f} Mo)")


if __name__ == "__main__":
    main()
