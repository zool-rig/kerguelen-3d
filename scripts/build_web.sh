#!/usr/bin/env bash
# Version web du projet Godot (GitHub Pages) → output/web/ (index.html, .wasm, .pck…).
#
# Usage : scripts/build_web.sh        (après scripts/build_all.sh godot)
# Test :  python -m http.server -d output/web 8000   puis http://localhost:8000
#
# GitHub Pages refuse les fichiers de plus de 100 Mo, et le .pck est un seul fichier : le
# projet de bureau (~500 Mo importé) est copié dans output/web_project et allégé, sans
# toucher à godot/ :
#   - tuiles jusqu'au niveau 4 (pas de 60 m) : le niveau 5 (30 m) pèse à lui seul ~300 Mo
#     importé ; tiles.json réécrit sans lui ;
#   - textures des tuiles importées en WebP avec perte (compress/mode=1) au lieu de S3TC :
#     ~10 fois plus léger dans le .pck, décodées au chargement ;
#   - grille d'altitudes 60 m (un sommet sur deux, comme les tuiles du niveau 4) au lieu
#     de 30 m : 19,5 Mo au lieu de 78 ;
#   - sans les .glb (les toponymes sont dans kerguelen_names.json).
# Aperçu pour le partage du lien (Open Graph) : balises dans html/head_include
# (export_presets.cfg), image preview.jpg écrite par web_preview.py à partir d'une
# capture de doc_godot.gd.
# Export sans threads (variant/thread_support=false dans export_presets.cfg) : Pages
# n'envoie pas les en-têtes COOP/COEP qu'exigent les threads WebAssembly. Le rendu web
# est toujours Compatibility (WebGL 2).
set -euo pipefail
cd "$(dirname "$0")/.."

WEB=output/web_project
OUT=output/web
PY=.venv/bin/python
QUALITY=${QUALITY:-0.8}   # qualité WebP des textures des tuiles

rm -rf "$WEB" "$OUT"
mkdir -p "$WEB" "$OUT"
rsync -a \
  --exclude .godot \
  --exclude 'assets/tiles/L5' \
  --exclude 'assets/terrain/kerguelen_lod*' \
  --exclude 'assets/terrain/kerguelen_height_30.bin' \
  godot/ "$WEB/"

"$PY" - "$WEB" "$QUALITY" <<'EOF'
import json, re, sys
from pathlib import Path
import numpy as np

web, quality = Path(sys.argv[1]), sys.argv[2]

# grille 60 m : un sommet sur deux de la grille 30 m (ligne 0 au nord)
h = np.fromfile("godot/assets/terrain/kerguelen_height_30.bin", dtype="<i2").reshape(6500, 6000)
h[::2, ::2].copy().tofile(web / "assets/terrain/kerguelen_height_60.bin")

# tiles.json sans le niveau le plus fin
p = web / "assets/tiles/tiles.json"
index = json.loads(p.read_text())
leaf = index["levels"] - 1
index["levels"] = leaf
index["leaf_spacing"] *= 2
index["tiles"] = {k: v for k, v in index["tiles"].items() if int(k.split("/")[0]) < leaf}
p.write_text(json.dumps(index, indent=1))

# textures des tuiles : WebP avec perte au lieu de S3TC
n = 0
for imp in (web / "assets/tiles").glob("L*/*.import"):
    s = imp.read_text()
    s = re.sub(r"(?m)^compress/mode=.*$", "compress/mode=1", s)
    s = re.sub(r"(?m)^compress/lossy_quality=.*$", f"compress/lossy_quality={quality}", s)
    imp.write_text(s)
    n += 1
print(f"grille 60 m, tiles.json sans le niveau {leaf}, {n} textures en WebP ({quality})")
EOF

godot --headless --path "$WEB" --import 2>&1 | grep -E "ERROR|WARNING" || true
godot --headless --path "$WEB" --export-release Web "$PWD/$OUT/index.html" 2>&1 \
  | grep -E "ERROR|WARNING" || true
if [[ -e output/doc_renders/godot_rtin_a.png ]]; then
  "$PY" scripts/web_preview.py
else
  echo "pas de output/doc_renders/godot_rtin_a.png (doc_godot.gd) : pas d'image d'aperçu" >&2
fi
touch "$OUT/.nojekyll"
ls -la "$OUT"
