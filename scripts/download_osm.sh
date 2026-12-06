#!/usr/bin/env bash
# Télécharge l'extrait OpenStreetMap des Kerguelen via l'API Overpass.
# Requête : scripts/osm/kerguelen.overpassql. Données © contributeurs OpenStreetMap, ODbL.
#
# Usage : scripts/download_osm.sh [-f]    (-f : retélécharger même si le fichier existe)
# ~50 Mo, ~40 s. Le serveur Overpass est partagé : ne pas lancer en boucle.
set -euo pipefail
cd "$(dirname "$0")/.."

OUT=data/raw/osm/kerguelen.osm
QUERY=scripts/osm/kerguelen.overpassql
mkdir -p "$(dirname "$OUT")"

if [[ -f "$OUT" && "${1:-}" != "-f" ]]; then
  echo "déjà là : $OUT (-f pour retélécharger)"
  exit 0
fi

echo "requête Overpass…"
curl -fsS -A "kerguelen-terrain-script" --data-urlencode "data@$QUERY" \
  https://overpass-api.de/api/interpreter -o "$OUT.tmp"
mv "$OUT.tmp" "$OUT"
# La date de l'instantané OSM est dans l'en-tête du fichier.
grep -m1 -o 'osm_base="[^"]*"' "$OUT" || true
echo "Écrit : $OUT"
