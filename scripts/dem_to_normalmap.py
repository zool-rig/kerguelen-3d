#!/usr/bin/env python3
"""Calcule une normal map en espace tangent à partir d'un MNT fin, pour un maillage
construit sur un MNT grossier (bake « haute → basse résolution » sans passer par un DCC).

Usage :
    python scripts/dem_to_normalmap.py \\
        data/processed/kerguelen_local_30.tif \\
        data/processed/kerguelen_local_120.tif \\
        output/kerguelen_normal_30_lod120.png

    # Maillage quelconque (RTIN…) : normales interpolées sur ses propres triangles
    python scripts/dem_to_normalmap.py \
        data/processed/kerguelen_local_30.tif \
        data/processed/kerguelen_local_30.tif \
        output/kerguelen_normal_30_lod30_rtin20_c60.png --mesh output/terrain_lod30_rtin20_c60.usdc

Dépendances : rasterio, numpy (déjà installées pour tif_to_usd.py) ; usd-core et numba
pour --mesh.

Hypothèses (voir docs/04-normal-map.md) :
    - Les deux MNT ont la même projection et la même emprise (-te), seule la
      résolution change. Le maillage a été généré par tif_to_usd.py sur le MNT
      grossier, avec les UVs « centre de pixel » : u = (i + 0.5) / cols.
    - Repère tangent = celui que calculent Blender et Godot (MikkTSpace) pour ce
      maillage : T suit +u (est), B suit +v (nord), N = normale du maillage.
    - Normale du maillage : sans --mesh, celle de la grille du MNT grossier, interpolée
      en bilinéaire (maillage grille de tif_to_usd.py) ; avec --mesh, celle du maillage
      USD donné, interpolée en barycentrique sur ses triangles comme au rendu (RTIN :
      les grands triangles n'ont rien à voir avec la grille).
    - Convention OpenGL (vert = +v = nord), comme Blender et Godot.
    - --exag doit être celui du maillage, sinon l'éclairage ne correspond pas.
"""

import argparse
import sys

import numpy as np
import rasterio


def read_dem(path, sea_level):
    """Renvoie (hauteurs float32 avec la mer et le nodata à sea_level, masque terre, profil)."""
    with rasterio.open(path) as src:
        if src.crs is None or src.crs.is_geographic:
            sys.exit(f"{path} doit être reprojeté en mètres (voir README).")
        h = src.read(1).astype(np.float32)
        nodata = src.nodata
        res = src.res
        bounds = src.bounds
        crs = src.crs
    valid = np.isfinite(h)
    if nodata is not None:
        valid &= h != nodata
    land = valid & (h > sea_level)
    # Le nodata (-9999) ferait exploser le gradient au bord : on le ramène au niveau de la mer.
    h = np.where(valid, h, 0.0).astype(np.float32)
    return h, land, res, bounds, crs


def world_normals(h, res, exag):
    """Normales du relief dans le repère (est, nord, haut), forme (rows, cols, 3)."""
    # np.gradient : différences centrées, décentrées sur les bords.
    # Axe 0 = lignes (vers le sud), axe 1 = colonnes (vers l'est).
    dz_drow, dz_dcol = np.gradient(h * np.float32(exag), res[1], res[0])
    dz_dx = dz_dcol      # vers l'est
    dz_dy = -dz_drow     # vers le nord (la ligne 0 est au nord)
    n = np.empty(h.shape + (3,), dtype=np.float32)
    n[..., 0] = -dz_dx
    n[..., 1] = -dz_dy
    n[..., 2] = 1.0
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n


def resample_bilinear(grid, out_rows, out_cols):
    """Interpole une grille (rows, cols, C) aux centres des texels d'une grille plus fine
    de même emprise. Les centres sont alignés : texel k ↔ indice (k + 0.5) * ratio - 0.5."""
    rows, cols = grid.shape[:2]

    def coords(n_out, n_in):
        f = (np.arange(n_out, dtype=np.float64) + 0.5) * (n_in / n_out) - 0.5
        f = np.clip(f, 0, n_in - 1)          # au-delà du dernier sommet, on prolonge
        i0 = np.minimum(f.astype(np.int64), n_in - 2)
        return i0, (f - i0).astype(np.float32)

    r0, fr = coords(out_rows, rows)
    c0, fc = coords(out_cols, cols)
    fr = fr[:, None, None]
    fc = fc[None, :, None]
    top = grid[r0][:, c0] * (1 - fc) + grid[r0][:, c0 + 1] * fc
    bot = grid[r0 + 1][:, c0] * (1 - fc) + grid[r0 + 1][:, c0 + 1] * fc
    return top * (1 - fr) + bot * fr


def mesh_normals(path, rows, cols):
    """Normale interpolée du maillage USD (tif_to_usd.py) au centre de chaque texel
    d'une grille rows × cols sur l'emprise des UVs, dans le repère (est, nord, haut).
    Texels hors du maillage (mer) : (0, 0, 1)."""
    from numba import njit
    from pxr import Usd, UsdGeom

    stage = Usd.Stage.Open(path)
    mesh = UsdGeom.Mesh(stage.GetDefaultPrim().GetChildren()[0])
    normals = np.asarray(mesh.GetNormalsAttr().Get(), dtype=np.float32)
    st = np.asarray(UsdGeom.PrimvarsAPI(mesh).GetPrimvar("st").Get(), dtype=np.float64)
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get(), dtype=np.int64)
    indices = np.asarray(mesh.GetFaceVertexIndicesAttr().Get(), dtype=np.int64)
    if len(normals) != len(st):
        sys.exit(f"{path} : normales et UVs doivent être par sommet (tif_to_usd.py)")
    # USD (X est, Y haut, Z sud) → (est, nord, haut)
    n_enu = np.stack([normals[:, 0], -normals[:, 2], normals[:, 1]], axis=1)
    # Position en texels : u = (x + 0.5) / cols, v = 1 - (y + 0.5) / rows.
    px = np.stack([st[:, 0] * cols - 0.5, (1.0 - st[:, 1]) * rows - 0.5], axis=1)
    out = np.zeros((rows, cols, 3), dtype=np.float32)
    out[..., 2] = 1.0

    @njit(cache=True)
    def rasterize(px, n, counts, indices, out):
        rows, cols = out.shape[0], out.shape[1]
        start = 0
        for f in range(counts.shape[0]):
            c = counts[f]
            for k in range(1, c - 1):         # polygone de côte : éventail depuis le 1er sommet
                i0, i1, i2 = indices[start], indices[start + k], indices[start + k + 1]
                x0, y0 = px[i0, 0], px[i0, 1]
                x1, y1 = px[i1, 0], px[i1, 1]
                x2, y2 = px[i2, 0], px[i2, 1]
                det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                if det == 0.0:
                    continue
                xa = max(int(np.ceil(min(x0, x1, x2) - 1e-9)), 0)
                xb = min(int(np.floor(max(x0, x1, x2) + 1e-9)), cols - 1)
                ya = max(int(np.ceil(min(y0, y1, y2) - 1e-9)), 0)
                yb = min(int(np.floor(max(y0, y1, y2) + 1e-9)), rows - 1)
                for y in range(ya, yb + 1):
                    for x in range(xa, xb + 1):
                        w1 = ((x - x0) * (y2 - y0) - (x2 - x0) * (y - y0)) / det
                        w2 = ((x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)) / det
                        w0 = 1.0 - w1 - w2
                        if w0 < -1e-9 or w1 < -1e-9 or w2 < -1e-9:
                            continue
                        for a in range(3):
                            out[y, x, a] = w0 * n[i0, a] + w1 * n[i1, a] + w2 * n[i2, a]
            start += c

    rasterize(px, n_enu, counts, indices, out)
    out /= np.linalg.norm(out, axis=-1, keepdims=True)
    print(f"Maillage : {len(normals)} sommets, {len(counts)} faces (normales interpolées)")
    return out


def tangent_space(n_high, n_low):
    """Exprime n_high dans le repère (T, B, N) du maillage bas."""
    # T = +u = est, orthogonalisé contre N (Gram-Schmidt) ; B = N × T = nord.
    east = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    t = east - n_low * n_low[..., 0:1]
    t /= np.linalg.norm(t, axis=-1, keepdims=True)
    b = np.cross(n_low, t)
    return np.stack([
        np.einsum("...k,...k->...", n_high, t),
        np.einsum("...k,...k->...", n_high, b),
        np.einsum("...k,...k->...", n_high, n_low),
    ], axis=-1)


def main():
    parser = argparse.ArgumentParser(description="Normal map (espace tangent) d'un MNT fin pour un maillage grossier")
    parser.add_argument("high", help="MNT fin, ex. data/processed/kerguelen_local_30.tif")
    parser.add_argument("low", help="MNT qui a servi au maillage, ex. data/processed/kerguelen_local_120.tif")
    parser.add_argument("output", help="PNG RGB 16 bits (ou .tif)")
    parser.add_argument("--exag", type=float, default=1.0, help="exagération verticale du maillage (défaut 1)")
    parser.add_argument("--sea-level", type=float, default=1.0, help="comme tif_to_usd.py (défaut 1)")
    parser.add_argument("--bits", type=int, choices=(8, 16), default=16, help="profondeur par canal (défaut 16)")
    parser.add_argument("--mesh", help="maillage USD (tif_to_usd.py) dont on interpole les normales, "
                                       "au lieu de la grille du MNT grossier (obligatoire pour un RTIN)")
    args = parser.parse_args()

    h_hi, land_hi, res_hi, bounds_hi, crs_hi = read_dem(args.high, args.sea_level)
    h_lo, _, res_lo, bounds_lo, crs_lo = read_dem(args.low, args.sea_level)
    if crs_hi != crs_lo or not np.allclose(tuple(bounds_hi), tuple(bounds_lo)):
        sys.exit("Les deux MNT doivent avoir la même projection et la même emprise (-t_srs et -te).")
    rows, cols = h_hi.shape
    print(f"MNT fin : {cols} x {rows} px de {res_hi[0]:g} m ; "
          f"maillage : {h_lo.shape[1]} x {h_lo.shape[0]} px de {res_lo[0]:g} m")

    n_high = world_normals(h_hi, res_hi, args.exag)
    del h_hi
    if args.mesh:
        n_low = mesh_normals(args.mesh, rows, cols)
    else:
        n_low = resample_bilinear(world_normals(h_lo, res_lo, args.exag), rows, cols)
        n_low /= np.linalg.norm(n_low, axis=-1, keepdims=True)

    n_ts = tangent_space(n_high, n_low)
    del n_high, n_low
    n_ts /= np.linalg.norm(n_ts, axis=-1, keepdims=True)
    n_ts[~land_hi] = (0.0, 0.0, 1.0)   # mer et nodata : normale plate

    vmax = 2 ** args.bits - 1
    dtype = np.uint16 if args.bits == 16 else np.uint8
    rgb = np.round((n_ts * 0.5 + 0.5) * vmax).astype(dtype)
    del n_ts

    driver = "PNG" if args.output.lower().endswith(".png") else "GTiff"
    with rasterio.open(args.output, "w", driver=driver, width=cols, height=rows,
                       count=3, dtype=dtype) as dst:
        dst.write(np.moveaxis(rgb, -1, 0))
    print(f"Écrit : {args.output} ({args.bits} bits, OpenGL / vert = nord)")


if __name__ == "__main__":
    main()
