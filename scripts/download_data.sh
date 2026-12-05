#!/usr/bin/env bash
# Télécharge les données brutes qui ne sont pas versionnées dans git.
#
#   - Copernicus DEM GLO-30 : automatique, depuis la copie publique sur AWS (sans compte).
#   - Jeux INRAE et MODIS (Recherche Data Gouv) : le site bloque les téléchargements
#     automatiques, ils se récupèrent à la main dans un navigateur (voir le README).
#
# Usage : scripts/download_data.sh   (ne retélécharge pas les fichiers déjà présents)
set -euo pipefail
cd "$(dirname "$0")/.."

DST=data/raw/copernicus
BASE=https://copernicus-dem-30m.s3.eu-central-1.amazonaws.com
mkdir -p "$DST"

# Tuiles de 1° x 1°, nommées d'après leur coin sud-ouest. Kerguelen : S49 et S50 x E068
# à E070. S49_E070 n'existe pas (que de la mer), d'où 5 tuiles et pas 6.
for tile in S49_00_E068 S49_00_E069 S50_00_E068 S50_00_E069 S50_00_E070; do
  name="Copernicus_DSM_COG_10_${tile}_00_DEM"
  if [[ -f "$DST/$name.tif" ]]; then
    echo "déjà là : $name.tif"
  else
    echo "téléchargement : $name.tif"
    curl -fsSL -o "$DST/$name.tif" "$BASE/$name/$name.tif"
  fi
done

for dir in data/raw/inrae data/raw/modis_landscapes; do
  [[ -d "$dir" ]] || echo "À récupérer à la main (voir README, « Données ») : $dir/"
done
