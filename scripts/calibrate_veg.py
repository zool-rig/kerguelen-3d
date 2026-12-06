#!/usr/bin/env python3
"""Calibre la limite de la végétation (VEG_LINE, VEG_LINE_PER_KM) sur la verdure MODIS.

Référence : PC1 de l'ACP du NDVI MODIS 2003-2022 (Lemettais et al. 2025), qui mesure la
verdure moyenne (corrélation -0,71 avec l'altitude). Voir scripts/import_modis.sh.

Principe :
    1. On calcule la part de végétation de nos règles (splat.py) avec des paramètres donnés.
    2. On la moyenne par blocs de 240 m, l'échelle de MODIS (250 m).
    3. On mesure l'accord avec PC1 par la corrélation de Spearman (corrélation des rangs) :
       on demande seulement que « plus vert chez MODIS » = « plus de végétation chez nous »,
       sans supposer de relation linéaire entre PC1 (sans unité) et notre part de végétation.
    4. On essaie une grille de valeurs et on garde la meilleure.

Usage : python scripts/calibrate_veg.py     (après splat.py et import_modis.sh)
Le script n'écrit rien : reporte les valeurs retenues dans PARAMS (splat.py).
"""

import sys
from pathlib import Path

import numpy as np
import rasterio

sys.path.insert(0, str(Path(__file__).parent))
import splat  # noqa: E402

STRIDE = 2          # calcul sur un pixel sur 2 (60 m) : 4 fois plus rapide, assez fin ici
BLOCK = 4           # blocs de 4 x 4 pixels à 60 m = 240 m, l'échelle de MODIS
MIN_LAND = 0.95     # blocs presque entièrement terrestres : le NDVI côtier mélange terre et mer


def block_mean(a, b=BLOCK):
    rows, cols = (a.shape[0] // b) * b, (a.shape[1] // b) * b
    return a[:rows, :cols].reshape(rows // b, b, cols // b, b).mean(axis=(1, 3))


def ranks(a):
    r = np.empty(a.size)
    r[np.argsort(a, kind="stable")] = np.arange(a.size)
    return r


def spearman(a, b):
    return np.corrcoef(ranks(a), ranks(b))[0, 1]


def main():
    L = splat.load_layers(STRIDE)
    water = splat.water_mask(L)
    ice = splat.ice_mask(L)   # calculés une fois, ils ne dépendent pas des paramètres
    land = L["land"]

    with rasterio.open(f"{splat.D}/modis_pca.tif") as src:
        pc1 = src.read(1)[::STRIDE, ::STRIDE].astype(np.float32)
        nodata = src.nodata
    with rasterio.open(f"{splat.D}/modis_landscapes.tif") as src:
        cls = src.read(1)[::STRIDE, ::STRIDE]

    # Blocs utilisables : presque entièrement terrestres, sans lac dominant, dans la
    # carte MODIS (hors glaciers et hautes terres non classées), PC1 valide partout.
    ground = land * (1 - water)
    valid_px = ((cls > 0) & (pc1 != nodata)).astype(np.float32)
    keep = (block_mean(land) >= MIN_LAND) & (block_mean(ground) >= 0.8) & (block_mean(valid_px) == 1)
    pc1_b = block_mean(np.where(pc1 != nodata, pc1, 0))[keep]
    ground_b = block_mean(ground)[keep]
    print(f"{keep.sum()} blocs de 240 m comparés")

    def score(p):
        w, _, _ = splat.splat_weights(L, p, water, ice)
        veg_b = block_mean(w[3])[keep] / ground_b       # part de végétation du sol hors lacs
        return spearman(veg_b, pc1_b), w

    base = dict(splat.PARAMS)
    s0, w0 = score(base)
    print(f"actuel   VEG_LINE={base['VEG_LINE']:4.0f}  PER_KM={base['VEG_LINE_PER_KM']:4.1f}  Spearman={s0:.4f}")

    # Grille grossière, puis fine autour du meilleur point.
    results = []
    def search(lines, per_kms):
        for vl in lines:
            for pk in per_kms:
                p = dict(base, VEG_LINE=float(vl), VEG_LINE_PER_KM=float(pk))
                s, _ = score(p)
                results.append((s, vl, pk))
                print(f"  VEG_LINE={vl:4.0f}  PER_KM={pk:4.1f}  Spearman={s:.4f}", flush=True)

    search(np.arange(50, 351, 50), np.arange(-1, 6.1, 1))
    _, vl, pk = max(results)
    search(np.arange(vl - 40, vl + 41, 20), np.arange(pk - 0.5, pk + 0.51, 0.5))
    best_s, best_vl, best_pk = max(results)

    print("\n5 meilleurs :")
    for s, vl, pk in sorted(results, reverse=True)[:5]:
        print(f"  VEG_LINE={vl:4.0f}  PER_KM={pk:4.1f}  Spearman={s:.4f}")

    # Part de végétation par paysage MODIS, actuel vs meilleur (ordre de verdure attendu
    # d'après PC1 : 5 > 1 > 2 > 4 > 3).
    _, w1 = score(dict(base, VEG_LINE=float(best_vl), VEG_LINE_PER_KM=float(best_pk)))
    print("\npart de végétation par paysage MODIS (hors lacs)")
    print(" classe  PC1 médian   actuel  calibré")
    for c in (5, 1, 2, 4, 3):
        k = (cls == c) & (land == 1)
        pcm = np.median(pc1[k & (pc1 != nodata)])
        print(f"   {c}     {pcm:7.0f}    {w0[3][k].sum() / ground[k].sum():6.1%}  {w1[3][k].sum() / ground[k].sum():6.1%}")
    g = ground.sum()
    print(f"\nvégétation sur toute l'île : actuel {w0[3].sum() / g:.1%}, calibré {w1[3].sum() / g:.1%}")
    print(f"\n=> à reporter dans PARAMS : VEG_LINE={best_vl:g}, VEG_LINE_PER_KM={best_pk:g} "
          f"(Spearman {s0:.3f} -> {best_s:.3f})")


if __name__ == "__main__":
    main()
