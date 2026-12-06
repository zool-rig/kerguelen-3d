"""Reconstruit la scène Blender de visualisation à partir des sorties du pipeline.

C'est l'équivalent « texte » de scenes/kerguelen.blend : le .blend n'est pas versionné,
ce script l'est. Il part d'une scène vide, importe le maillage USD, crée le matériau
(albedo, normal map, rugosité pilotée par le masque d'eau), le soleil et le World.

Usage (depuis la racine du dépôt) :
    blender -b --python scripts/build_scene.py                 # écrit scenes/kerguelen.blend
    blender -b --python scripts/build_scene.py -- autre.blend  # ou un autre fichier
    blender -b --python scripts/build_scene.py -- --udim 4     # albedo et eau en UDIM 7,5 m
    blender --python scripts/build_scene.py                    # ouvre la scène sans l'écrire

Prérequis : output/kerguelen.usdc, output/kerguelen_{albedo,normal,water}_30.png ;
avec --udim f, output/udim/kerguelen_{albedo,water}_x{f}.<UDIM>.png (hires_textures.py).

Les textures sont filtrées en bicubique (Cubic) : vues de près, les texels de 30 m
s'arrondissent au lieu de former des marches.
Testé avec Blender 5.3 (à partir de Blender 5, matériaux et World utilisent toujours
des nœuds : plus besoin de use_nodes).

Attention : en mode -b sans argument, le script réécrit scenes/kerguelen.blend (Blender
garde l'ancienne version en kerguelen.blend1).
"""

import argparse
import math
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "output"
USD = OUTPUT / "kerguelen.usdc"
TEXTURES = {
    "albedo": OUTPUT / "kerguelen_albedo_30.png",
    "normal": OUTPUT / "kerguelen_normal_30.png",
    "water": OUTPUT / "kerguelen_water_30.png",
}
UDIM_DIR = OUTPUT / "udim"
DEFAULT_BLEND = ROOT / "scenes" / "kerguelen.blend"

ROUGHNESS_GROUND = 0.9    # terrain mat
ROUGHNESS_WATER = 0.05    # lacs presque lisses : reflets
SUN = dict(energy=5.55, rotation_deg=(65, 0, 225))   # soleil rasant (~25°) venant du nord-ouest
WORLD = dict(color=(0.128, 0.165, 0.238), strength=0.2)  # appoint bleu-gris dans les ombres
CLIP = (1.0, 500_000.0)   # m : toute l'île (~155 km) visible dans le viewport


def parse_args():
    """Arguments après « -- » : fichier .blend à écrire (défaut scenes/kerguelen.blend en
    mode -b, rien en mode interactif) et facteur UDIM."""
    ap = argparse.ArgumentParser(prog="build_scene.py")
    ap.add_argument("blend", nargs="?", help="fichier .blend à écrire")
    ap.add_argument("--udim", type=int, metavar="F",
                    help="albedo et eau en tuiles UDIM au facteur F (hires_textures.py)")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.blend:
        args.blend = Path(args.blend).resolve()
    elif bpy.app.background:
        args.blend = DEFAULT_BLEND
    return args


def udim_tiles(key, factor):
    """Tuiles UDIM existantes pour une texture : {numéro: chemin}."""
    return {int(p.suffixes[-2][1:]): p
            for p in sorted(UDIM_DIR.glob(f"kerguelen_{key}_x{factor}.1*.png"))}


def check_inputs(udim):
    missing = [p for p in [USD, *TEXTURES.values()] if not p.exists()]
    if udim:
        for key in ("albedo", "water"):
            if len(udim_tiles(key, udim)) != udim * udim:
                missing.append(UDIM_DIR / f"kerguelen_{key}_x{udim}.<UDIM>.png ({udim * udim} tuiles)")
    if missing:
        sys.exit("Fichiers manquants (lancer le pipeline, voir README) :\n  "
                 + "\n  ".join(str(p.relative_to(ROOT)) for p in missing))


def import_terrain():
    # L'import USD convertit le repère Y-up de l'USD en Z-up Blender (rotation de 90°
    # autour de X sur l'objet) et reprend les normales du fichier comme normales
    # personnalisées : pas besoin de « Shade Smooth ».
    bpy.ops.wm.usd_import(filepath=str(USD))
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if len(meshes) != 1:
        sys.exit(f"Un seul maillage attendu dans {USD.name}, trouvé : {[o.name for o in meshes]}")
    return meshes[0]


def load_udim(key, factor):
    """Image UDIM : chemin avec le jeton <UDIM>, une tuile Blender par fichier."""
    tiles = udim_tiles(key, factor)
    img = bpy.data.images.load(str(tiles[1001]), check_existing=True)
    img.source = "TILED"
    img.filepath = str(UDIM_DIR / f"kerguelen_{key}_x{factor}.<UDIM>.png")
    for number in tiles:
        if not img.tiles.get(number):
            img.tiles.new(tile_number=number)
    img.reload()
    return img


def image_node(nodes, key, colorspace, location, udim=None):
    node = nodes.new("ShaderNodeTexImage")
    node.name = node.label = key
    if udim:
        node.image = load_udim(key, udim)
    else:
        node.image = bpy.data.images.load(str(TEXTURES[key]), check_existing=True)
    node.image.colorspace_settings.name = colorspace
    node.interpolation = "Cubic"   # texels arrondis vus de près (Linear : marches)
    node.extension = "EXTEND"      # pas de mélange avec le bord opposé de la texture
    node.location = location
    return node


def udim_uv(nodes, links, factor, location):
    """UV st multipliées par le facteur : l'île passe de [0, 1] à [0, f] et chaque
    carré unité tombe sur sa tuile UDIM. Les UV du maillage restent inchangées."""
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "st"
    uv.location = (location[0] - 200, location[1])
    scale = nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    scale.inputs["Scale"].default_value = factor
    scale.location = location
    links.new(uv.outputs["UV"], scale.inputs[0])
    return scale.outputs["Vector"]


def build_material(obj, udim=None):
    mat = bpy.data.materials.new("Terrain")
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (300, 100)
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (0, 100)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Couleur de base : albedo en sRGB.
    albedo = image_node(nodes, "albedo", "sRGB", (-700, 500), udim)
    links.new(albedo.outputs["Color"], bsdf.inputs["Base Color"])

    # Rugosité : masque d'eau (1 = lac) remappé de 0..1 vers terrain..eau.
    water = image_node(nodes, "water", "Non-Color", (-700, 200), udim)
    if udim:
        uv = udim_uv(nodes, links, udim, (-950, 350))
        links.new(uv, albedo.inputs["Vector"])
        links.new(uv, water.inputs["Vector"])
    remap = nodes.new("ShaderNodeMapRange")
    remap.location = (-350, 200)
    remap.inputs["From Min"].default_value = 0.0
    remap.inputs["From Max"].default_value = 1.0
    remap.inputs["To Min"].default_value = ROUGHNESS_GROUND
    remap.inputs["To Max"].default_value = ROUGHNESS_WATER
    links.new(water.outputs["Color"], remap.inputs["Value"])
    links.new(remap.outputs["Result"], bsdf.inputs["Roughness"])

    # Normal map tangente (convention OpenGL), en Non-Color, sur la UV map « st ».
    normal = image_node(nodes, "normal", "Non-Color", (-700, -150))
    nmap = nodes.new("ShaderNodeNormalMap")
    nmap.location = (-350, -150)
    nmap.space = "TANGENT"
    nmap.uv_map = "st"
    links.new(normal.outputs["Color"], nmap.inputs["Color"])
    links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    obj.data.materials.clear()
    obj.data.materials.append(mat)
    return mat


def build_lighting(scene):
    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = SUN["energy"]
    sun_data.angle = math.radians(0.526)   # diamètre apparent du vrai soleil
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = [math.radians(a) for a in SUN["rotation_deg"]]
    sun.location = (0, 0, 20_000)            # sans effet sur un soleil, juste visible
    scene.collection.objects.link(sun)

    world = bpy.data.worlds.new("World")
    bg = world.node_tree.nodes.get("Background") or world.node_tree.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (*WORLD["color"], 1.0)
    bg.inputs["Strength"].default_value = WORLD["strength"]
    scene.world = world


def set_viewports():
    """Clipping adapté à l'échelle (1 unité = 1 m) dans tous les viewports 3D."""
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.clip_start, space.clip_end = CLIP


def main():
    args = parse_args()
    check_inputs(args.udim)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"

    terrain = import_terrain()
    build_material(terrain, args.udim)
    build_lighting(scene)
    set_viewports()

    path = args.blend
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        # relative_remap : les chemins des textures sont enregistrés relatifs au .blend.
        bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=True)
        print(f"Écrit : {path}")


main()
