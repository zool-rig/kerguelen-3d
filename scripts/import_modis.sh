#!/usr/bin/env bash
# Ramène le jeu « Five Radiometric Landscapes of Kerguelen Islands » (Lemettais et al.
# 2025, MODIS NDVI 250 m, doi:10.57745/2E1IKK) sur la grille de travail (tmerc, 30 m).
#
# Entrée  : data/raw/modis_landscapes/  (shapefile des 5 paysages + raster ACP 4 bandes)
# Sorties : data/processed/derived/modis_landscapes.tif  classe 1-5, 0 = hors carte
#           data/processed/derived/modis_pca.tif         4 composantes de l'ACP du NDVI
#
# Usage : scripts/import_modis.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SRC=data/raw/modis_landscapes
OUT=data/processed/derived
T_SRS="+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m"
TE=(-te -90000 -85000 90000 110000)
CO=(-co COMPRESS=DEFLATE -co TILED=YES)
mkdir -p "$OUT"

# Vecteur : on le reprojette d'abord (ogr2ogr), puis on le « peint » sur la grille
# (gdal_rasterize). gdal_rasterize ne reprojette pas : le vecteur doit déjà être dans la
# projection de la grille. -nlt PROMOTE_TO_MULTI : certains paysages sont en plusieurs
# morceaux (multipolygones).
echo "paysages : reprojection"
ogr2ogr -overwrite -nlt PROMOTE_TO_MULTI -t_srs "$T_SRS" \
  "$OUT/modis_landscapes_tmerc.gpkg" "$SRC/radiometrics_landscape_Kerguelen.shp"

# -a label : la valeur écrite dans chaque pixel est le champ « label » du polygone.
# -init 0 : pixels hors de tout polygone (hors carte : glaciers, hautes altitudes, mer).
echo "paysages : rasterisation"
gdal_rasterize -q -a label "${TE[@]}" -tr 30 30 -ot Byte -init 0 -a_nodata 255 "${CO[@]}" \
  "$OUT/modis_landscapes_tmerc.gpkg" "$OUT/modis_landscapes.tif"

# Raster continu (composantes de l'ACP) : bilinéaire autorisé, contrairement aux classes.
echo "ACP du NDVI : reprojection"
gdalwarp -overwrite -q -t_srs "$T_SRS" "${TE[@]}" -tr 30 30 -r bilinear "${CO[@]}" \
  "$SRC/PCA_4PC_MODIS_NDVI_2003_2022" "$OUT/modis_pca.tif"

echo "Écrit : $OUT/modis_landscapes.tif, $OUT/modis_pca.tif"
