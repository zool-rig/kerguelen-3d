#!/usr/bin/env python3
"""Compare nos couches aux données OpenStreetMap (après import_osm.sh et splat.py).

    1. Cotes d'altitude OSM (spot_heights.csv) contre notre MNT 30 m. Vérifie que les
       objets OSM tombent au bon endroit sur le relief (projection, emprise).
    2. Glaciers : la règle de neige de splat.py (seule, sans la glace OSM que la splat
       map intègre désormais) contre natural=glacier.
    3. Lacs : nos lacs détectés dans le MNT (lakes.tif) contre l'eau douce OSM.

Mesures : surfaces, et pour les masques l'IoU (intersection / union, 1 = identiques),
la précision (part de nos pixels confirmés par OSM) et le rappel (part des pixels OSM
que l'on retrouve).

Usage : python scripts/compare_osm.py     (n'écrit rien)
"""

import csv

import numpy as np
import rasterio

import splat

D = "data/processed/derived"
PX_KM2 = 30 * 30 / 1e6


def read(path, band=1):
    with rasterio.open(path) as src:
        return src.read(band), src.transform


def scores(ours, ref):
    inter = (ours & ref).sum()
    union = (ours | ref).sum()
    return dict(ours_km2=ours.sum() * PX_KM2, ref_km2=ref.sum() * PX_KM2,
                iou=inter / union, precision=inter / max(ours.sum(), 1),
                recall=inter / max(ref.sum(), 1))


def show(title, s, ours_name, ref_name):
    print(f"\n{title}")
    print(f"  {ours_name:28s} {s['ours_km2']:7.1f} km²")
    print(f"  {ref_name:28s} {s['ref_km2']:7.1f} km²")
    print(f"  IoU {s['iou']:.2f}   précision {s['precision']:.0%}   rappel {s['recall']:.0%}")


def main():
    z, transform = read("data/processed/kerguelen_local_30.tif")
    land = read(f"{D}/land.tif")[0] == 1

    # 1. Cotes d'altitude OSM contre MNT, au pixel le plus proche.
    rows, cols = z.shape
    diffs = []
    with open("data/processed/osm/spot_heights.csv", newline="") as f:
        for r in csv.DictReader(f):
            ele = float(r["ele"])
            i = int((float(r["x"]) - transform.c) / transform.a)
            j = int((float(r["y"]) - transform.f) / transform.e)
            if 0 <= i < cols and 0 <= j < rows and z[j, i] > -9000:
                # Le sommet du MNT peut être à un pixel près : max sur 3 x 3.
                diffs.append((z[max(j - 1, 0):j + 2, max(i - 1, 0):i + 2].max() - ele, r["osm"], ele))
    d = np.array([x[0] for x in diffs])
    print(f"Cotes d'altitude OSM : {len(d)}")
    print(f"  MNT - OSM : médiane {np.median(d):+.0f} m, écart absolu médian "
          f"{np.median(np.abs(d)):.0f} m, {np.mean(np.abs(d) < 50):.0%} à moins de 50 m")
    worst = sorted(diffs, key=lambda x: -abs(x[0]))[:5]
    print("  plus gros écarts : " + " ; ".join(f"{n} ({e:.0f} m, {dz:+.0f})" for dz, n, e in worst))

    # 1 bis. Sommets nommés : ils doivent tomber sur une crête du MNT (TPI > 0, le pixel
    # plus haut que la moyenne de son voisinage de ~600 m). Contrôle de position plus
    # robuste que les cotes, trop rares.
    tpi = read(f"{D}/tpi_300.tif")[0]
    peak_tpi = []
    with open("data/processed/osm/names.csv", newline="") as f:
        for r in csv.DictReader(f):
            if r["kind"] in ("peak", "volcano"):
                i = int((float(r["x"]) - transform.c) / transform.a)
                j = int((float(r["y"]) - transform.f) / transform.e)
                if 0 <= i < cols and 0 <= j < rows and land[j, i]:
                    peak_tpi.append(tpi[max(j - 1, 0):j + 2, max(i - 1, 0):i + 2].max())
    t = np.array(peak_tpi)
    print(f"Sommets nommés sur terre : {len(t)} ; sur une crête (TPI 300 m > 0) : "
          f"{np.mean(t > 0):.0%} ; TPI médian {np.median(t):+.0f} m "
          f"(sur toute l'île : {np.median(tpi[land]):+.0f} m)")

    # 2. Glaciers : neige = règle de neige > 50 %. On ne lit pas la splat map : son canal R
    # contient maintenant les glaciers OSM eux-mêmes.
    # Poids normalisés, comme dans la splat map, mais sans glace (ice = 0).
    L = splat.load_layers()
    snow = splat.splat_weights(L, ice=np.zeros_like(L["z"]))[0][0] >= 0.5
    glacier = read(f"{D}/osm_glaciers.tif")[0] == 1
    show("Neige / glaciers", scores(snow & land, glacier & land),
         "règle de neige (≥ 50 %)", "glaciers OSM")
    gz = z[glacier & land]
    print(f"  altitude des glaciers OSM : p5 {np.percentile(gz, 5):.0f} m, "
          f"médiane {np.median(gz):.0f} m, p95 {np.percentile(gz, 95):.0f} m")
    miss = glacier & land & ~snow
    print(f"  glacier OSM non couvert par notre neige : altitude médiane {np.median(z[miss]):.0f} m")

    # 3. Lacs : notre masque contre l'eau douce OSM (restreinte à la terre du MNT).
    lakes = read(f"{D}/lakes.tif")[0] == 1
    osm_lakes = (read(f"{D}/osm_lakes.tif")[0] == 1) & land
    show("Lacs", scores(lakes, osm_lakes), "nos lacs (MNT aplani)", "eau douce OSM (sur terre)")


if __name__ == "__main__":
    main()
