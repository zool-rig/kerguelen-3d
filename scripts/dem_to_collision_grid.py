#!/usr/bin/env python3
"""MNT 30 m → grille d'altitudes brute pour Godot (altitude du sol en tout point).

    data/processed/kerguelen_local_30.tif (build_lods.sh)
    → godot/assets/terrain/kerguelen_height_30.bin (78 000 000 octets)

Format : int16 little-endian, en décimètres, sans en-tête, 6000 colonnes × 6500 lignes.
Ligne 0 au nord, colonne 0 à l'ouest : l'altitude (j, i) est à l'octet 2 · (j · 6000 + i).
Le nodata (mer) vaut 0 ; les altitudes négatives du MNT sont gardées telles quelles.
L'int16 couvre ± 3 276,7 m (le mont Ross culmine à 1 850 m) au décimètre près : moitié
moins de mémoire qu'en float32 (156 Mo), pour une précision bien inférieure à celle du MNT.

Les valeurs sont au centre des pixels, comme les sommets des tuiles les plus fines
(make_tiles.py) et du maillage lod30. Dans Godot (X est, −Z nord) :
i = (X + 90 000) / 30 − 0,5, j = (Z + 110 000) / 30 − 0,5.

Usage : python scripts/dem_to_collision_grid.py
"""

from pathlib import Path

import numpy as np

from dem_to_normalmap import read_dem


ROOT = Path(__file__).resolve().parent.parent
DEM = ROOT / "data/processed/kerguelen_local_30.tif"
OUT = ROOT / "godot" / "assets" / "terrain" / "kerguelen_height_30.bin"


def main():
    if not DEM.exists():
        raise SystemExit(f"{DEM.relative_to(ROOT)} absent : lancer scripts/build_lods.sh 30")
    h, *_ = read_dem(DEM, 0.)
    dm = np.round(h.astype(np.float64) * 10)
    assert dm.min() >= -32768 and dm.max() <= 32767, "altitude hors de l'int16 en décimètres"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    dm.astype("<i2").tofile(OUT)
    print(f"Écrit : {OUT.relative_to(ROOT)} ({h.shape[1]} × {h.shape[0]}, "
          f"{OUT.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
