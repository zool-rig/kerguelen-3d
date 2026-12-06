"""Reconstruit la scène Blender de visualisation à partir des sorties du pipeline.

C'est l'équivalent « texte » de scenes/kerguelen.blend : le .blend n'est pas versionné,
ce script l'est. Il part d'une scène vide et importe output/kerguelen.usda, qui porte
le maillage (variant lod) et son matériau UsdPreviewSurface (albedo, rugosité pilotée
par le masque d'eau, normal map du LOD ; variant textures). Le script n'ajoute que ce
que l'USD ne décrit pas : soleil, World, réglages de rendu et de viewport.

Usage (depuis la racine du dépôt) :
    blender -b --python scripts/build_scene.py                    # écrit scenes/kerguelen.blend
    blender -b --python scripts/build_scene.py -- autre.blend     # ou un autre fichier
    blender -b --python scripts/build_scene.py -- --lod 60        # maillage 60 m (défaut 120)
    blender -b --python scripts/build_scene.py -- --textures tex10m   # albedo et eau en UDIM 10 m
    blender --python scripts/build_scene.py                       # ouvre la scène sans l'écrire
                                                                  # (fermer le splash : Échap)
--udim 3 et --udim 4 restent acceptés (= --textures tex10m / tex7m5).

Prérequis : output/kerguelen.usda (assemble_usd.py, appelé par build_lods.sh) et les
fichiers qu'il référence.

Ce que fait l'import USD de Blender (5.3) du matériau : UsdUVTexture → Image Texture
(UDIM compris), jeux d'UV st_xF → UV Map, scale / bias → Multiply Add, normal map →
nœud Normal Map. Il laisse le filtrage en Linear : le script passe les images en
bicubique (Cubic), pour que les texels s'arrondissent vus de près.

Attention : en mode -b sans argument, le script réécrit scenes/kerguelen.blend (Blender
garde l'ancienne version en kerguelen.blend1).
"""

import argparse
import math
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Euler, Vector
from pxr import Usd   # fourni avec Blender

ROOT = Path(__file__).resolve().parent.parent
USD = ROOT / "output" / "kerguelen.usda"    # racine : variantSets lod et textures
DEFAULT_BLEND = ROOT / "scenes" / "kerguelen.blend"
UDIM_ALIASES = {3: "tex10m", 4: "tex7m5"}

SUN = dict(energy=5.55, rotation_deg=(65, 0, 225))   # soleil rasant (~25°) venant du nord-ouest
WORLD = dict(color=(0.128, 0.165, 0.238), strength=0.2)  # appoint bleu-gris dans les ombres
CLIP = (1.0, 500_000.0)   # m : toute l'île (~155 km) visible dans le viewport


def parse_args():
    """Arguments après « -- » : fichier .blend à écrire (défaut scenes/kerguelen.blend en
    mode -b, rien en mode interactif), variants lod et textures."""
    ap = argparse.ArgumentParser(prog="build_scene.py")
    ap.add_argument("blend", nargs="?", help="fichier .blend à écrire")
    ap.add_argument("--lod", type=int, default=120, metavar="N",
                    help="résolution du maillage : variant lodN (défaut 120)")
    ap.add_argument("--textures", default="tex30m",
                    help="variant textures : tex30m (défaut), tex10m, tex7m5")
    ap.add_argument("--udim", type=int, choices=sorted(UDIM_ALIASES),
                    help="raccourci : 3 = tex10m, 4 = tex7m5")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    if args.udim:
        args.textures = UDIM_ALIASES[args.udim]
    if args.blend:
        args.blend = Path(args.blend).resolve()
    elif bpy.app.background:
        args.blend = DEFAULT_BLEND
    return args


def check_variants(lod, textures):
    """Les variants demandés existent-ils dans kerguelen.usda ? (sans charger les payloads)"""
    if not USD.exists():
        sys.exit(f"{USD.relative_to(ROOT)} manquant : lancer scripts/build_lods.sh (voir README)")
    stage = Usd.Stage.Open(str(USD), Usd.Stage.LoadNone)   # garder la scène : le prim
    root = stage.GetDefaultPrim()                           # meurt avec elle
    for vset, name in (("lod", f"lod{lod}"), ("textures", textures)):
        names = root.GetVariantSet(vset).GetVariantNames()
        if name not in names:
            sys.exit(f"variant {vset}={name} absent de kerguelen.usda (disponibles : {', '.join(names)})")


def import_terrain(lod, textures):
    # L'import USD de Blender ne propose pas de choisir un variant : il suit la sélection
    # enregistrée dans le fichier. On importe donc un petit calque temporaire qui
    # sous-calque la racine et change seulement les sélections (une opinion plus forte).
    # Les métadonnées de scène (upAxis, metersPerUnit) sont lues sur le calque racine
    # ouvert : il faut les répéter ici.
    # L'import convertit le repère Y-up en Z-up Blender (rotation de 90° autour de X sur
    # l'objet) et reprend les normales du fichier comme normales personnalisées : pas
    # besoin de « Shade Smooth ».
    with tempfile.NamedTemporaryFile("w", suffix=".usda", delete=False) as f:
        f.write(f"""#usda 1.0
(
    defaultPrim = "Kerguelen"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@{USD.as_posix()}@]
)

over "Kerguelen" (
    variants = {{
        string lod = "lod{lod}"
        string textures = "{textures}"
    }}
)
{{
}}
""")
    # En mode interactif, read_homefile() recrée le gestionnaire de fenêtres et le
    # contexte du script perd sa fenêtre : l'opérateur d'import, qui en exige une,
    # refuse de tourner (poll() failed). On lui redonne la première fenêtre. En mode -b,
    # il n'y a pas de fenêtre et l'opérateur n'en a pas besoin.
    windows = bpy.context.window_manager.windows
    if windows and bpy.context.window is None:
        with bpy.context.temp_override(window=windows[0]):
            bpy.ops.wm.usd_import(filepath=f.name)
    else:
        bpy.ops.wm.usd_import(filepath=f.name)
    Path(f.name).unlink()
    # Le Scope Looks (matériaux) devient un Empty sans enfant : inutile dans Blender.
    for obj in list(bpy.data.objects):
        if obj.type == "EMPTY" and obj.name.startswith("Looks") and not obj.children:
            bpy.data.objects.remove(obj)
    meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    if len(meshes) != 1:
        sys.exit(f"Un seul maillage attendu dans {USD.name}, trouvé : {[o.name for o in meshes]}")
    return meshes[0]


def tune_material(obj):
    """Le matériau vient de l'USD ; seul le filtrage des textures est réglé ici."""
    for mat in obj.data.materials:
        for node in mat.node_tree.nodes:
            if node.bl_idname == "ShaderNodeTexImage":
                node.interpolation = "Cubic"   # texels arrondis vus de près (Linear : marches)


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


def set_viewports(terrain):
    """Dans tous les viewports 3D : clipping adapté à l'échelle (1 unité = 1 m) et vue
    cadrée sur l'île, en perspective plongeante depuis le sud (sinon la vue reste à
    quelques mètres de l'origine, au milieu de 150 km de terrain)."""
    corners = [terrain.matrix_world @ Vector(c) for c in terrain.bound_box]
    center = sum(corners, Vector()) / 8
    size = max((max(c[i] for c in corners) - min(c[i] for c in corners)) for i in range(2))
    for screen in bpy.data.screens:
        for area in screen.areas:
            for space in area.spaces:
                if space.type == "VIEW_3D":
                    space.clip_start, space.clip_end = CLIP
                    # Shading laissé en Solid : Material Preview charge et compile toutes
                    # les textures (UDIM, LOD 30) dès l'ouverture, d'où un gros temps de
                    # démarrage. Le passer à la main (Z › Material Preview).
                    # Grille et axes : à l'échelle de l'île (1 unité = 1 m), la grille
                    # n'est qu'un quadrillage parasite sous le terrain.
                    space.overlay.show_floor = False
                    space.overlay.show_axis_x = False
                    space.overlay.show_axis_y = False
                    space.overlay.show_axis_z = False
                    r3d = space.region_3d
                    r3d.view_perspective = "PERSP"
                    r3d.view_location = center
                    r3d.view_distance = 1.2 * size
                    r3d.view_rotation = Euler((math.radians(45), 0, 0)).to_quaternion()


def main():
    args = parse_args()
    check_variants(args.lod, args.textures)
    # Scène vide : fichier de démarrage d'usine, sans toucher aux préférences de
    # l'utilisateur (read_factory_settings les réinitialiserait, splash compris).
    bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True, use_splash=False)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"

    terrain = import_terrain(args.lod, args.textures)
    tune_material(terrain)
    build_lighting(scene)
    set_viewports(terrain)
    for obj in scene.objects:   # rien de sélectionné : pas de liseré orange autour de l'île
        obj.select_set(False)

    path = args.blend
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        # relative_remap : les chemins des textures sont enregistrés relatifs au .blend.
        bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=True)
        print(f"Écrit : {path}")


main()
