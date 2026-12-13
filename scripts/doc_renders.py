"""Rendus Blender de la documentation → docs/img/<page>/<nom>.jpg.

Usage :
    blender -b --python scripts/doc_renders.py                      # tous les rendus
    blender -b --python scripts/doc_renders.py -- maillage_ross_lod120
    blender -b --python scripts/doc_renders.py -- --list

Chaque rendu importe output/kerguelen.usda avec un variant lod (même import que
build_scene.py, matériau compris), découpe un carré autour d'un lieu, ajoute
éventuellement le fil de fer du maillage, et rend une vue oblique en Cycles.
"""

import math
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Vector

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_scene  # noqa: E402

IMG = ROOT / "docs" / "img"

# nom : page, variant lod, centre (x, y) en m, côté du carré découpé (m),
#       caméra (azimut depuis le nord, élévation en degrés, distance en m), fil de fer,
#       normal map (défaut : celle du variant), raw (image brute dans output/doc_renders,
#       assemblée ensuite par doc_figures.py)
NM_VIEW = dict(center=(-1000, -28000), size=9000, camera=(200, 35, 13500), wire=False,
               raw=True, page="normal-map")
RENDERS = {
    "maillage_ross_lod120": dict(
        page="maillage", lod="120", center=(-1000, -29500), size=9000,
        camera=(195, 28, 15000), wire=True),
    "rtin_ross": dict(
        page="rtin", lod="30_rtin20_c60", center=(-1000, -29500), size=9000,
        camera=(195, 28, 15000), wire=True),
    # normal map : même vue, avec ou sans
    "nm_lod600_sans": dict(NM_VIEW, lod="600", normal=False),
    "nm_lod600_avec": dict(NM_VIEW, lod="600"),
    "nm_lod30": dict(NM_VIEW, lod="30"),
    "nm_rtin_sans": dict(NM_VIEW, lod="30_rtin20_c60", normal=False),
    "nm_rtin_avec": dict(NM_VIEW, lod="30_rtin20_c60"),
}
RAW = ROOT / "output" / "doc_renders"
WIDTH, HEIGHT = 1400, 800
SAMPLES = 48


def drop_normal_map(obj):
    """Débranche le nœud Normal Map du matériau importé."""
    for mat in obj.data.materials:
        tree = mat.node_tree
        for link in list(tree.links):
            if link.from_node.bl_idname == "ShaderNodeNormalMap":
                tree.links.remove(link)


def crop(obj, center, size):
    """Garde les sommets du carré (repère monde : est, nord, haut)."""
    cx, cy = center
    half = size / 2
    mw = obj.matrix_world
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    out = []
    for v in bm.verts:
        w = mw @ v.co
        if abs(w.x - cx) > half or abs(w.y - cy) > half:
            out.append(v)
    bmesh.ops.delete(bm, geom=out, context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()


def add_wire(obj, thickness):
    """Copie du maillage avec un modificateur Wireframe, en bleu nuit."""
    wire = obj.copy()
    wire.data = obj.data.copy()
    wire.name = "Wire"
    bpy.context.scene.collection.objects.link(wire)
    mod = wire.modifiers.new("Wireframe", "WIREFRAME")
    mod.thickness = thickness
    mod.use_even_offset = False
    mod.use_relative_offset = False
    mat = bpy.data.materials.new("Wire")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.02, 0.06, 0.15, 1)
    bsdf.inputs["Roughness"].default_value = 0.8
    wire.data.materials.clear()
    wire.data.materials.append(mat)
    return wire


def add_sea(center, size):
    """Plan de mer à 0,5 m (sous le trait de côte à 1 m), comme dans Godot."""
    bpy.ops.mesh.primitive_plane_add(size=size * 30, location=(*center, 0.5))
    sea = bpy.context.active_object
    mat = bpy.data.materials.new("Sea")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.05, 0.12, 0.18, 1)
    bsdf.inputs["Roughness"].default_value = 0.25
    sea.data.materials.append(mat)


def add_camera(scene, target, az, el, dist):
    a, e = math.radians(az), math.radians(el)
    offset = Vector((math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), math.sin(e)))
    cam_data = bpy.data.cameras.new("Cam")
    cam_data.lens = 50
    cam_data.clip_start = 1
    cam_data.clip_end = 500_000
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = target + offset * dist
    direction = target - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(cam)
    scene.camera = cam


def render(name, spec):
    bpy.ops.wm.read_homefile(use_empty=True)
    scene = bpy.context.scene
    terrain = build_scene.import_terrain(spec["lod"], "tex30m")
    build_scene.tune_material(terrain)
    build_scene.build_lighting(scene)
    crop(terrain, spec["center"], spec["size"])
    if not spec.get("normal", True):
        drop_normal_map(terrain)

    # altitude moyenne de la zone : visée de la caméra
    mw = terrain.matrix_world
    co = np.empty(len(terrain.data.vertices) * 3)
    terrain.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    up = np.asarray([(mw @ Vector(c)).z for c in co[:: max(1, len(co) // 5000)]])
    target = Vector((*spec["center"], float(np.median(up))))

    if spec["wire"]:
        add_wire(terrain, thickness=6.0)
    add_sea(spec["center"], spec["size"])
    az, el, dist = spec["camera"]
    add_camera(scene, target, az, el, dist)

    scene.render.engine = "CYCLES"
    scene.cycles.samples = SAMPLES
    scene.cycles.use_denoising = True
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    if spec.get("raw"):
        scene.render.image_settings.file_format = "PNG"
        out = RAW / f"{name}.png"
    else:
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.quality = 85
        out = IMG / spec["page"] / f"{name}.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print(f"→ {out.relative_to(ROOT)}  {out.stat().st_size / 1024:.0f} Ko")


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if "--list" in argv:
        for name, spec in RENDERS.items():
            dest = f"output/doc_renders/{name}.png" if spec.get("raw") else \
                f"docs/img/{spec['page']}/{name}.jpg"
            print(f"{name:28} {dest}  lod{spec['lod']}")
        return
    names = argv or list(RENDERS)
    unknown = [n for n in names if n not in RENDERS]
    if unknown:
        sys.exit(f"rendus inconnus : {', '.join(unknown)}")
    for name in names:
        render(name, RENDERS[name])


main()
