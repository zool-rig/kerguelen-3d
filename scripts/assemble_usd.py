#!/usr/bin/env python3
"""Écrit le fichier USD racine output/kerguelen.usda : le terrain en variantSet « lod ».

    /Kerguelen                  Xform, defaultPrim, variantSet lod = lod30 | lod60 | lod120 | lod600
      Terrain                   défini dans chaque variant : payload vers terrain_lodN.usdc
        kerguelen:resolution    résolution du maillage, en m
        kerguelen:normalMap     normal map tangente propre à ce maillage (absente au LOD 30)

Pourquoi un variantSet et des payloads :
    - un variantSet sert à **choisir** une version (les sublayers, eux, s'empilent) ;
    - le payload rend le chargement différé : le LOD 30 (~8 M sommets) n'est lu que s'il
      est sélectionné, ou pas du tout si la scène est ouverte sans charger les payloads.

Chaque terrain_lodN.usdc vient de tif_to_usd.py (/Kerguelen/terrain) : le payload vise
ce prim directement, pour que le maillage arrive en /Kerguelen/Terrain sans Xform
intermédiaire. La normal map dépend du maillage (elle encode l'écart entre le relief
30 m et la normale du maillage) : elle est donc rangée dans le variant, avec lui. Le
futur matériau UsdPreviewSurface la lira là.

Chemins d'assets relatifs à la racine (./terrain_lod120.usdc) : output/ se déplace
d'un bloc.

Usage : python scripts/assemble_usd.py [--default lod120]   (après build_lods.sh)
"""

import argparse
import re
from pathlib import Path

from pxr import Sdf, Usd, UsdGeom

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
OUT = OUTPUT / "kerguelen.usda"
MESH_PATH = "/Kerguelen/terrain"     # prim du maillage dans terrain_lodN.usdc


def find_lods():
    """{résolution en m: fichier}, triés du plus fin au plus grossier."""
    lods = {}
    for p in OUTPUT.glob("terrain_lod*.usdc"):
        m = re.fullmatch(r"terrain_lod(\d+)\.usdc", p.name)
        if m:
            lods[int(m.group(1))] = p
    return dict(sorted(lods.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--default", default="lod120", help="variant sélectionné (défaut lod120)")
    args = ap.parse_args()

    lods = find_lods()
    if not lods:
        raise SystemExit("aucun output/terrain_lodN.usdc : lancer scripts/build_lods.sh")
    names = [f"lod{n}" for n in lods]
    default = args.default if args.default in names else names[len(names) // 2]

    stage = Usd.Stage.CreateNew(str(OUT))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.LinearUnits.meters)
    root = UsdGeom.Xform.Define(stage, "/Kerguelen").GetPrim()
    stage.SetDefaultPrim(root)
    root.SetDocumentation(
        "Archipel des Kerguelen, Copernicus DEM GLO-30. Transverse Mercator locale "
        "(+proj=tmerc +lat_0=-49.35 +lon_0=69.5), X est, -Z nord, Y haut, mètres.")

    vset = root.GetVariantSets().AddVariantSet("lod")
    for n, path in lods.items():
        name = f"lod{n}"
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            terrain = stage.DefinePrim("/Kerguelen/Terrain")
            terrain.GetPayloads().AddPayload(f"./{path.name}", Sdf.Path(MESH_PATH))
            terrain.CreateAttribute("kerguelen:resolution", Sdf.ValueTypeNames.Float,
                                    custom=True).Set(float(n))
            normal = OUTPUT / f"kerguelen_normal_30_lod{n}.png"
            if normal.exists():
                terrain.CreateAttribute("kerguelen:normalMap", Sdf.ValueTypeNames.Asset,
                                        custom=True).Set(Sdf.AssetPath(f"./{normal.name}"))
    vset.SetVariantSelection(default)

    stage.GetRootLayer().Save()
    print(f"Écrit : {OUT.relative_to(ROOT)}  variants {', '.join(names)} (défaut {default})")


if __name__ == "__main__":
    main()
