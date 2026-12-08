#!/usr/bin/env bash
# Vérifie que tout ce qu'il faut pour construire le projet est installé, et dit comment
# corriger ce qui manque. N'installe rien, n'écrit rien.
#
#   obligatoire : outils GDAL ≥ 3.8 (programmes + scripts gdal_*.py), pilotes OSM et GPKG,
#                 environnement Python .venv avec les paquets de requirements.txt
#   facultatif  : Blender (scène, export glTF), Godot (projet), données téléchargées
#
# Code de sortie : 0 si l'obligatoire est là, 1 sinon.
# Usage : scripts/check_env.sh [-q]     (-q : n'affiche que les problèmes)
set -uo pipefail
cd "$(dirname "$0")/.."

QUIET=0
[[ "${1:-}" == "-q" ]] && QUIET=1
PY=${PY:-.venv/bin/python}
ERR=0

ok()   { (( QUIET )) || printf '  ok    %s\n' "$1"; }
warn() { printf '  --    %s\n' "$1"; }
fail() { printf '  ERREUR %s\n' "$1"; ERR=1; }

# Commande d'installation de GDAL selon le système, pour les messages.
if [[ "$(uname)" == Darwin ]]; then
  GDAL_HINT="brew install gdal"
elif command -v dnf >/dev/null; then
  GDAL_HINT="sudo dnf install gdal python3-gdal"
else
  GDAL_HINT="sudo apt install gdal-bin python3-gdal"
fi

(( QUIET )) || echo "GDAL"
if ! command -v gdalinfo >/dev/null; then
  fail "GDAL absent → $GDAL_HINT"
else
  # « GDAL 3.12.2 "Chicoutimi", … » → 3.12.2
  ver=$(gdalinfo --version | sed -E 's/^GDAL ([0-9.]+).*/\1/')
  if printf '3.8\n%s\n' "$ver" | sort -V -C; then
    ok "version $ver"
  else
    fail "version $ver, il faut ≥ 3.8"
  fi
  missing_bin=() missing_py=()
  for t in gdalbuildvrt gdalwarp gdal_translate gdaldem gdal_rasterize ogr2ogr ogrinfo; do
    command -v "$t" >/dev/null || missing_bin+=("$t")
  done
  for t in gdal_calc.py gdal_proximity.py gdal_sieve.py; do
    command -v "$t" >/dev/null || missing_py+=("$t")
  done
  if (( ${#missing_bin[@]} )); then
    fail "manquant : ${missing_bin[*]} → $GDAL_HINT"
  else
    ok "programmes (gdalwarp, gdaldem, ogr2ogr…)"
  fi
  if (( ${#missing_py[@]} )); then
    # Sous Debian/Ubuntu, les scripts .py sont dans un paquet à part.
    fail "manquant : ${missing_py[*]} → $GDAL_HINT (python3-gdal fournit les scripts .py)"
  else
    ok "scripts gdal_calc.py, gdal_proximity.py, gdal_sieve.py"
  fi
  if command -v ogrinfo >/dev/null; then
    formats=$(ogrinfo --formats)
    for d in OSM GPKG; do
      if grep -qE "^\s*$d " <<<"$formats"; then ok "pilote $d"; else fail "pilote $d absent de GDAL"; fi
    done
  fi
fi

(( QUIET )) || echo "Python"
if [[ ! -x "$PY" ]]; then
  fail "pas d'environnement $PY → uv venv && uv pip install -r requirements.txt (ou scripts/build_all.sh, qui le crée)"
else
  ok "$("$PY" --version) ($PY)"
  # nom du module importé : nom dans requirements.txt
  for pair in numpy:numpy rasterio:rasterio pxr:usd-core PySide6:PySide6-Essentials; do
    mod=${pair%%:*} pkg=${pair#*:}
    if "$PY" -c "import $mod" 2>/dev/null; then
      ok "module $mod"
    else
      fail "module $mod absent → uv pip install -r requirements.txt ($pkg)"
    fi
  done
fi

(( QUIET )) || echo "Facultatif"
if command -v blender >/dev/null; then
  ok "$(blender --version 2>/dev/null | head -1)"
else
  warn "Blender absent : pas de scène Blender ni d'export glTF pour Godot"
fi
if command -v godot >/dev/null; then
  ok "Godot $(godot --version 2>/dev/null | head -1)"
else
  warn "Godot absent : pas de projet Godot"
fi

# Les données manquantes ne bloquent pas : build_all.sh les télécharge après la vérification.
if (( ! QUIET )); then
echo "Données"
n=$(ls data/raw/copernicus/*.tif 2>/dev/null | wc -l)
if (( n == 5 )); then ok "5 tuiles Copernicus"; else warn "$n tuile(s) Copernicus sur 5 → scripts/download_data.sh"; fi
if [[ -s data/raw/osm/kerguelen.osm ]]; then ok "extrait OSM"; else warn "pas d'extrait OSM → scripts/download_osm.sh"; fi
if [[ -d data/raw/modis_landscapes ]]; then
  ok "paysages MODIS"
else
  warn "pas de paysages MODIS (facultatif : seulement pour recalibrer la végétation)"
fi
fi

if (( ERR )); then
  echo "Il manque des outils obligatoires (voir docs/installation.md)."
elif (( ! QUIET )); then
  echo "Tout l'obligatoire est là."
fi
exit $ERR
