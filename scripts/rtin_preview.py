#!/usr/bin/env python3
"""Aperçu du RTIN sur un extrait du MNT : maillage dessiné sur un ombrage, un panneau
par seuil, avec le nombre de triangles et l'erreur réelle mesurée.

Usage :
    python scripts/rtin_preview.py [data/processed/kerguelen_local_120.tif]
        [--center X Y] [--size 257] [--thresholds 10 20 50 100]
        [--zoom X Y] [--zoom-size 5] [-o output/rtin_preview.png]

Rangée du haut : l'extrait entier ; rangée du bas : un zoom (carré de --zoom-size km,
défaut 5 km sur le mont Ross), encadré en jaune dans la rangée du haut.
--center et --zoom en mètres dans la projection locale (défaut : entre le mont Ross
et le lac d'Entr'Aigues). --size doit valoir 2^k + 1.
"""

import argparse
import sys
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from rasterio.windows import Window  # noqa: E402

import rtin  # noqa: E402


def read_window(path, center_x, center_y, size):
    """Lit un carré de size × size pixels centré sur (x, y) ; nodata → 0 (mer).

    Renvoie (hauteurs, résolution, (x, y) du centre du pixel (0, 0))."""
    with rasterio.open(path) as src:
        res = src.transform.a
        col = int(round((center_x - src.transform.c) / res - 0.5)) - size // 2
        row = int(round((src.transform.f - center_y) / -src.transform.e - 0.5)) - size // 2
        if col < 0 or row < 0 or col + size > src.width or row + size > src.height:
            sys.exit(f"l'extrait sort du MNT ({src.width} × {src.height} px) : "
                     f"colonnes {col}–{col + size}, lignes {row}–{row + size}")
        h = src.read(1, window=Window(col, row, size, size)).astype(np.float32)
        nodata = src.nodata
    if nodata is not None:
        h[h == nodata] = 0
    h[~np.isfinite(h)] = 0
    x0 = src.transform.c + (col + 0.5) * res
    y0 = src.transform.f - (row + 0.5) * res
    return h, res, (x0, y0)


def hillshade(h, res, azimuth=315, altitude=45):
    """Ombrage classique, éclairage du nord-ouest (ligne 0 au nord)."""
    dz_drow, dz_dcol = np.gradient(h, res)
    slope = np.arctan(np.hypot(dz_dcol, dz_drow))
    aspect = np.arctan2(-dz_drow, dz_dcol)  # angle du gradient, est = 0, nord = π/2
    az, alt = np.radians(90 - azimuth), np.radians(altitude)
    return np.clip(np.sin(alt) * np.cos(slope)
                   + np.cos(alt) * np.sin(slope) * np.cos(az - aspect), 0, 1)


def max_real_error(h, vertices, triangles):
    """Écart max entre le MNT et le maillage, sur tous les pixels (barycentrique)."""
    n = h.shape[0]
    mesh = np.full((n, n), np.nan)
    for tri in triangles:
        p = vertices[tri].astype(float)
        z = h[vertices[tri][:, 0], vertices[tri][:, 1]]
        (j0, i0), (j1, i1) = p.min(axis=0).astype(int), p.max(axis=0).astype(int)
        jj, ii = np.mgrid[j0:j1 + 1, i0:i1 + 1]
        q = np.stack([jj.ravel(), ii.ravel()], axis=1) - p[0]
        u, v = np.linalg.solve(np.array([p[1] - p[0], p[2] - p[0]]).T, q.T)
        w = 1 - u - v
        inside = (u >= -1e-9) & (v >= -1e-9) & (w >= -1e-9)
        mesh[jj.ravel()[inside], ii.ravel()[inside]] = (w * z[0] + u * z[1] + v * z[2])[inside]
    return float(np.nanmax(np.abs(mesh - h)))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("dem", nargs="?", default="data/processed/kerguelen_local_120.tif")
    parser.add_argument("--center", type=float, nargs=2, default=(-1400, -18300),
                        metavar=("X", "Y"))
    parser.add_argument("--size", type=int, default=257)
    parser.add_argument("--thresholds", type=float, nargs="+", default=[10, 20, 50, 100])
    parser.add_argument("--zoom", type=float, nargs=2, default=(-444.7, -26866.8),
                        metavar=("X", "Y"), help="centre du zoom (défaut : mont Ross)")
    parser.add_argument("--zoom-size", type=float, default=5, help="côté du zoom en km")
    parser.add_argument("--sea-level", type=float, default=1.0,
                        help="niveau de la mer pour la règle terre / mer de compute_errors "
                             "(défaut 1, comme tif_to_usd.py) ; --sea-level nan : sans la règle")
    parser.add_argument("-o", "--output", default="output/rtin_preview.png")
    args = parser.parse_args()
    rtin.check_size(args.size)

    h, res, (x0, y0) = read_window(args.dem, *args.center, args.size)
    t = time.perf_counter()
    sea = None if np.isnan(args.sea_level) else args.sea_level
    errors = rtin.compute_errors(h, sea)
    print(f"compute_errors : {time.perf_counter() - t:.1f} s")

    n = args.size
    full = 2 * (n - 1) ** 2
    shade = hillshade(h, res)
    cols = len(args.thresholds)
    fig, axes = plt.subplots(2, cols, figsize=(6 * cols, 12.5), squeeze=False,
                             layout="constrained")
    km = (n - 1) * res / 1000
    k = res / 1000
    extent = (-k / 2, km + k / 2, km + k / 2, -k / 2)  # bords des pixels, sommets au centre
    # Zoom dans les coordonnées de l'extrait (km depuis le sommet (0, 0), est / sud).
    zx, zy = (args.zoom[0] - x0) / 1000, (y0 - args.zoom[1]) / 1000
    half = args.zoom_size / 2

    for col, seuil in enumerate(args.thresholds):
        vertices, triangles = rtin.extract(errors, seuil)
        real = max_real_error(h, vertices, triangles)
        print(f"seuil {seuil:g} m : {len(triangles)} triangles "
              f"({100 * len(triangles) / full:.1f} % de la grille), erreur réelle max {real:.1f} m")
        for row, (lw, title) in enumerate((
            (0.25, f"seuil {seuil:g} m — {len(triangles):_} triangles "
                   f"({100 * len(triangles) / full:.1f} %)\nerreur réelle ≤ {real:.1f} m"),
            (0.8, f"zoom {args.zoom_size:g} × {args.zoom_size:g} km, seuil {seuil:g} m"),
        )):
            ax = axes[row, col]
            ax.imshow(shade, cmap="gray", extent=extent, interpolation="bilinear")
            ax.imshow(np.ma.masked_greater(h, 1), cmap="Blues_r", alpha=0.5, extent=extent)
            ax.triplot(vertices[:, 1] * k, vertices[:, 0] * k, triangles,
                       color="crimson", lw=lw)
            ax.set_title(title.replace("_", " "), fontsize=10)
            ax.set_ylabel("km vers le sud")
            if row == 0:
                ax.add_patch(plt.Rectangle((zx - half, zy - half), 2 * half, 2 * half,
                                           fill=False, ec="gold", lw=1.5))
            else:
                ax.set_xlabel("km vers l'est")
                ax.set_xlim(zx - half, zx + half)
                ax.set_ylim(zy + half, zy - half)

    fig.suptitle(f"RTIN, extrait {n} × {n} px à {res:g} m centré sur "
                 f"({args.center[0]:g}, {args.center[1]:g}) — grille complète : {full:_} triangles"
                 .replace("_", " "))
    fig.savefig(args.output, dpi=150)
    print(f"→ {args.output}")


if __name__ == "__main__":
    main()
