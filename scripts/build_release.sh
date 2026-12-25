#!/usr/bin/env bash
# Archives de la release GitHub → output/release/*.zip (après scripts/build_all.sh all).
#
# Usage : scripts/build_release.sh [VERSION]      (défaut : v1.0)
#
#   kerguelen-usd-VERSION.zip             racine USD (variants lod et textures), maillages,
#                                         normal maps, textures 30 m et UDIM, toponymes
#   kerguelen-blender-VERSION.zip         scène Blender (LOD 120, textures 30 m) avec ses
#                                         textures empaquetées dans le .blend
#   kerguelen-godot-linux-VERSION.zip     le jeu complet (tuiles jusqu'à 30 m), Linux x86_64
#   kerguelen-godot-windows-VERSION.zip   idem, Windows x86_64
#
# Chaque archive contient LICENSE (code, MIT) et ATTRIBUTION.txt (sources des données).
# Publication : gh release create VERSION output/release/*.zip (voir docs/organisation.md).
set -euo pipefail
cd "$(dirname "$0")/.."

VERSION=${1:-v1.0}
REL=output/release
rm -rf "$REL"
mkdir -p "$REL"

cat > "$REL/ATTRIBUTION.txt" <<'EOF'
Kerguelen 3D — https://github.com/zool-rig/kerguelen-3d

Code : licence MIT (LICENSE). Les données produites dérivent des sources suivantes,
dont elles gardent les licences.
Code: MIT licence (LICENSE). The generated data derive from the sources below and keep
their licences.

Relief / elevation
  Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH
  2014-2018, provided under COPERNICUS by the European Union and ESA.

Toponymes, glaciers, lacs / place names, glaciers, lakes
  © OpenStreetMap contributors, Open Database License (ODbL) 1.0,
  https://www.openstreetmap.org/copyright
  Les toponymes (kerguelen_names.usda, noms de la scène Blender et du jeu) sont une
  base de données dérivée d'OpenStreetMap, sous ODbL.
  The place names are a database derived from OpenStreetMap, under the ODbL.

Calibrage de la végétation / vegetation calibration
  Lemettais L., Masson E., Fourcy D. et al. (2025), Five Radiometric Landscapes of
  Kerguelen Islands, Recherche Data Gouv, doi:10.57745/2E1IKK (MODIS MOD13Q1 NDVI).
  Seuls des paramètres en sont tirés ; aucune donnée n'est redistribuée.
  Only parameters are derived from it; no data is redistributed.

Moteur du jeu / game engine
  Godot Engine, MIT licence, https://godotengine.org/license
EOF

# zip_dir NOM DOSSIER : DOSSIER (avec LICENSE et ATTRIBUTION.txt) → $REL/NOM-VERSION.zip
zip_dir() {
  cp LICENSE "$REL/ATTRIBUTION.txt" "$2/"
  (cd "$(dirname "$2")" && zip -q -r "$OLDPWD/$REL/$1-$VERSION.zip" "$(basename "$2")")
  echo "$REL/$1-$VERSION.zip : $(du -h "$REL/$1-$VERSION.zip" | cut -f1)"
}

# --- USD : la racine et tout ce qu'elle référence (chemins relatifs ./…) --------------
USD=$REL/kerguelen-usd
mkdir -p "$USD/udim"
cp output/kerguelen.usda output/kerguelen_names.usda \
   output/terrain_lod{30,60,120,600}.usdc output/terrain_lod30_rtin20_c60.usdc \
   output/kerguelen_normal_30_lod{60,120,600}.png output/kerguelen_normal_30_lod30_rtin20_c60.png \
   output/kerguelen_{albedo,water,splat}_30.png "$USD/"
cp output/udim/*.png "$USD/udim/"
# toute référence @./…@ de la racine doit être dans l'archive
grep -o '@\./[^@]*@' "$USD/kerguelen.usda" | tr -d '@' | sort -u | while read -r f; do
  if [[ "$f" == *"<UDIM>"* ]]; then
    ls "$USD/${f/<UDIM>/1001}" >/dev/null
  else
    ls "$USD/$f" >/dev/null
  fi
done
zip_dir kerguelen-usd "$USD"

# --- Blender : textures empaquetées dans le .blend ----------------------------------
BL=$REL/kerguelen-blender
mkdir -p "$BL"
blender -b -q scenes/kerguelen.blend --python-expr "
import bpy
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath='$PWD/$BL/kerguelen.blend', compress=True, copy=True)
" 2>&1 | grep -iE "error" || true
zip_dir kerguelen-blender "$BL"

# --- Godot : jeu complet pour Linux et Windows ---------------------------------------
godot --headless --path godot --import 2>&1 | grep -E "ERROR" || true
for os in linux windows; do
  preset=$([[ $os == linux ]] && echo Linux || echo Windows)
  exe=$([[ $os == linux ]] && echo Kerguelen.x86_64 || echo Kerguelen.exe)
  dir=$REL/kerguelen-godot-$os
  mkdir -p "$dir"
  godot --headless --path godot --export-release "$preset" "$PWD/$dir/$exe" 2>&1 \
    | grep -E "ERROR" || true
  zip_dir "kerguelen-godot-$os" "$dir"
done
