"""Exporte le terrain et les toponymes de kerguelen.usda en glTF binaire (.glb) pour Godot.

Godot n'importe pas l'USD : on passe par Blender, qui lit l'USD (variants compris, voir
build_scene.import_terrain) et écrit le glTF.

Usage (depuis la racine du dépôt) :
    blender -b --python scripts/export_gltf.py                 # LOD 120 → godot/assets/terrain/
    blender -b --python scripts/export_gltf.py -- --lod 600    # maillage 600 m (léger, pour tester)

Ce que contient le .glb :
    - le maillage du LOD, avec ses normales et un seul jeu d'UV (st) : le glTF ne connaît
      pas l'UDIM, les primvars st_x3 / st_x4 sont retirées et les textures sont celles
      à 30 m (tex30m) ;
    - le matériau : albedo, normal map, et la rugosité dans une texture
      metallicRoughness (voir roughness_texture) ;
    - les toponymes : un nœud par lieu (Names/Peaks/Mont_Ross…), avec les attributs
      kerguelen:* en « extras » glTF, que Godot range dans les métadonnées du nœud
      (get_meta("extras")).

Repère : le glTF est Y-up comme l'USD ; l'exporteur annule la rotation Z-up de Blender.
Dans Godot : X est, Y haut, -Z nord, 1 unité = 1 m, origine au centre de l'archipel.
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_scene import ROOT, check_variants, import_terrain  # noqa: E402

OUT_DIR = ROOT / "godot" / "assets" / "terrain"
ROUGHNESS_GROUND = 0.9   # comme assemble_usd.py
ROUGHNESS_WATER = 0.05


def parse_args():
    ap = argparse.ArgumentParser(prog="export_gltf.py")
    ap.add_argument("--lod", default="120", metavar="N",
                    help="maillage : variant lodN (défaut 120), ou N_rtinS pour un RTIN "
                         "(ex. 30_rtin20_c60)")
    ap.add_argument("--out", help="fichier .glb (défaut godot/assets/terrain/kerguelen_lodN.glb)")
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    args.out = Path(args.out).resolve() if args.out else OUT_DIR / f"kerguelen_lod{args.lod}.glb"
    return args


def bake_root_rotation(root):
    """L'import USD tourne la racine de 90° autour de X (Y-up → Z-up) ; l'exporteur glTF
    tourne toute la scène dans l'autre sens (Z-up → Y-up). Sans rien faire, le glTF
    garde une racine tournée et des enfants aux coordonnées permutées. On fige la
    rotation dans les données : chaque descendant B devient R·B·R⁻¹ (une translation t
    devient R·t), chaque maillage reçoit R ; la racine repasse à l'identité."""
    r = root.matrix_basis.copy()
    r_inv = r.inverted()
    for obj in root.children_recursive:
        obj.matrix_basis = r @ obj.matrix_basis @ r_inv
        if obj.type == "MESH":
            obj.data.transform(r)        # positions et normales
    root.matrix_basis.identity()


def keep_uv(mesh, name="st"):
    """Retire les jeux d'UV UDIM (st_x3, st_x4) : seul st sert sans UDIM."""
    for uv in list(mesh.uv_layers):
        if uv.name != name:
            mesh.uv_layers.remove(uv)


def roughness_texture(mat):
    """glTF n'a pas de « Multiply Add » : la rugosité doit venir d'une texture
    metallicRoughness (G = rugosité, B = métal). On la calcule depuis le masque d'eau
    (0,9 sur la terre → 0,05 sur les lacs) et on la branche directement sur Roughness."""
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = next(n for n in nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    rough_in = bsdf.inputs["Roughness"]
    if not rough_in.links:
        return
    # Remonter jusqu'à l'image du masque d'eau, à travers le Multiply Add de l'import.
    node = rough_in.links[0].from_node
    while node.bl_idname != "ShaderNodeTexImage":
        node = next(i for i in node.inputs if i.links).links[0].from_node
    water = node.image
    w, h = water.size
    px = np.empty(w * h * 4, dtype=np.float32)
    water.pixels.foreach_get(px)
    r = px[0::4]
    rough = ROUGHNESS_GROUND + r * (ROUGHNESS_WATER - ROUGHNESS_GROUND)
    out = np.zeros((w * h, 4), dtype=np.float32)
    out[:, 1] = rough          # G : rugosité
    out[:, 3] = 1.0            # B (métal) = 0, A = 1
    img = bpy.data.images.new("kerguelen_roughness", w, h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(out.ravel())
    img.pack()                 # pas de fichier sur disque : l'exporteur l'écrit dans le .glb

    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Linear"
    uv_in = node.inputs["Vector"]
    if uv_in.links:            # même jeu d'UV que le masque d'eau
        links.new(uv_in.links[0].from_socket, tex.inputs["Vector"])
    sep = nodes.new("ShaderNodeSeparateColor")
    links.new(tex.outputs["Color"], sep.inputs["Color"])
    links.new(sep.outputs["Green"], rough_in)
    bsdf.inputs["Metallic"].default_value = 0.0


def main():
    args = parse_args()
    check_variants(args.lod, "tex30m")
    bpy.ops.wm.read_homefile(use_empty=True, use_factory_startup=True, use_splash=False)
    terrain = import_terrain(args.lod, "tex30m")
    root = terrain
    while root.parent:
        root = root.parent
    bake_root_rotation(root)
    keep_uv(terrain.data)
    for mat in terrain.data.materials:
        roughness_texture(mat)

    args.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=str(args.out),
        export_format="GLB",
        export_yup=True,
        export_extras=True,        # propriétés kerguelen:* des toponymes → extras
        export_normals=True,       # normales du MNT (normales personnalisées)
        export_tangents=False,     # Godot les recalcule (MikkTSpace) depuis st
        export_image_format="AUTO",
    )
    print(f"Écrit : {args.out} ({args.out.stat().st_size / 1e6:.0f} Mo)")


main()
