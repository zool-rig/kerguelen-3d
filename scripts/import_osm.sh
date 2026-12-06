#!/usr/bin/env bash
# Importe l'extrait OpenStreetMap (scripts/download_osm.sh) sur la grille de travail.
# Données © contributeurs OpenStreetMap, ODbL.
#
# Sorties :
#   data/processed/osm/kerguelen_osm.gpkg   toutes les couches OSM, en tmerc (mètres)
#   data/processed/osm/names.csv            toponymes : nom, type, x, y (tmerc), altitude OSM, surface
#   data/processed/osm/spot_heights.csv     cotes d'altitude (sommets dont le « nom » est un nombre)
#   data/processed/derived/osm_glaciers.tif 1 = glacier (natural=glacier), grille 30 m
#   data/processed/derived/osm_lakes.tif    1 = eau douce (lacs, mares, rivières), grille 30 m
#
# Usage : scripts/import_osm.sh
set -euo pipefail
cd "$(dirname "$0")/.."

SRC=data/raw/osm/kerguelen.osm
GPKG=data/processed/osm/kerguelen_osm.gpkg
NAMES=data/processed/osm/names.csv
SPOTS=data/processed/osm/spot_heights.csv
DER=data/processed/derived
T_SRS="+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m"
GRID=(-te -90000 -85000 90000 110000 -tr 30 30)
CO=(-co COMPRESS=DEFLATE -co TILED=YES)
mkdir -p "$(dirname "$GPKG")" "$DER"

# 1. OSM → GeoPackage reprojeté. Le pilote OSM de GDAL lit le fichier en flux, couche
# par couche : on convertit une fois pour toutes, puis toutes les requêtes portent sur le
# GeoPackage. Couches : points, lines, multilinestrings, multipolygons, other_relations.
# Les tags sans colonne dédiée sont dans other_tags (format hstore) : on les lit avec
# hstore_get_value(other_tags, 'clé').
echo "OSM → GeoPackage (tmerc)"
ogr2ogr -overwrite -t_srs "$T_SRS" -f GPKG "$GPKG" "$SRC"

# 2. Glaciers et eau douce → rasters sur la grille 30 m. -sql + -dialect sqlite :
# gdal_rasterize ne dessine que les géométries renvoyées par la requête.
# Eau douce : tout natural=water sauf les types marins (baies, fjords, chenaux…).
echo "glaciers et lacs → rasters 30 m"
gdal_rasterize -q -burn 1 "${GRID[@]}" -ot Byte -init 0 "${CO[@]}" -dialect sqlite \
  -sql "SELECT geom FROM multipolygons WHERE \"natural\" = 'glacier'" \
  "$GPKG" "$DER/osm_glaciers.tif"
gdal_rasterize -q -burn 1 "${GRID[@]}" -ot Byte -init 0 "${CO[@]}" -dialect sqlite \
  -sql "SELECT geom FROM multipolygons WHERE \"natural\" = 'water'
        AND COALESCE(hstore_get_value(other_tags, 'water'), '') NOT IN
            ('bay', 'fjord', 'channel', 'strait', 'detroit', 'anse', 'Estuaire')" \
  "$GPKG" "$DER/osm_lakes.tif"

# 3. Toponymes → CSV. Un point par objet nommé :
#   - points OSM tels quels ;
#   - polygones : ST_PointOnSurface, un point garanti à l'intérieur (le centroïde d'un
#     lac en croissant peut tomber dehors) ;
#   - rivières : le milieu de la ligne.
# Le type (kind) vient de place=*, natural=* ou waterway=* ; pour l'eau, de water=*
# (lake, bay, fjord…). Seuls les types géographiques sont gardés (pas les routes,
# bâtiments ni limites administratives). Quand un même nom et un même type existent en
# point et en polygone, on garde le polygone (le plus grand) : il donne la surface.
# Filtres :
#   - emprise de la grille : la requête ramène aussi les membres de grandes relations
#     (limites de la France…), donc des objets du monde entier (sommets des Alpes…) ;
#   - noms contenant au moins une lettre : « 423 » est une cote d'altitude saisie
#     comme nom, pas un toponyme.
echo "toponymes → CSV"
KINDS="'peak','volcano','saddle','ridge','valley','glacier','cliff','cape','peninsula',
       'isthmus','island','islet','archipelago','bay','fjord','channel','strait','detroit',
       'anse','lake','pond','lagoon','reservoir','river','stream','water','locality',
       'hamlet','village','town','isolated_dwelling','beach','shingle','wetland',
       'grassland','bare_rock','spring','cave_entrance'"
rm -f "$NAMES"
ogr2ogr -f CSV "$NAMES" "$GPKG" -dialect sqlite -sql "
WITH all_names AS (
  SELECT name, COALESCE(place, hstore_get_value(other_tags, 'natural')) AS kind,
         geom AS pt, hstore_get_value(other_tags, 'ele') AS ele, 0.0 AS area_km2,
         'node/' || osm_id AS osm
  FROM points WHERE name IS NOT NULL
  UNION ALL
  SELECT name,
         CASE WHEN \"natural\" = 'water' THEN COALESCE(hstore_get_value(other_tags, 'water'), 'water')
              ELSE COALESCE(\"natural\", place) END,
         ST_PointOnSurface(geom), hstore_get_value(other_tags, 'ele'), ST_Area(geom) / 1e6,
         CASE WHEN osm_id IS NOT NULL THEN 'relation/' || osm_id ELSE 'way/' || osm_way_id END
  FROM multipolygons WHERE name IS NOT NULL
  UNION ALL
  SELECT name, waterway, ST_Line_Interpolate_Point(geom, 0.5), NULL, 0.0, 'way/' || osm_id
  FROM lines WHERE name IS NOT NULL AND waterway IN ('river', 'stream')
),
ranked AS (
  SELECT *, ROW_NUMBER() OVER (PARTITION BY name, kind ORDER BY area_km2 DESC) AS rk
  FROM all_names
  WHERE kind IN ($KINDS)
    AND ST_X(pt) BETWEEN -90000 AND 90000 AND ST_Y(pt) BETWEEN -85000 AND 110000
    AND name GLOB '*[A-Za-zÀ-ÿ]*'
)
SELECT name, kind, ROUND(ST_X(pt), 1) AS x, ROUND(ST_Y(pt), 1) AS y, ele,
       ROUND(area_km2, 3) AS area_km2, osm
FROM ranked WHERE rk = 1 ORDER BY kind, name"

# 4. Cotes d'altitude : aux Kerguelen, aucun sommet OSM n'a de tag ele, mais certains
# ont pour « nom » leur altitude (« 423 »). Utiles pour vérifier l'alignement sur le MNT.
echo "cotes d'altitude → CSV"
rm -f "$SPOTS"
ogr2ogr -f CSV "$SPOTS" "$GPKG" -dialect sqlite -sql "
SELECT CAST(name AS REAL) AS ele, ROUND(ST_X(geom), 1) AS x, ROUND(ST_Y(geom), 1) AS y,
       'node/' || osm_id AS osm
FROM points
WHERE hstore_get_value(other_tags, 'natural') IN ('peak', 'volcano')
  AND name NOT GLOB '*[^0-9]*' AND name <> ''
  AND ST_X(geom) BETWEEN -90000 AND 90000 AND ST_Y(geom) BETWEEN -85000 AND 110000"

echo "Écrit : $GPKG, $NAMES, $SPOTS, $DER/osm_glaciers.tif, $DER/osm_lakes.tif"
echo "toponymes : $(($(wc -l < "$NAMES") - 1)), cotes d'altitude : $(($(wc -l < "$SPOTS") - 1))"
