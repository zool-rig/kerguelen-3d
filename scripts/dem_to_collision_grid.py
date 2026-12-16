#!/usr/bin/env python3
"""MNT 120 m → grille d'altitudes brute pour Godot (altitude du sol en tout point).

    data/processed/kerguelen_local_120.tif (build_lods.sh)
    → godot/assets/terrain/kerguelen_height_120.bin (9 750 000 octets)

Format : float32 little-endian, sans en-tête, 1500 colonnes × 1625 lignes, en mètres.
Ligne 0 au nord, colonne 0 à l'ouest : l'altitude (j, i) est à l'indice j * 1500 + i.
Le nodata (mer) vaut 0 ; les altitudes négatives du MNT sont gardées telles quelles.

Les valeurs sont au centre des pixels, comme les sommets du maillage lod120.
Dans Godot (X est, −Z nord) : i = (X + 90 000) / 120 − 0,5, j = (Z + 110 000) / 120 − 0,5.

Usage : python scripts/dem_to_collision_grid.py
"""

from pathlib import Path

from dem_to_normalmap import read_dem


ROOT = Path(__file__).resolve().parent.parent
DEM = ROOT / "data/processed/kerguelen_local_120.tif"
OUT = ROOT / "godot" / "assets" / "terrain" / "kerguelen_height_120.bin"


def main():
    if not DEM.exists():
        raise SystemExit(f"{DEM.relative_to(ROOT)} absent : lancer scripts/build_lods.sh 120")
    h, *_ = read_dem(DEM, 0.)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    h.astype("<f4").tofile(OUT)
    print(f"Écrit : {OUT.relative_to(ROOT)} ({h.shape[1]} × {h.shape[0]}, "
          f"{OUT.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
