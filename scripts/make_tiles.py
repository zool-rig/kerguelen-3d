#!/usr/bin/env python3
"""Quadtree de tuiles pour Godot : altitudes et albedo de plus en plus fins vers les feuilles.

    data/processed/kerguelen_local_30.tif   (MNT 30 m, build_lods.sh)
    output/udim/kerguelen_albedo_x4.*.png   (albedo 7,5 m, hires_textures.py)
    output/kerguelen_water_30.png           (lacs 30 m, splat.py)
    → godot/assets/tiles/tiles.json
      godot/assets/tiles/L<niveau>/<tx>_<ty>.rtin     maillage RTIN (sommets, triangles, tour)
      godot/assets/tiles/L<niveau>/<tx>_<ty>.jpg      albedo, 1024 × 1024 (+ son .import)
      godot/assets/tiles/L<niveau>/<tx>_<ty>_n.png    normales, 512 × 512 (+ son .import)
      godot/assets/tiles/coast_mask.png               masque terre / mer lissé, 6000 × 6500
      godot/assets/tiles/lake_mask.png                masque des lacs, 6000 × 6500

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

Altitudes : la mer (altitude < SEA_LEVEL dans le MNT, ou hors du MNT) vaut SEA_DEPTH : la
côte plonge sous le plan de la mer au lieu de se confondre avec lui.

Maillage : RTIN (rtin.py) sur la grille 257 × 257 des sommets de la tuile, seuil
RTIN_RATIO × pas (3 m aux feuilles, 96 m à la racine). La sélection des tuiles garde le
pas sous pixel_error pixels à l'écran (terrain_tiles.gd) : l'erreur du RTIN, ~1,7 × le
seuil au pire (voir rtin.py), y reste donc sous le pixel. La mer à SEA_DEPTH est plate :
de grands triangles ; la côte est découpée au pixel près (règle terre / mer de
compute_errors, sea_level = SEA_LEVEL). Deux tuiles voisines ne choisissent pas les mêmes
sommets sur leur bord commun : les jupes bouchent ces fissures comme celles entre niveaux.

Fichier .rtin, little-endian, sans compression :
    u32 nv, nt, np                 sommets, triangles, sommets du tour
    nv × (u16 i, u16 j)            sommets, dans la grille de la tuile (0 … TILE_CELLS)
    nv × f32                       altitude des sommets
    nv × (i8 nx, i8 nz)            normale des sommets × 127 (ny = √(1 - nx² - nz²)) :
                                   gradient centré du niveau, calculé avec un anneau de
                                   sommets voisins pour qu'il n'y ait pas de couture
                                   entre tuiles ; ne sert qu'au biais des ombres
    nt × 3 index                   triangles, sens de Godot (horaire vu de dessus)
    np × index                     sommets du tour, sens horaire vu de dessus en partant
                                   du coin nord-ouest (pour les jupes)
index : u16 si nv ≤ 65 536 (presque toujours), sinon u32. Indices et sommets en u16 :
75 Mo pour les 321 tuiles (les grilles d'altitudes
complètes en faisaient 83).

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

Normales : en espace monde (pas d'espace tangent : le shader terrain_tile.gdshader les lit
telles quelles), R = (nx + 1) / 2, G = (nz + 1) / 2, B = ny (Godot : X est, Y haut, Z sud),
NORMAL_PX px par tuile, texels placés comme ceux de l'albedo. Le shader reconstruit ny
depuis R et G : Godot compresse la texture en RGTC (deux canaux). Feuilles : gradient
centré du MNT 30 m aux sommets, interpolé bilinéairement aux texels ; parents : moyenne
2 × 2 des enfants, renormalisée (un enfant absent : (0, 1, 0)). Le gradient est pris sur
le MNT avec la mer à 0, pas à SEA_DEPTH : la pente qui plonge sous l'eau à la côte reste
éclairée comme le rivage au lieu de faire une bande sombre. Le détail du relief ne dépend
plus du pas des sommets : une tuile de 960 m de pas a des normales à 480 m, moyennes de
celles à 30 m.

Trait de côte : les tuiles ne découpent pas leurs cellules littorales. La mer y vaut
SEA_DEPTH, et chaque triangle côtier coupe le plan d'eau près de son sommet de terre :
le rivage suivrait les bords des pixels de 30 m (en escalier). Le rivage est donc dessiné
par les shaders (terrain_tile.gdshader, sea.gdshader), d'après coast_mask.png : la terre
du MNT 30 m (altitude ≥ SEA_LEVEL), floutée par une gaussienne de COAST_BLUR pixels, puis
bornée (≥ 0,55 au centre d'un pixel de terre, ≤ 0,45 au centre d'un pixel de mer). Le
seuil 0,5 donne une côte arrondie qui passe toujours entre les centres des pixels de
terre et de mer, comme un marching squares : ni îlot d'un pixel ni chenal étroit perdus.
Même emprise que le MNT (texel au centre du pixel) : u = (X + 90 000) / 180 000,
v = (Z + 110 000) / 195 000.

Lacs : lake_mask.png est le masque d'eau douce de splat.py (lacs du MNT ∪ OSM, 30 m,
valeurs intermédiaires sur les bords), recopié tel quel, même emprise que coast_mask.png.
terrain_tile.gdshader y lit la rugosité (0,9 → 0,05 comme le matériau USD) et aplatit la
normale.

Usage : python scripts/make_tiles.py [--levels 6] [--quality 90]
"""

import argparse
import json
import shutil
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

import rtin
from dem_to_normalmap import read_dem

Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parent.parent
DEM = ROOT / "data/processed/kerguelen_local_30.tif"
UDIM = ROOT / "output/udim/kerguelen_albedo_x4.{}.png"
WATER = ROOT / "output/kerguelen_water_30.png"
OUT = ROOT / "godot/assets/tiles"

TILE_CELLS = 256
TEX_PX = 1024
NORMAL_PX = 512
DEM_RES = 30.0
EXTENT_W, EXTENT_N = -90000.0, 110000.0   # coin nord-ouest de l'emprise -te
ORIGIN_X = EXTENT_W + DEM_RES / 2
ORIGIN_Z = -EXTENT_N + DEM_RES / 2
SEA_LEVEL = 1.0
SEA_DEPTH = -20.0
SEA_ALBEDO = (40, 60, 70)
COAST_BLUR = 1.0                      # px : écart type du flou du masque de côte
RTIN_RATIO = 0.1                      # seuil du RTIN, en fraction du pas de la tuile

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
# Masque de côte : sans perte (un seuil à 0,5 y est lu au texel près), mipmaps.
MASK_IMPORT_TEMPLATE = IMPORT_TEMPLATE.replace("compress/mode=2", "compress/mode=0")
# Normales : RGTC (R et G seulement), texture linéaire.
NORMAL_IMPORT_TEMPLATE = IMPORT_TEMPLATE.replace(
    "mipmaps/generate=true", "compress/normal_map=1\nmipmaps/generate=true"
)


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


def coast_mask(path):
    """Masque terre / mer lissé (voir l'en-tête) → PNG 8 bits à l'emprise du MNT."""
    from PIL import ImageFilter
    h, *_ = read_dem(DEM, SEA_LEVEL)
    land = h >= SEA_LEVEL
    blurred = Image.fromarray((land * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(COAST_BLUR))
    m = np.asarray(blurred).astype(np.int16)
    m = np.where(land, np.maximum(m, 141), np.minimum(m, 114))   # 0,55 et 0,45 × 255
    Image.fromarray(m.astype(np.uint8)).save(path)
    path.with_name(path.name + ".import").write_text(MASK_IMPORT_TEMPLATE)


def save_jpg(img, path, quality):
    Image.fromarray(img).save(path, quality=quality)
    path.with_name(path.name + ".import").write_text(IMPORT_TEMPLATE)


def save_normals(n, path):
    """n : normales (h, w, 3) en (x, y, z) Godot → PNG R = (nx+1)/2, G = (nz+1)/2, B = ny."""
    enc = np.stack([(n[..., 0] + 1) / 2, (n[..., 2] + 1) / 2, n[..., 1]], axis=-1)
    Image.fromarray(np.round(enc * 255).astype(np.uint8)).save(path)
    path.with_name(path.name + ".import").write_text(NORMAL_IMPORT_TEMPLATE)


def tile_mesh(ring, spacing, max_error):
    """ring : altitudes (TILE_CELLS + 3)², tuile + anneau → contenu du fichier .rtin (voir
    l'en-tête)."""
    hh = ring[1:-1, 1:-1]
    errors = rtin.compute_errors(hh, SEA_LEVEL)
    verts, tris = rtin.extract(errors, max_error)          # verts : (j, i)
    tris = tris[:, ::-1]                                    # sens de rtin.py → sens de Godot
    # vérification : horaire vu de dessus (X = i à droite, Z = j vers le bas) ⇔ produit
    # vectoriel (b - a) × (c - a) > 0 dans le plan (i, j)
    a, b, c = (verts[tris[:, k]] for k in range(3))
    cross = (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]) - (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1])
    assert (cross > 0).all(), "triangles RTIN dans le mauvais sens"
    # tour : abscisse curviligne depuis le coin nord-ouest, sens horaire vu de dessus
    j, i = verts[:, 0], verts[:, 1]
    m = TILE_CELLS
    t = np.select([j == 0, i == m, j == m, i == 0], [i, m + j, 3 * m - i, 4 * m - j], -1)
    border = np.flatnonzero(t >= 0)
    perimeter = border[np.argsort(t[border] % (4 * m))]
    # altitude et normale des sommets gardés (j, i décalés de 1 dans la grille à anneau)
    jj, ii = verts[:, 0] + 1, verts[:, 1] + 1
    heights = ring[jj, ii]
    dx = (ring[jj, ii + 1] - ring[jj, ii - 1]) / (2 * spacing)     # vers l'est
    dz = (ring[jj + 1, ii] - ring[jj - 1, ii]) / (2 * spacing)     # vers le sud (+Z)
    nrm = normalize(np.stack([-dx, np.ones_like(dx), -dz], axis=-1))
    nxz = np.round(nrm[:, [0, 2]] * 127).astype(np.int8)
    head = np.array([len(verts), len(tris), len(perimeter)], "<u4")
    index = "<u2" if len(verts) <= 65536 else "<u4"
    return b"".join([
        head.tobytes(),
        verts[:, ::-1].astype("<u2").tobytes(),             # (i, j)
        heights.astype("<f4").tobytes(),
        nxz.tobytes(),
        tris.astype(index).tobytes(),
        perimeter.astype(index).tobytes(),
    ])


def normalize(n):
    return n / np.linalg.norm(n, axis=-1, keepdims=True)


def leaf_normals(w):
    """w : altitudes 30 m (TILE_CELLS + 3)², tuile + anneau → normales NORMAL_PX², (x, y, z)."""
    dx = (w[1:-1, 2:] - w[1:-1, :-2]) / (2 * DEM_RES)   # vers l'est
    dz = (w[2:, 1:-1] - w[:-2, 1:-1]) / (2 * DEM_RES)   # vers le sud (+Z)
    n = normalize(np.stack([-dx, np.ones_like(dx), -dz], axis=-1))   # aux sommets, 257²
    # texel a au sommet (a + 0,5) · TILE_CELLS / NORMAL_PX, interpolation bilinéaire
    t = (np.arange(NORMAL_PX) + 0.5) * TILE_CELLS / NORMAL_PX
    t0 = np.minimum(t.astype(int), TILE_CELLS - 1)
    f = (t - t0)[:, None]
    rows = n[t0] * (1 - f)[..., None] + n[t0 + 1] * f[..., None]          # (512, 257, 3)
    cols = rows[:, t0] * (1 - f.T)[..., None] + rows[:, t0 + 1] * f.T[..., None]
    return normalize(cols)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--levels", type=int, default=6)
    ap.add_argument("--quality", type=int, default=90, help="qualité JPEG de l'albedo")
    ap.add_argument("--rtin-ratio", type=float, default=RTIN_RATIO,
                    help="seuil du RTIN en fraction du pas (défaut %(default)s)")
    args = ap.parse_args()
    levels = args.levels
    leaf = levels - 1

    if OUT.exists():
        shutil.rmtree(OUT)
    g, pad = dem_grid(levels)
    g_sea0 = np.where(g == SEA_DEPTH, np.float32(0), g)   # pour les normales
    tiles = {}   # (L, tx, ty) → [min, max]

    # Altitudes et maillages : chaque niveau échantillonne le MNT tous les s pixels.
    for level in range(levels):
        s = 2 ** (leaf - level)
        n_tiles = 2 ** level
        n_verts = 0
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
                mesh = tile_mesh(hh, s * DEM_RES, args.rtin_ratio * s * DEM_RES)
                (OUT / f"L{level}" / f"{tx}_{ty}.rtin").write_bytes(mesh)
                n_verts += int(np.frombuffer(mesh, "<u4", 1)[0])
                tiles[(level, tx, ty)] = [float(full.min()), float(full.max())]
        n = sum(1 for k in tiles if k[0] == level)
        print(f"niveau {level} : pas {s * DEM_RES:.0f} m, {n} tuiles, "
              f"{n_verts} sommets RTIN ({100 * n_verts / max(n, 1) / (TILE_CELLS + 1) ** 2:.0f} % "
              f"de la grille), seuil {args.rtin_ratio * s * DEM_RES:.1f} m")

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

    # Normales : feuilles depuis le MNT 30 m, puis moyenne 2 × 2 vers la racine.
    normals = {}
    for (_, tx, ty) in leaf_tiles:
        i0 = tx * TILE_CELLS - 1 + pad
        j0 = ty * TILE_CELLS - 1 + pad
        n = leaf_normals(g_sea0[j0:j0 + TILE_CELLS + 3, i0:i0 + TILE_CELLS + 3])
        normals[(tx, ty)] = n.astype(np.float32)
        save_normals(n, OUT / f"L{leaf}" / f"{tx}_{ty}_n.png")
    print(f"normales niveau {leaf} : {len(normals)} tuiles")
    for level in range(leaf - 1, -1, -1):
        parents = {}
        for (_, tx, ty) in (k for k in tiles if k[0] == level):
            mosaic = np.empty((2 * NORMAL_PX, 2 * NORMAL_PX, 3), np.float32)
            for dy in (0, 1):
                for dx in (0, 1):
                    child = normals.get((2 * tx + dx, 2 * ty + dy))
                    block = mosaic[dy * NORMAL_PX:(dy + 1) * NORMAL_PX,
                                   dx * NORMAL_PX:(dx + 1) * NORMAL_PX]
                    block[:] = (0, 1, 0) if child is None else child
            n = normalize(mosaic.reshape(NORMAL_PX, 2, NORMAL_PX, 2, 3).mean(axis=(1, 3)))
            parents[(tx, ty)] = n
            save_normals(n, OUT / f"L{level}" / f"{tx}_{ty}_n.png")
        normals = parents
        print(f"normales niveau {level} : {len(parents)} tuiles")

    coast_mask(OUT / "coast_mask.png")
    print("masque de côte : coast_mask.png")
    shutil.copyfile(WATER, OUT / "lake_mask.png")
    (OUT / "lake_mask.png.import").write_text(MASK_IMPORT_TEMPLATE)
    print("masque des lacs : lake_mask.png")

    index = {
        "version": 3,
        "levels": levels,
        "tile_cells": TILE_CELLS,
        "texture_px": TEX_PX,
        "normal_px": NORMAL_PX,
        "coast_mask": "coast_mask.png",
        "lake_mask": "lake_mask.png",
        "leaf_spacing": DEM_RES,
        "origin": [ORIGIN_X, ORIGIN_Z],
        "sea_depth": SEA_DEPTH,
        "rtin_ratio": args.rtin_ratio,
        "tiles": {f"{l}/{x}/{y}": mm for (l, x, y), mm in sorted(tiles.items())},
    }
    (OUT / "tiles.json").write_text(json.dumps(index, indent=1))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file())
    print(f"Écrit : {OUT.relative_to(ROOT)} ({len(tiles)} tuiles, {size / 1e6:.0f} Mo)")


if __name__ == "__main__":
    main()
