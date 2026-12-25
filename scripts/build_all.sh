#!/usr/bin/env bash
# Construit tout le projet, de l'installation de l'environnement Python aux sorties.
#
# Chaque étape ne se relance que si l'une de ses sorties manque, ou si l'une de ses
# entrées (données ou script) est plus récente qu'une sortie : modifier PARAMS dans
# splat.py relance la splat map, l'albedo et la racine USD, et rien d'autre.
#
# Cibles (plusieurs possibles, défaut : usd) :
#   usd      environnement Python, téléchargements, MNT, maillages, textures, noms → output/kerguelen.usda
#   udim     + textures UDIM 10 m et 7,5 m (~10 min)
#   blender  + scenes/kerguelen.blend
#   godot    + tuiles du terrain (il faut les UDIM 7,5 m : cible udim), toponymes glTF, grille d'altitudes,
#            distance en mer, minimap et icônes pour godot/ (à relancer après un pull)
#   all      tout
#
# Usage : scripts/build_all.sh [-h] [-f] [cibles…]   (-f : tout recalculer, sans retélécharger ; -h, --help : cette aide)
#   ex. scripts/build_all.sh godot
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  # l'aide est le commentaire d'en-tête (lignes après le shebang, jusqu'à set -euo)
  sed -n '2,/^set -euo/{/^#/s/^# \{0,1\}//p}' "$0"
  exit 0
fi

FORCE=0
if [[ "${1:-}" == "-f" ]]; then FORCE=1; shift; fi
TARGETS=" ${*:-usd} "
[[ "$TARGETS" == *" all "* ]] && TARGETS=" usd udim blender godot "
for t in $TARGETS; do
  [[ " usd udim blender godot " == *" $t "* ]] || { echo "cible inconnue : $t" >&2; exit 2; }
done
want() { [[ "$TARGETS" == *" $1 "* ]]; }

PY=.venv/bin/python
export PY   # lu par build_lods.sh et derive_layers.sh

# step NOM "sorties…" "entrées…" commande…
# Lance la commande si -f, si une sortie manque ou si une entrée est plus récente qu'une
# sortie. Une entrée absente est ignorée (cas des couches facultatives).
step() {
  local name=$1 outs=$2 ins=$3; shift 3
  local run=$FORCE o i
  for o in $outs; do
    [[ -e "$o" ]] || { run=1; break; }
    for i in $ins; do
      [[ "$i" -nt "$o" ]] && { run=1; break 2; }
    done
  done
  if (( run )); then
    echo "== $name"
    "$@"
  else
    echo "   $name : à jour"
  fi
}

# --- Environnement Python ----------------------------------------------------------
if [[ ! -x "$PY" ]]; then
  echo "== environnement Python (.venv)"
  if command -v uv >/dev/null; then
    uv venv -q .venv
  else
    python3 -m venv .venv
  fi
fi
# Réinstalle si requirements.txt a changé depuis la dernière installation.
STAMP=.venv/.requirements.stamp
step "paquets Python" "$STAMP" "requirements.txt" \
  bash -c 'if command -v uv >/dev/null; then uv pip install -q -p .venv -r requirements.txt;
           else .venv/bin/pip install -q -r requirements.txt; fi && touch '"$STAMP"

scripts/check_env.sh -q || exit 1

# --- Données (les deux scripts ne retéléchargent pas ce qui est déjà là) -------------
echo "== téléchargements"
scripts/download_data.sh | grep -v '^déjà là' || true
scripts/download_osm.sh

# --- Terrain -------------------------------------------------------------------------
TILES=$(ls data/raw/copernicus/*.tif)
mkdir -p data/processed output
# Le VRT stocke des chemins relatifs à son emplacement : on le construit depuis son dossier.
step "mosaïque" "data/processed/kerguelen.vrt" "$TILES" \
  bash -c 'cd data/processed && gdalbuildvrt -q -overwrite kerguelen.vrt ../raw/copernicus/*.tif'

# build_lods.sh gère lui-même ce qui est déjà fait (et appelle assemble_usd.py).
echo "== LOD"
if (( FORCE )); then scripts/build_lods.sh -f; else scripts/build_lods.sh; fi

DEM30=data/processed/kerguelen_local_30.tif
D=data/processed/derived
step "couches dérivées" \
  "$D/land.tif $D/slope.tif $D/aspect.tif $D/northness.tif $D/eastness.tif $D/tpi_90.tif $D/tpi_300.tif $D/tpi_1500.tif $D/coast_dist.tif $D/sea_dist.tif $D/lakes.tif" \
  "$DEM30 scripts/derive_layers.sh scripts/derive_layers.py" \
  scripts/derive_layers.sh

# --- OpenStreetMap -------------------------------------------------------------------
NAMES=data/processed/osm/names.csv
step "import OSM" \
  "data/processed/osm/kerguelen_osm.gpkg $NAMES $D/osm_glaciers.tif $D/osm_lakes.tif" \
  "data/raw/osm/kerguelen.osm scripts/import_osm.sh" \
  scripts/import_osm.sh

# --- Textures ------------------------------------------------------------------------
LAYERS="$DEM30 $D/land.tif $D/slope.tif $D/northness.tif $D/eastness.tif $D/tpi_300.tif $D/tpi_1500.tif $D/coast_dist.tif $D/lakes.tif $D/osm_glaciers.tif $D/osm_lakes.tif"
SPLAT=output/kerguelen_splat_30.png
WATER=output/kerguelen_water_30.png
ALBEDO=output/kerguelen_albedo_30.png
step "splat map" "$SPLAT $WATER" "$LAYERS scripts/splat.py" \
  "$PY" scripts/splat.py
step "albedo" "$ALBEDO" "$SPLAT $WATER $D/land.tif scripts/splat_to_albedo.py" \
  "$PY" scripts/splat_to_albedo.py

if want udim; then
  for f in 3 4; do
    # 1001 + (f-1) + 10 (f-1) : dernière tuile, écrite en dernier.
    last=$((1001 + (f - 1) * 11))
    step "textures UDIM ×$f" \
      "output/udim/kerguelen_albedo_x$f.$last.png output/udim/kerguelen_water_x$f.$last.png" \
      "$LAYERS scripts/splat.py scripts/splat_to_albedo.py scripts/hires_textures.py" \
      "$PY" scripts/hires_textures.py --factor "$f"
  done
fi

# --- USD -----------------------------------------------------------------------------
NAMES_USD=output/kerguelen_names.usda
step "noms de lieux (USD)" "$NAMES_USD" "$NAMES $DEM30 scripts/names_to_usd.py" \
  "$PY" scripts/names_to_usd.py

ROOT_USD=output/kerguelen.usda
step "racine USD" "$ROOT_USD" \
  "$(ls output/terrain_lod*.usdc output/kerguelen_normal_30_lod*.png output/udim/*.png 2>/dev/null) $ALBEDO $WATER $NAMES_USD scripts/assemble_usd.py" \
  "$PY" scripts/assemble_usd.py

# --- Blender et Godot ----------------------------------------------------------------
if want blender; then
  step "scène Blender" "scenes/kerguelen.blend" \
    "$ROOT_USD output/terrain_lod120.usdc $ALBEDO scripts/build_scene.py" \
    blender -b -q --python scripts/build_scene.py
fi

if want godot; then
  step "tuiles du terrain (Godot)" "godot/assets/tiles/tiles.json" \
    "$DEM30 output/udim/kerguelen_albedo_x4.1034.png scripts/make_tiles.py scripts/dem_to_normalmap.py scripts/rtin.py" \
    "$PY" scripts/make_tiles.py
  # le maillage du .glb est remplacé par les tuiles : seul le LOD 600 (léger) est exporté,
  # pour ses toponymes
  step "toponymes glTF" "godot/assets/terrain/kerguelen_lod600.glb" \
    "$ROOT_USD output/terrain_lod600.usdc $ALBEDO $WATER scripts/build_scene.py scripts/export_gltf.py" \
    blender -b -q --python scripts/export_gltf.py -- --lod 600
  step "grille d'altitudes (Godot)" "godot/assets/terrain/kerguelen_height_120.bin" \
    "data/processed/kerguelen_local_120.tif scripts/dem_to_collision_grid.py scripts/dem_to_normalmap.py" \
    "$PY" scripts/dem_to_collision_grid.py
  step "distance en mer (Godot)" "godot/assets/terrain/kerguelen_sea_dist.png" \
    "$D/sea_dist.tif scripts/sea_to_godot.py" \
    "$PY" scripts/sea_to_godot.py
  step "texture de la minimap" "godot/assets/terrain/kerguelen_minimap.png" \
    "$DEM30 $D/land.tif $D/sea_dist.tif $D/osm_glaciers.tif $WATER scripts/minimap_texture.py" \
    "$PY" scripts/minimap_texture.py
  step "icônes" "godot/assets/icons/Peaks.png godot/assets/icons/eye_open.png godot/assets/icons/player.png godot/assets/icons/map_marker.png godot/assets/icons/map_marker_outline.png" "scripts/make_icons.py" \
    "$PY" scripts/make_icons.py
fi

echo "Terminé."
want godot && echo "Lancer : godot --path godot"
exit 0
