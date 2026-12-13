#!/usr/bin/env bash
# Couches dérivées du MNT 30 m, entrées de la texture procédurale.
# Toutes sur la même grille que le MNT (même -t_srs, même -te, 30 m), donc alignées
# sur la normal map et sur les UV du maillage.
#
# Usage : scripts/derive_layers.sh   (depuis n'importe où ; SEA_LEVEL=1 par défaut)
set -euo pipefail
cd "$(dirname "$0")/.."

DEM=data/processed/kerguelen_local_30.tif
OUT=data/processed/derived
SEA_LEVEL=${SEA_LEVEL:-1}
PY=${PY:-.venv/bin/python}
CO=(-co COMPRESS=DEFLATE -co TILED=YES)

mkdir -p "$OUT"

# Pente, en degrés (0 = plat, 90 = vertical).
# -compute_edges : calcule aussi la première et la dernière ligne/colonne au lieu de
# les laisser en nodata. Le MNT est en mètres en X, Y et Z, donc pas besoin de -s.
echo "pente"
gdaldem slope "$DEM" "$OUT/slope.tif" -compute_edges "${CO[@]}" -q

# Exposition (aspect) : direction vers laquelle descend la pente, en degrés,
# 0 = nord, 90 = est, sens horaire. Les zones plates valent -9999 (nodata).
# Le « nord » est celui de la grille tmerc : il s'écarte du vrai nord de moins de 1,5° sur l'emprise.
echo "exposition"
gdaldem aspect "$DEM" "$OUT/aspect.tif" -compute_edges "${CO[@]}" -q

# TPI (Topographic Position Index) : altitude moins la moyenne des 8 voisins.
# > 0 sur les crêtes, < 0 dans les creux. Fenêtre 3x3, donc échelle de 90 m.
# Les échelles plus larges (300 m, 1500 m) sont calculées par derive_layers.py.
echo "TPI 90 m"
gdaldem TPI "$DEM" "$OUT/tpi_90.tif" -compute_edges "${CO[@]}" -q

# Masque terre : 1 au-dessus du niveau de la mer, 0 sinon.
# --hideNoData : le nodata (-9999) est traité comme une valeur normale, donc il
# finit en mer (0) au lieu de rester nodata.
echo "masque terre"
gdal_calc.py -A "$DEM" --outfile="$OUT/land.tif" --calc="A > $SEA_LEVEL" \
  --type=Byte --hideNoData --NoDataValue=255 --overwrite --quiet \
  --co COMPRESS=DEFLATE --co TILED=YES   # gdal_calc.py veut --co, pas -co

# Distance à la côte, en mètres : distance de chaque pixel au pixel de mer (valeur 0
# du masque) le plus proche. -distunits GEO = unités de la projection (mètres),
# au lieu de pixels. Les pixels de mer valent 0.
echo "distance à la côte"
gdal_proximity.py "$OUT/land.tif" "$OUT/coast_dist.tif" -values 0 -distunits GEO \
  -ot Float32 "${CO[@]}" -q

# Même chose côté mer : distance de chaque pixel à la terre (valeur 1) la plus proche.
# Les pixels de terre valent 0. Sert de profondeur provisoire à la mer de Godot
# (sea_to_godot.py), en attendant la bathymétrie.
echo "distance à la terre (mer)"
gdal_proximity.py "$OUT/land.tif" "$OUT/sea_dist.tif" -values 1 -distunits GEO \
  -ot Float32 "${CO[@]}" -q

# Exposition en composantes continues, TPI multi-échelle, lacs bruts.
echo "nord/est + TPI 300 m / 1500 m + lacs bruts"
"$PY" scripts/derive_layers.py "$DEM" "$OUT"

# Lacs : on retire les groupes de moins de 20 pixels connectés (1,8 ha), qui sont du
# bruit (zones plates isolées) plutôt que de vrais lacs. gdal_sieve.py traite les deux
# valeurs : les petits trous dans un lac sont aussi bouchés. -8 : connexité par les
# 8 voisins (diagonales comprises).
echo "lacs (filtrage des petits groupes)"
# gdal_sieve.py n'accepte pas d'options de création (-co) : on écrit un fichier
# temporaire non compressé, puis gdal_translate le recopie compressé.
gdal_sieve.py -st 20 -8 -q "$OUT/lakes_raw.tif" "$OUT/lakes_sieved.tif"
gdal_translate -q "${CO[@]}" "$OUT/lakes_sieved.tif" "$OUT/lakes.tif"
rm "$OUT/lakes_sieved.tif"

echo "Couches écrites dans $OUT/"
