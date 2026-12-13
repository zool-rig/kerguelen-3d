"""Reconstruit la scène Blender de visualisation à partir des sorties du pipeline.

C'est l'équivalent « texte » de scenes/kerguelen.blend : le .blend n'est pas versionné,
ce script l'est. Il part d'une scène vide et importe output/kerguelen.usda, qui porte
le maillage (variant lod) et son matériau UsdPreviewSurface (albedo, rugosité pilotée
par le masque d'eau, normal map du LOD ; variant textures). Le script n'ajoute que ce
que l'USD ne décrit pas : soleil, World, réglages de rendu et de viewport.

Toponymes (/Kerguelen/Names, names_to_usd.py) : un Empty par lieu, renommé avec son vrai
nom (kerguelen:name) précédé d'une icône par famille (FAMILY_ICONS : ⛰ Mont Ross), affiché dans le viewport (Object › Viewport Display › Name). Ils
sont rangés dans une collection par famille, sous la collection Names : l'œil de chaque
collection dans l'Outliner montre ou cache une famille d'un clic (Ctrl + clic sur l'œil :
elle seule), celui de Names toutes les étiquettes. Visibles au départ : --names.

Usage (depuis la racine du dépôt) :
    blender -b --python scripts/build_scene.py                    # écrit scenes/kerguelen.blend
    blender -b --python scripts/build_scene.py -- autre.blend     # ou un autre fichier
    blender -b --python scripts/build_scene.py -- --lod 60        # maillage 60 m (défaut 120)
    blender -b --python scripts/build_scene.py -- --textures tex10m   # albedo et eau en UDIM 10 m
    blender -b --python scripts/build_scene.py -- --names Peaks,Lakes  # familles de noms visibles
                                                                  # (défaut Peaks,Places ; all, none)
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

NAMES_DEFAULT = "Peaks,Places"   # familles de toponymes visibles à l'ouverture
# Icône en tête du nom affiché, une par famille. Blender 5.3 embarque Noto Emoji : les
# emojis s'affichent, en monochrome (couleur du texte, fixée par le thème).
FAMILY_ICONS = {
    "Peaks": "⛰", "Glaciers": "❄", "Relief": "🏞", "Islands": "🏝", "Coast": "🏖",
    "Sea": "⚓", "Lakes": "💧", "Rivers": "〰", "Places": "🏠", "Land": "🌿",
}

SUN = dict(energy=5.55, rotation_deg=(65, 0, 225))   # soleil rasant (~25°) venant du nord-ouest
WORLD = dict(color=(0.128, 0.165, 0.238), strength=0.2)  # appoint bleu-gris dans les ombres
CLIP = (1.0, 500_000.0)   # m : toute l'île (~155 km) visible dans le viewport


def parse_args():
    """Arguments après « -- » : fichier .blend à écrire (défaut scenes/kerguelen.blend en
    mode -b, rien en mode interactif), variants lod et textures."""
    ap = argparse.ArgumentParser(prog="build_scene.py")
    ap.add_argument("blend", nargs="?", help="fichier .blend à écrire")
    ap.add_argument("--lod", default="120", metavar="N",
                    help="maillage : variant lodN (défaut 120), ou N_rtinS pour un RTIN "
                         "(ex. 30_rtin20_c60)")
    ap.add_argument("--textures", default="tex30m",
                    help="variant textures : tex30m (défaut), tex10m, tex7m5")
    ap.add_argument("--udim", type=int, choices=sorted(UDIM_ALIASES),
                    help="raccourci : 3 = tex10m, 4 = tex7m5")
    ap.add_argument("--names", default=NAMES_DEFAULT,
                    help=f"familles de toponymes visibles, séparées par des virgules "
                         f"(défaut {NAMES_DEFAULT} ; all, none)")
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


def setup_names(scene, visible):
    """Toponymes : un Empty par lieu (propriété kerguelen:name), sous un Empty de famille
    (Peaks, Lakes…) lui-même sous Names. Les Empties de famille, tous à l'origine, ne
    servent qu'à ranger : on les remplace par des collections, qu'on peut cacher en bloc."""
    places = [o for o in scene.objects if "kerguelen:name" in o]
    if not places:
        print("pas de toponymes dans l'USD (names_to_usd.py, puis assemble_usd.py)")
        return
    root = bpy.data.collections.new("Names")
    scene.collection.children.link(root)
    family_of = {o: o.parent.name.split(".")[0] if o.parent else "Other" for o in places}
    families = {}
    for family in sorted(set(family_of.values())):   # ordre alphabétique dans l'Outliner
        families[family] = bpy.data.collections.new(family)
        root.children.link(families[family])
    groups = {o.parent for o in places} | {o.parent.parent for o in places if o.parent}
    for obj in places:
        family = family_of[obj]
        world = obj.matrix_world.copy()   # garder la position en quittant le parent
        obj.parent = None
        obj.matrix_world = world
        for coll in list(obj.users_collection):
            coll.objects.unlink(obj)
        families[family].objects.link(obj)
        # Vrai nom (accents, espaces) précédé de l'icône de la famille ; doublon → .001.
        # Le nom seul reste dans la propriété kerguelen:name.
        obj.name = f"{FAMILY_ICONS.get(family, '●')} {obj['kerguelen:name']}"
        obj.show_name = True
    for obj in groups - {None}:
        if obj.type == "EMPTY" and not obj.children:
            bpy.data.objects.remove(obj)

    wanted = set(families) if visible == "all" else set() if visible == "none" else \
        {f.strip() for f in visible.split(",") if f.strip()}
    unknown = wanted - set(families)
    if unknown:
        print(f"familles inconnues ignorées : {', '.join(sorted(unknown))} "
              f"(disponibles : {', '.join(sorted(families))})")
    layer = bpy.context.view_layer.layer_collection.children[root.name]
    for name, coll in families.items():
        layer.children[coll.name].hide_viewport = name not in wanted
    print(f"toponymes : {len(places)}, visibles : {', '.join(sorted(wanted & set(families))) or 'aucun'}")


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
                    # Lignes pointillées enfant → parent : les toponymes (Empties) pointent
                    # tous vers leur famille, à l'origine, d'où un soleil de traits.
                    space.overlay.show_relationship_lines = False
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
    setup_names(scene, args.names)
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


# Garde : export_gltf.py importe ce module pour réutiliser import_terrain.
if __name__ == "__main__":
    main()
