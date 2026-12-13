"""Captures de l'interface Blender pour la documentation → output/doc_renders/screen_*.png.

Usage (depuis la racine du dépôt, avec un écran : la fenêtre s'ouvre puis se ferme seule) :
    blender --factory-startup --python scripts/doc_screens.py

--factory-startup : préférences d'usine, jamais enregistrées ; le script y coupe l'écran
d'accueil (show_splash), qui sinon masque le centre des captures.

Reconstruit la scène comme build_scene.py (sans l'écrire), passe le viewport en
Material Preview, puis prend trois captures avec bpy.ops.screen.screenshot* :
    screen_interface   toute la fenêtre : île entière, Outliner déplié sur Names
    screen_noms        le viewport, autour du mont Ross, trois familles de noms
    screen_materiau    l'éditeur de shaders sur le matériau importé de l'USD
Les étapes s'enchaînent par bpy.app.timers, avec des pauses pour laisser EEVEE
compiler les shaders et charger les textures. doc_figures.py recadre et compresse.
"""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_scene  # noqa: E402

RAW = ROOT / "output" / "doc_renders"
ROSS = Vector((-2000.0, -24000.0, 600.0))      # (est, nord, haut) en m
NAMES_ROSS = {"Peaks", "Glaciers", "Lakes"}
COMPILE_WAIT = 25.0                              # s : shaders EEVEE et textures


def ctx(kind):
    """Fenêtre, zone et région principale du premier éditeur de ce type."""
    win = bpy.context.window_manager.windows[0]
    for area in win.screen.areas:
        if area.type == kind:
            region = next(r for r in area.regions if r.type == "WINDOW")
            return dict(window=win, area=area, region=region)
    raise RuntimeError(f"pas d'éditeur {kind}")


def view3d():
    c = ctx("VIEW_3D")
    return c, c["area"].spaces.active


def look(space, target, rot_x, rot_z, distance):
    r3d = space.region_3d
    r3d.view_perspective = "PERSP"
    r3d.view_location = target
    r3d.view_rotation = Euler((math.radians(rot_x), 0, math.radians(rot_z))).to_quaternion()
    r3d.view_distance = distance


def show_families(wanted):
    layer = bpy.context.view_layer.layer_collection.children["Names"]
    for child in layer.children:
        child.hide_viewport = child.name not in wanted


def step_setup():
    win = bpy.context.window_manager.windows[0]
    # Outliner agrandi vers le bas (bord avec Properties), avant le plein écran
    area = ctx("OUTLINER")["area"]
    # (poll() refuse parfois, apparemment quand la fenêtre n'a pas le focus : on s'en passe)
    try:
        with bpy.context.temp_override(window=win, screen=win.screen):
            bpy.ops.screen.area_move(x=area.x + area.width // 2, y=area.y, delta=-area.height)
    except RuntimeError as err:
        print("Outliner non agrandi :", err)
    with bpy.context.temp_override(window=win):
        bpy.ops.wm.window_fullscreen_toggle()
    return 2.0


def step_layout():
    c, space = view3d()
    space.shading.type = "MATERIAL"
    terrain = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    bpy.context.view_layer.objects.active = terrain   # Properties : le terrain
    look(space, Vector((0, 8000, 0)), 42, 0, 125000)
    with bpy.context.temp_override(**ctx("OUTLINER")):
        bpy.ops.outliner.show_one_level(open=False)   # replie les lieux, garde les familles
    return COMPILE_WAIT


def step_interface():
    with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]):
        bpy.ops.screen.screenshot(filepath=str(RAW / "screen_interface.png"))
    c, space = view3d()
    show_families(NAMES_ROSS)
    space.show_region_toolbar = False
    space.show_region_header = False
    space.show_gizmo = False
    space.overlay.show_cursor = False
    look(space, ROSS, 38, 0, 30000)
    return COMPILE_WAIT


def step_noms():
    c = ctx("VIEW_3D")
    with bpy.context.temp_override(**c):
        bpy.ops.screen.screenshot_area(filepath=str(RAW / "screen_noms.png"))
    # l'éditeur 3D devient éditeur de shaders, sur le terrain
    terrain = next(o for o in bpy.context.scene.objects if o.type == "MESH")
    bpy.context.view_layer.objects.active = terrain
    area = c["area"]
    area.type = "NODE_EDITOR"
    area.ui_type = "ShaderNodeTree"
    return 2.0


def step_frame_nodes():
    c = ctx("NODE_EDITOR")
    space = c["area"].spaces.active
    space.show_region_toolbar = False
    space.show_region_ui = False
    with bpy.context.temp_override(**c):
        bpy.ops.node.select_all(action="DESELECT")
        bpy.ops.node.view_all()
    return 2.0


def step_materiau():
    c = ctx("NODE_EDITOR")
    with bpy.context.temp_override(**c):
        bpy.ops.screen.screenshot_area(filepath=str(RAW / "screen_materiau.png"))
    print("captures écrites dans", RAW)
    bpy.context.preferences.view.show_splash = True
    bpy.ops.wm.quit_blender()
    return None


STEPS = [step_setup, step_layout, step_interface, step_noms, step_frame_nodes, step_materiau]


def run(i=0):
    def tick():
        delay = STEPS[i]()
        if i + 1 < len(STEPS):
            bpy.app.timers.register(run(i + 1), first_interval=delay)
        return None
    return tick


def main():
    if bpy.app.background:
        sys.exit("doc_screens.py a besoin d'une fenêtre : lancer sans -b")
    RAW.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.view.show_splash = False
    sys.argv = [a for a in sys.argv if a != "--"]   # build_scene : arguments par défaut
    build_scene.main()
    bpy.app.timers.register(run(0), first_interval=2.0)


main()
