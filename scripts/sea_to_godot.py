#!/usr/bin/env python3
"""Distance à la côte en mer → texture pour le shader de mer de Godot.

    data/processed/derived/sea_dist.tif (derive_layers.sh, 30 m, mètres, 0 sur terre)
    → godot/assets/terrain/kerguelen_sea_dist.png (niveaux de gris 8 bits, 6000 × 6500)

Encodage en racine carrée, pour garder de la précision près du rivage (écume) :
    v = sqrt(min(d, D_MAX) / D_MAX)          v de 0 à 1, stocké en 0–255
    d = D_MAX · v²                           décodage dans le shader
Avec D_MAX = 10 km : un niveau vaut ~0,8 m au rivage, ~6 m à 60 m, ~55 m à 5 km.
Au-delà de 10 km, v = 1 (le large). Hors de l'emprise de la texture, le shader doit
aussi considérer qu'on est au large.

La texture couvre exactement l'emprise -te (-90 000, -85 000) → (90 000, 110 000), comme
le terrain : u = (x + 90 000) / 180 000 vers l'est, v = (110 000 − y) / 195 000 vers le
sud (ligne 0 = nord). Dans Godot (X est, −Z nord) : u = (X + 90 000) / 180 000,
v = (Z + 110 000) / 195 000.

Import Godot : la texture est une donnée, pas une image. Le script écrit à côté un
.import minimal (sans perte, mipmaps, pas de passage en compression VRAM quand Godot la
voit servir en 3D : la compression ferait des marches dans le dégradé). Godot le
complète au premier import.

Usage : python scripts/sea_to_godot.py
"""

from pathlib import Path

import numpy as np
import rasterio
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data/processed/derived/sea_dist.tif"
OUT = ROOT / "godot/assets/terrain/kerguelen_sea_dist.png"
D_MAX = 10_000.0   # m : au-delà, le large
IMPORT = """[remap]

importer="texture"
type="CompressedTexture2D"
uid="uid://s046o4xsfmvx"

[params]

compress/mode=0
mipmaps/generate=true
detect_3d/compress_to=0
"""


def main():
    if not SRC.exists():
        raise SystemExit(f"{SRC.relative_to(ROOT)} absent : lancer scripts/derive_layers.sh")
    with rasterio.open(SRC) as src:
        d = src.read(1).astype(np.float64)
        b = src.bounds
    assert (b.left, b.bottom, b.right, b.top) == (-90000, -85000, 90000, 110000), b
    v = np.sqrt(np.clip(d, 0.0, D_MAX) / D_MAX)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.round(v * 255).astype(np.uint8), mode="L").save(OUT, optimize=True)
    imp = OUT.with_name(OUT.name + ".import")
    if not imp.exists() or "detect_3d/compress_to=0" not in imp.read_text():
        imp.write_text(IMPORT)   # réglages d'import (uid fixe : main.tscn y fait référence)
    print(f"Écrit : {OUT.relative_to(ROOT)} ({d.shape[1]} × {d.shape[0]}, "
          f"{OUT.stat().st_size / 1e6:.1f} Mo)")


if __name__ == "__main__":
    main()
