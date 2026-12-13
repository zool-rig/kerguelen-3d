#!/usr/bin/env python3
"""Écrit le fichier USD racine output/kerguelen.usda : terrain en LOD et son matériau.

    /Kerguelen                   Xform, defaultPrim
      variantSet lod      = lod30 | lod60 | lod120 (défaut) | lod600 | lod30_rtin20_c60 …
      variantSet textures = tex30m (défaut) | tex10m | tex7m5   (selon les fichiers présents)
      Terrain                    maillage : payload vers terrain_<variant>.usdc (variant lod)
        kerguelen:resolution     résolution du MNT du maillage, en m
        kerguelen:rtinMaxError   seuil RTIN en m (variants RTIN seulement)
        kerguelen:rtinCoast      pas de la côte en m (variants lodN_rtinS_cC)
        material:binding         → Looks/Terrain
      Looks/Terrain              Material
        Surface                  UsdPreviewSurface
        StReader                 UsdPrimvarReader_float2, primvar st
        UdimSt                   UsdPrimvarReader_float2, primvar st_x3 / st_x4 (variants UDIM)
        Albedo                   UsdUVTexture sRGB → diffuseColor
        Water                    UsdUVTexture raw, r → roughness (scale / bias : 0,9 → 0,05)
        Normal                   UsdUVTexture raw → normal (variant lod, absente au LOD 30)
      Names                      toponymes : référence vers kerguelen_names.usda (names_to_usd.py),
                                 si le fichier existe

Pourquoi un variantSet et des payloads :
    - un variantSet sert à **choisir** une version (les sublayers, eux, s'empilent) ;
    - le payload rend le chargement différé : le LOD 30 (~8 M sommets) n'est lu que s'il
      est sélectionné, ou pas du tout si la scène est ouverte sans charger les payloads.

Chaque terrain_lodN.usdc vient de tif_to_usd.py (/Kerguelen/terrain) : le payload vise
ce prim directement, pour que le maillage arrive en /Kerguelen/Terrain sans Xform
intermédiaire. Les maillages adaptatifs terrain_lodN_rtinS[_cC].usdc (tif_to_usd.py
--rtin S [--rtin-coast C] sur le MNT N m, voir build_lods.sh) donnent les variants
lodN_rtinS[_cC] ; leur normal map (kerguelen_normal_30_<variant>.png) est calculée par
dem_to_normalmap.py --mesh sur leurs propres triangles.

Le matériau est commun ; chaque variant n'ajoute que ce qui dépend de lui :
    - lod : la normal map, propre au maillage (elle encode l'écart entre le relief 30 m
      et la normale du maillage) ; au LOD 30, pas de nœud Normal ;
    - textures : les fichiers albedo / eau et, en UDIM, le jeu d'UV. st va de 0 à 1 ;
      tif_to_usd.py écrit aussi st_x3 et st_x4 (st × f), où chaque carré unité tombe sur
      sa tuile (<UDIM> dans le chemin, voir hires_textures.py). UdimSt les lit.
      Pas de UsdTransform2d (st × f dans le shader) : Storm 24.11 (usdview) ne compile
      pas UsdTransform2d combiné à une texture UDIM.
UsdPreviewSurface n'a pas de nœud « Map Range » : le remappage eau → rugosité et la
normal map [0, 1] → [-1, 1] passent par les entrées scale / bias de UsdUVTexture
(sortie = texture × scale + bias).

Chemins d'assets relatifs à la racine (./terrain_lod120.usdc) : output/ se déplace
d'un bloc.

Usage : python scripts/assemble_usd.py [--lod lod120] [--textures tex30m]
(après build_lods.sh, splat.py / splat_to_albedo.py, éventuellement hires_textures.py
et names_to_usd.py)
"""

import argparse
import re
from pathlib import Path

from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
OUT = OUTPUT / "kerguelen.usda"
NAMES = OUTPUT / "kerguelen_names.usda"
MESH_PATH = "/Kerguelen/terrain"     # prim du maillage dans terrain_lodN.usdc
MAT = "/Kerguelen/Looks/Terrain"

ROUGHNESS_GROUND = 0.9               # comme build_scene.py
ROUGHNESS_WATER = 0.05

# Variants de textures : nom → (facteur UDIM, albedo, eau). Facteur 1 = texture unique.
TEXTURES = {
    "tex30m": (1, "kerguelen_albedo_30.png", "kerguelen_water_30.png"),
    "tex10m": (3, "udim/kerguelen_albedo_x3.<UDIM>.png", "udim/kerguelen_water_x3.<UDIM>.png"),
    "tex7m5": (4, "udim/kerguelen_albedo_x4.<UDIM>.png", "udim/kerguelen_water_x4.<UDIM>.png"),
}


def find_lods():
    """{nom du variant: (résolution en m, seuil RTIN ou None, pas de côte ou None,
    fichier)} : les grilles du plus fin au plus grossier, puis les RTIN
    (terrain_lodN_rtinS[_cC].usdc)."""
    found = []
    for p in OUTPUT.glob("terrain_lod*.usdc"):
        m = re.fullmatch(r"terrain_lod(\d+)(?:_rtin(\d+(?:\.\d+)?)(?:_c(\d+))?)?\.usdc", p.name)
        if m:
            res, rtin, coast = int(m.group(1)), m.group(2), m.group(3)
            found.append((rtin is not None, res, float(rtin) if rtin else 0.0,
                          float(coast) if coast else 0.0, p.stem.removeprefix("terrain_"), p))
    return {name: (res, thr if is_rtin else None, coast or None, p)
            for is_rtin, res, thr, coast, name, p in sorted(found)}


def available(rel, factor):
    """La texture existe-t-elle (toutes ses tuiles, en UDIM) ?"""
    if factor == 1:
        return (OUTPUT / rel).exists()
    tiles = list(OUTPUT.glob(rel.replace("<UDIM>", "1[0-9][0-9][0-9]")))
    return len(tiles) == factor * factor


def uv_texture(stage, name, color_space, output, output_type):
    """Nœud UsdUVTexture (fichier et UV branchés plus tard), bords en clamp."""
    tex = UsdShade.Shader.Define(stage, f"{MAT}/{name}")
    tex.CreateIdAttr("UsdUVTexture")
    tex.CreateInput("sourceColorSpace", Sdf.ValueTypeNames.Token).Set(color_space)
    # clamp : pas de mélange avec le bord opposé de la texture (EXTEND dans Blender).
    tex.CreateInput("wrapS", Sdf.ValueTypeNames.Token).Set("clamp")
    tex.CreateInput("wrapT", Sdf.ValueTypeNames.Token).Set("clamp")
    tex.CreateOutput(output, output_type)
    return tex


def build_material(stage):
    """Partie commune du matériau ; renvoie (shader de surface, lecteur de st)."""
    UsdGeom.Scope.Define(stage, "/Kerguelen/Looks")
    mat = UsdShade.Material.Define(stage, MAT)

    surface = UsdShade.Shader.Define(stage, f"{MAT}/Surface")
    surface.CreateIdAttr("UsdPreviewSurface")
    surface.CreateInput("metallic", Sdf.ValueTypeNames.Float).Set(0.0)
    mat.CreateSurfaceOutput().ConnectToSource(surface.ConnectableAPI(), "surface")

    reader = UsdShade.Shader.Define(stage, f"{MAT}/StReader")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", Sdf.ValueTypeNames.String).Set("st")
    reader.CreateOutput("result", Sdf.ValueTypeNames.Float2)

    albedo = uv_texture(stage, "Albedo", "sRGB", "rgb", Sdf.ValueTypeNames.Float3)
    surface.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(
        albedo.ConnectableAPI(), "rgb")

    # Rugosité = terrain + eau × (lac - terrain) : 0,9 sur la terre, 0,05 sur les lacs.
    water = uv_texture(stage, "Water", "raw", "r", Sdf.ValueTypeNames.Float)
    k = ROUGHNESS_WATER - ROUGHNESS_GROUND
    water.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(k, k, k, 1))
    water.CreateInput("bias", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(ROUGHNESS_GROUND, ROUGHNESS_GROUND, ROUGHNESS_GROUND, 0))
    surface.CreateInput("roughness", Sdf.ValueTypeNames.Float).ConnectToSource(
        water.ConnectableAPI(), "r")
    return surface, reader


def add_normal_map(stage, surface, reader, rel):
    """Normal map tangente (OpenGL, vert = nord) : [0, 1] → [-1, 1] par scale / bias.
    Elle reste sur la grille 30 m : UV st directes, jamais en UDIM."""
    normal = uv_texture(stage, "Normal", "raw", "rgb", Sdf.ValueTypeNames.Float3)
    normal.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(f"./{rel}"))
    normal.CreateInput("scale", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(2, 2, 2, 1))
    normal.CreateInput("bias", Sdf.ValueTypeNames.Float4).Set(Gf.Vec4f(-1, -1, -1, 0))
    normal.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(
        reader.ConnectableAPI(), "result")
    surface.CreateInput("normal", Sdf.ValueTypeNames.Normal3f).ConnectToSource(
        normal.ConnectableAPI(), "rgb")


def set_textures(stage, reader, factor, albedo_rel, water_rel):
    """Fichiers albedo / eau et UV (st, ou st_xF en UDIM)."""
    st_source, st_output = reader, "result"
    if factor > 1:
        udim = UsdShade.Shader.Define(stage, f"{MAT}/UdimSt")
        udim.CreateIdAttr("UsdPrimvarReader_float2")
        udim.CreateInput("varname", Sdf.ValueTypeNames.String).Set(f"st_x{factor}")
        udim.CreateOutput("result", Sdf.ValueTypeNames.Float2)
        st_source = udim
    for name, rel in (("Albedo", albedo_rel), ("Water", water_rel)):
        tex = UsdShade.Shader(stage.GetPrimAtPath(f"{MAT}/{name}"))
        tex.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath(f"./{rel}"))
        tex.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(
            st_source.ConnectableAPI(), st_output)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lod", default="lod120", help="variant lod sélectionné (défaut lod120)")
    ap.add_argument("--textures", default="tex30m", help="variant textures sélectionné (défaut tex30m)")
    args = ap.parse_args()

    lods = find_lods()
    if not lods:
        raise SystemExit("aucun output/terrain_lod*.usdc : lancer scripts/build_lods.sh")
    textures = {k: v for k, v in TEXTURES.items() if available(v[1], v[0]) and available(v[2], v[0])}
    if not textures:
        print("attention : aucune texture albedo / eau (splat.py, splat_to_albedo.py) ; "
              "matériau sans fichiers, relancer assemble_usd.py après les textures")

    stage = Usd.Stage.CreateNew(str(OUT))
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.LinearUnits.meters)
    root = UsdGeom.Xform.Define(stage, "/Kerguelen").GetPrim()
    stage.SetDefaultPrim(root)
    root.SetDocumentation(
        "Archipel des Kerguelen, Copernicus DEM GLO-30. Transverse Mercator locale "
        "(+proj=tmerc +lat_0=-49.35 +lon_0=69.5), X est, -Z nord, Y haut, mètres.")

    # Hors variants : le prim Terrain (sans type : il vient du payload), son matériau
    # et la liaison. Les variants n'y ajoutent que leurs opinions.
    terrain = stage.DefinePrim("/Kerguelen/Terrain")
    surface, reader = build_material(stage)
    UsdShade.MaterialBindingAPI.Apply(terrain).Bind(UsdShade.Material.Get(stage, MAT))

    vset = root.GetVariantSets().AddVariantSet("lod")
    for name, (res, rtin, coast, path) in lods.items():
        vset.AddVariant(name)
        vset.SetVariantSelection(name)
        with vset.GetVariantEditContext():
            terrain.GetPayloads().AddPayload(f"./{path.name}", Sdf.Path(MESH_PATH))
            terrain.CreateAttribute("kerguelen:resolution", Sdf.ValueTypeNames.Float,
                                    custom=True).Set(float(res))
            if rtin is not None:
                terrain.CreateAttribute("kerguelen:rtinMaxError", Sdf.ValueTypeNames.Float,
                                        custom=True).Set(rtin)
            if coast is not None:
                terrain.CreateAttribute("kerguelen:rtinCoast", Sdf.ValueTypeNames.Float,
                                        custom=True).Set(coast)
            normal = f"kerguelen_normal_30_{name}.png"
            if (OUTPUT / normal).exists():
                add_normal_map(stage, surface, reader, normal)

    tset = root.GetVariantSets().AddVariantSet("textures") if textures else None
    for name, (factor, albedo_rel, water_rel) in textures.items():
        tset.AddVariant(name)
        tset.SetVariantSelection(name)
        with tset.GetVariantEditContext():
            set_textures(stage, reader, factor, albedo_rel, water_rel)

    # Toponymes : une référence (pas un sublayer) pour qu'ils arrivent sous /Kerguelen.
    if NAMES.exists():
        names = UsdGeom.Scope.Define(stage, "/Kerguelen/Names").GetPrim()
        names.GetReferences().AddReference(f"./{NAMES.name}")
    else:
        print("  (pas de toponymes : lancer names_to_usd.py puis relancer assemble_usd.py)")

    grids = [name for name, (_, rtin, _, _) in lods.items() if rtin is None] or list(lods)
    lod = args.lod if args.lod in lods else grids[len(grids) // 2]
    tex = args.textures if args.textures in textures else next(iter(textures), None)
    vset.SetVariantSelection(lod)
    if tset:
        tset.SetVariantSelection(tex)

    stage.GetRootLayer().Save()
    print(f"Écrit : {OUT.relative_to(ROOT)}")
    print(f"  lod      : {', '.join(lods)} (défaut {lod})")
    print(f"  textures : {', '.join(textures) or 'aucune'} (défaut {tex})")
    print(f"  noms     : {'oui' if NAMES.exists() else 'non'}")


if __name__ == "__main__":
    main()
