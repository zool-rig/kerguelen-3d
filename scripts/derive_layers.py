#!/usr/bin/env python3
"""Couches dérivées que gdaldem ne fournit pas directement. Appelé par derive_layers.sh.

    northness = cos(aspect) * sin(pente)   +1 : versant raide face au nord (le soleil,
                                           dans l'hémisphère sud), -1 : face au sud,
                                           0 : plat ou versant est/ouest.
    eastness  = sin(aspect) * sin(pente)   idem pour est (+1) / ouest (-1). Utile pour
                                           les vents d'ouest dominants.
    tpi_300   = altitude - moyenne sur un carré de 630 m (rayon 10 px)
    tpi_1500  = altitude - moyenne sur un carré de 3 030 m (rayon 50 px)

Pourquoi northness plutôt que l'aspect brut : l'aspect est un angle (359° et 1° sont
voisins) et il n'est pas défini sur le plat. northness est continu et vaut 0 sur le
plat, ce qui se manipule directement dans des règles à base de smoothstep.

Usage : python scripts/derive_layers.py data/processed/kerguelen_local_30.tif data/processed/derived
"""

import sys
from pathlib import Path

import numpy as np
import rasterio

NODATA = -9999.0


def box_mean(a, r):
    """Moyenne sur une fenêtre carrée (2r+1)², via une image intégrale.
    Sur les bords, la fenêtre est tronquée : on divise par le nombre réel de pixels."""
    rows, cols = a.shape
    s = np.zeros((rows + 1, cols + 1), dtype=np.float64)
    s[1:, 1:] = a.cumsum(0).cumsum(1)
    j0 = np.clip(np.arange(rows) - r, 0, rows)
    j1 = np.clip(np.arange(rows) + r + 1, 0, rows)
    i0 = np.clip(np.arange(cols) - r, 0, cols)
    i1 = np.clip(np.arange(cols) + r + 1, 0, cols)
    total = s[j1][:, i1] - s[j0][:, i1] - s[j1][:, i0] + s[j0][:, i0]
    count = (j1 - j0)[:, None] * (i1 - i0)[None, :]
    return (total / count).astype(np.float32)


def main():
    dem_path, out = sys.argv[1], Path(sys.argv[2])

    with rasterio.open(dem_path) as src:
        z = src.read(1)
        valid = z != src.nodata
        profile = src.profile
    profile.update(dtype="float32", nodata=NODATA, compress="deflate", tiled=True,
                   blockxsize=256, blockysize=256)

    def write(name, data):
        data = np.where(valid, data, NODATA).astype(np.float32)
        with rasterio.open(out / f"{name}.tif", "w", **profile) as dst:
            dst.write(data, 1)

    with rasterio.open(out / "slope.tif") as s:
        slope = np.radians(s.read(1))
    with rasterio.open(out / "aspect.tif") as s:
        aspect = s.read(1)
    flat = aspect == NODATA                 # gdaldem : plat (ou nodata) -> -9999
    aspect = np.radians(np.where(flat, 0.0, aspect))
    steep = np.where(flat, 0.0, np.sin(slope))
    write("northness", np.cos(aspect) * steep)
    write("eastness", np.sin(aspect) * steep)
    del slope, aspect, steep

    # La mer vaut 0 dans le MNT et compte dans la moyenne : une falaise côtière sort
    # donc en position haute, ce qui est ce qu'on veut. Le nodata est ramené à 0.
    z = np.where(valid, z, 0.0).astype(np.float32)
    for r, name in ((10, "tpi_300"), (50, "tpi_1500")):
        write(name, z - box_mean(z, r))

    # Lacs bruts : Copernicus aplanit les plans d'eau à une altitude constante. Un pixel
    # de terre dont les 8 voisins ont exactement la même altitude est donc dans un lac.
    # Ce test « mange » le bord du lac (ses voisins sont sur la berge) : on le rend par
    # une dilatation d'un pixel. Les petits groupes isolés (bruit) sont retirés ensuite
    # par gdal_sieve.py dans derive_layers.sh.
    with rasterio.open(out / "land.tif") as s:
        land = s.read(1) == 1
    zp = np.pad(z, 1, mode="edge")
    rows, cols = z.shape
    shifts = [(dj, di) for dj in (0, 1, 2) for di in (0, 1, 2) if (dj, di) != (1, 1)]
    flat = land.copy()
    for dj, di in shifts:
        flat &= zp[dj:dj + rows, di:di + cols] == z
    fp = np.pad(flat, 1)
    lake = flat.copy()
    for dj, di in shifts:
        lake |= fp[dj:dj + rows, di:di + cols]
    lake &= land
    lake_profile = dict(profile, dtype="uint8", nodata=None)
    with rasterio.open(out / "lakes_raw.tif", "w", **lake_profile) as dst:
        dst.write(lake.astype(np.uint8), 1)


if __name__ == "__main__":
    main()
