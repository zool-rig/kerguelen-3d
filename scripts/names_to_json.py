"""Toponymes de l'USD → JSON pour Godot (godot/assets/terrain/kerguelen_names.json).

Usage :
    python scripts/names_to_json.py [output/kerguelen_names.usda] [godot/assets/terrain/kerguelen_names.json]

Remplace le .glb LOD 600 (export_gltf.py), qui ne servait plus dans Godot qu'à porter les
toponymes en « extras » : ~100 Mo de maillage et de textures pour 1 200 points.

Une entrée par toponyme : [nom, kind, altitude, x, y, z], coordonnées Godot (= celles de
l'USD : x est, y altitude du MNT, z = −nord) ; altitude = kerguelen:elevation (−1 si
inconnue).
"""

import json
import sys
from pathlib import Path

from pxr import Usd, UsdGeom

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output/kerguelen_names.usda"
    dst = (Path(sys.argv[2]) if len(sys.argv) > 2
           else ROOT / "godot/assets/terrain/kerguelen_names.json")

    stage = Usd.Stage.Open(str(src))
    places = []
    for prim in stage.Traverse():
        name = prim.GetAttribute("kerguelen:name")
        if not name:
            continue
        pos = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(
            Usd.TimeCode.Default()).ExtractTranslation()
        elevation = prim.GetAttribute("kerguelen:elevation").Get()
        places.append([
            name.Get(),
            str(prim.GetAttribute("kerguelen:kind").Get() or "Other"),
            round(float(elevation), 1) if elevation is not None else -1.0,
            round(pos[0], 1), round(pos[1], 1), round(pos[2], 1),
        ])

    dst.parent.mkdir(parents=True, exist_ok=True)
    with open(dst, "w", encoding="utf-8") as f:
        f.write("[\n")
        f.write(",\n".join(json.dumps(p, ensure_ascii=False) for p in places))
        f.write("\n]\n")
    print(f"{len(places)} toponymes → {dst.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
