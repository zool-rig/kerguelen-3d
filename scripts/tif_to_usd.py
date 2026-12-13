#!/usr/bin/env python3
"""Convertit un MNT GeoTIFF (projection métrique) en maillage USD.
 
Usage :
    python scripts/tif_to_usd.py data/processed/kerguelen_local_120.tif output/kerguelen.usda
    python scripts/tif_to_usd.py data/processed/kerguelen_local_120.tif output/terrain_lod120.usdc --exag 2
 
Dépendances : pip install usd-core rasterio numpy
 
Conventions :
    - 1 unité = 1 mètre (metersPerUnit = 1), axe vertical Y.
    - X vers l'est, -Z vers le nord (repère main droite, Y en haut).
    - Un sommet par centre de pixel, un quad par cellule entre 4 pixels.
    - Sur le littoral, les cellules sont découpées le long de la ligne
      altitude == --sea-level (façon marching squares) : la côte suit le
      relief au lieu de faire des marches d'escalier.
    - --rtin SEUIL : au lieu d'un quad par cellule, maillage adaptatif RTIN (rtin.py),
      triangles gardés tant que l'erreur verticale dépasse SEUIL mètres. Le MNT est
      complété jusqu'à 2^k + 1 de côté (à l'est et au sud, par de la mer non valide) ;
      les sommets restent des centres de pixels, donc points, UVs et normales sont
      calculés comme pour la grille. Les triangles sont toujours coupés là où la terre
      deviendrait mer (ou l'inverse) ; la côte est ensuite découpée de la même façon,
      le long des arêtes des triangles.
"""
 
import argparse
import sys
import time
 
import numpy as np
import rasterio
from pxr import Gf, Sdf, Usd, UsdGeom, Vt

import rtin
 
 
def read_dem(path):
    """Lit la bande 1 du GeoTIFF et renvoie (hauteurs, masque_valide, transform)."""
    with rasterio.open(path) as src:
        if src.crs is not None and src.crs.is_geographic:
            sys.exit(
                f"{path} est en degrés ({src.crs}). Reprojette d'abord en mètres "
                "avec gdalwarp (projection tmerc locale ou UTM)."
            )
        heights = src.read(1).astype(np.float32)
        nodata = src.nodata
        transform = src.transform
 
    valid = np.isfinite(heights)
    if nodata is not None:
        valid &= heights != nodata
    return heights, valid, transform
 
 
def pad_for_rtin(heights, valid):
    """Complète la grille à l'est et au sud jusqu'à n × n, n = 2^k + 1 (mer non valide)."""
    rows, cols = heights.shape
    n = (1 << (max(rows, cols) - 2).bit_length()) + 1
    h = np.zeros((n, n), dtype=heights.dtype)
    v = np.zeros((n, n), dtype=bool)
    h[:rows, :cols] = heights
    v[:rows, :cols] = valid
    return h, v


def rtin_faces(heights, valid, max_error, sea_level, coast_px=1):
    """Triangles RTIN en anneaux d'indices de grille (k = j * n + i), et la grille complétée."""
    grid_h, grid_valid = pad_for_rtin(heights, valid)
    n = grid_h.shape[0]
    t = time.perf_counter()
    # sea_level : on coupe toujours là où la terre deviendrait mer (ou l'inverse).
    errors = rtin.compute_errors(np.where(grid_valid, grid_h, 0).astype(np.float32), sea_level,
                                 coast_px)
    vertices, triangles = rtin.extract(errors, max_error)
    print(f"RTIN : grille {n} x {n}, seuil {max_error:g} m, {len(triangles):_} triangles "
          f"avant découpage de la côte ({time.perf_counter() - t:.0f} s)".replace("_", " "))
    flat = vertices[:, 0] * n + vertices[:, 1]
    return flat[triangles], grid_h, grid_valid


def build_mesh(heights, valid, transform, sea_level, exag, step, rtin_error=None, rtin_coast=None):
    """Construit points, faceVertexCounts, faceVertexIndices et UVs."""
    if step > 1:
        heights = heights[::step, ::step]
        valid = valid[::step, ::step]
 
    rows, cols = heights.shape  # emprise du raster : les UVs vont de 0 à 1 dessus

    # Faces = anneaux d'indices de grille, k = j * gcols + i, dans le sens qui donne
    # une normale vers +Y. Grille : un quad par cellule ; RTIN : des triangles, sur une
    # grille complétée (gcols > cols), dont les sommets ajoutés sont en mer non valide.
    if rtin_error is None:
        grid_h, grid_valid = heights, valid
    else:
        # Tolérance de côte en pixels : la règle terre / mer ne coupe que les triangles
        # plus grands (1 pixel = côte au pixel près).
        coast_px = max(1, round(rtin_coast / (transform.a * step))) if rtin_coast else 1
        rings, grid_h, grid_valid = rtin_faces(heights, valid, rtin_error, sea_level, coast_px)
    gcols = grid_h.shape[1]
    n_grid = grid_h.size
    flat_h = grid_h.ravel()
    land = grid_valid & (grid_h > sea_level)
    flat_land = land.ravel()

    if rtin_error is None:
        # Une cellule = le carré entre les pixels (j, i), (j+1, i), (j+1, i+1), (j, i+1).
        # L'ordre k -> k+cols -> k+cols+1 -> k+1 donne une normale vers +Y (vers le ciel).
        all_valid = valid[:-1, :-1] & valid[1:, :-1] & valid[1:, 1:] & valid[:-1, 1:]
        n_land = (land[:-1, :-1].astype(np.int8) + land[1:, :-1]
                  + land[1:, 1:] + land[:-1, 1:])

        # 1) Cellules entièrement à terre : un quad (vectorisé).
        cj, ci = np.nonzero(all_valid & (n_land == 4))
        k = cj * cols + ci
        full_faces = np.stack([k, k + cols, k + cols + 1, k + 1], axis=1)

        # 2) Cellules du littoral (1 à 3 coins à terre), découpées plus bas.
        cj, ci = np.nonzero(all_valid & (n_land > 0) & (n_land < 4))
        k = cj * cols + ci
        coast_rings = np.stack([k, k + cols, k + cols + 1, k + 1], axis=1)
    else:
        # Même tri pour les triangles : entièrement à terre, sur la côte, ou en mer.
        all_valid = grid_valid.ravel()[rings].all(axis=1)
        n_land = flat_land[rings].sum(axis=1)
        full_faces = rings[all_valid & (n_land == 3)]
        coast_rings = rings[all_valid & (n_land > 0) & (n_land < 3)]

    # Faces du littoral : on découpe l'anneau le long de la ligne altitude == sea_level,
    # comme les marching squares. Sur chaque arête terre/mer, on place un nouveau sommet
    # à l'endroit interpolé où l'altitude croise le niveau de la mer. Le relief étant
    # linéaire le long d'une arête, ça vaut aussi pour les longues arêtes du RTIN.
    edge_vertex = {}      # (coin a, coin b) -> indice du sommet de côte
    coast_ij = []         # coordonnées de grille (j, i) fractionnaires des sommets de côte
 
    def crossing(a, b):
        """Sommet de côte sur l'arête a-b, partagé par les deux cellules voisines."""
        key = (a, b) if a < b else (b, a)
        idx = edge_vertex.get(key)
        if idx is None:
            a0, b0 = key
            ha, hb = flat_h[a0], flat_h[b0]
            t = (sea_level - ha) / (hb - ha)
            ja, ia = divmod(a0, gcols)
            jb, ib = divmod(b0, gcols)
            idx = n_grid + len(coast_ij)
            coast_ij.append((ja + t * (jb - ja), ia + t * (ib - ia)))
            edge_vertex[key] = idx
        return idx
 
    coast_counts, coast_indices = [], []
    for ring in coast_rings.tolist():
        poly = []
        # Découpage de Sutherland-Hodgman de l'anneau par le demi-plan « terre ».
        for n in range(len(ring)):
            a, b = ring[n], ring[(n + 1) % len(ring)]
            if flat_land[a]:
                poly.append(a)
            if flat_land[a] != flat_land[b]:
                poly.append(crossing(a, b))
        coast_counts.append(len(poly))
        coast_indices.extend(poly)
 
    if not len(full_faces) and not coast_counts:
        sys.exit("Aucune cellule à garder : vérifie --sea-level et le nodata du fichier.")
 
    face_counts = np.concatenate([
        np.full(len(full_faces), full_faces.shape[1], dtype=np.int32),
        np.asarray(coast_counts, dtype=np.int32),
    ])
    raw_indices = np.concatenate([
        full_faces.ravel(),
        np.asarray(coast_indices, dtype=np.int64),
    ])
 
    # On ne garde que les sommets utilisés et on renumérote les indices.
    used, remapped = np.unique(raw_indices, return_inverse=True)
    face_indices = remapped.astype(np.int32)
 
    # Coordonnées de grille (j, i) et altitude de chaque sommet utilisé.
    coast_ij = np.asarray(coast_ij, dtype=np.float64).reshape(-1, 2)
    is_grid = used < n_grid
    vj = np.empty(used.size)
    vi = np.empty(used.size)
    vh = np.empty(used.size)
    vj[is_grid], vi[is_grid] = np.divmod(used[is_grid], gcols)
    vh[is_grid] = flat_h[used[is_grid]]
    coast_ids = used[~is_grid] - n_grid
    vj[~is_grid] = coast_ij[coast_ids, 0]
    vi[~is_grid] = coast_ij[coast_ids, 1]
    vh[~is_grid] = sea_level  # par construction, la côte est au niveau de la mer
 
    # Passage des coordonnées de grille aux coordonnées projetées (centre des pixels).
    px = transform.a * step  # taille du pixel en x (positive)
    py = transform.e * step  # taille du pixel en y (négative, la ligne 0 est au nord)
    points = np.empty((used.size, 3), dtype=np.float32)
    points[:, 0] = transform.c + (vi + 0.5) * px
    points[:, 1] = vh * exag
    points[:, 2] = -(transform.f + (vj + 0.5) * py)  # le nord vers -Z
 
    # UVs : u vers l'est, v vers le nord, de 0 à 1 bord à bord sur l'emprise du raster.
    # Le sommet (j, i) est au centre du pixel, d'où le +0.5 : une texture reprojetée
    # avec le même -te que le MNT tombe pile dessus, quelle que soit sa résolution.
    uvs = np.empty((used.size, 2), dtype=np.float32)
    uvs[:, 0] = (vi + 0.5) / cols
    uvs[:, 1] = 1.0 - (vj + 0.5) / rows
 
    normals = vertex_normals(grid_h, grid_valid, vj, vi, px, -py, exag)
    return points, face_counts, face_indices, uvs, normals


def vertex_normals(heights, valid, vj, vi, px, py, exag):
    """Normales lissées par sommet, en repère USD (X est, Y haut, -Z nord).

    Même calcul que dem_to_normalmap.py pour le maillage bas : gradient du MNT en
    différences centrées sur la grille, interpolé en bilinéaire aux sommets de côte
    (coordonnées de grille fractionnaires). La normal map s'appuie sur ces normales.
    """
    # Nodata ramené au niveau de la mer, comme dans dem_to_normalmap.py.
    h = np.where(valid, heights, 0.0).astype(np.float32) * np.float32(exag)
    dz_drow, dz_dcol = np.gradient(h, py, px)  # lignes vers le sud, colonnes vers l'est
    rows, cols = h.shape

    j0 = np.clip(np.floor(vj).astype(np.int64), 0, rows - 2)
    i0 = np.clip(np.floor(vi).astype(np.int64), 0, cols - 2)
    fj = (vj - j0)[:, None]
    fi = (vi - i0)[:, None]

    # Normale en (est, nord, haut) = (-dz/dx, -dz/dy, 1), avec dz/dnord = -dz/dligne.
    grid = np.stack([-dz_dcol, dz_drow, np.ones_like(h)], axis=-1)
    grid /= np.linalg.norm(grid, axis=-1, keepdims=True)
    n = ((1 - fj) * ((1 - fi) * grid[j0, i0] + fi * grid[j0, i0 + 1])
         + fj * ((1 - fi) * grid[j0 + 1, i0] + fi * grid[j0 + 1, i0 + 1]))
    n /= np.linalg.norm(n, axis=-1, keepdims=True)

    # (est, nord, haut) -> USD (X, Y, Z) = (est, haut, -nord)
    return np.stack([n[:, 0], n[:, 2], -n[:, 1]], axis=1).astype(np.float32)
 
 
def write_usd(path, points, face_counts, face_indices, uvs, normals, name, udim=()):
    stage = Usd.Stage.CreateNew(path)
    UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
    UsdGeom.SetStageMetersPerUnit(stage, UsdGeom.LinearUnits.meters)
 
    root = UsdGeom.Xform.Define(stage, f"/{name}")
    stage.SetDefaultPrim(root.GetPrim())
 
    mesh = UsdGeom.Mesh.Define(stage, f"/{name}/terrain")
    mesh.CreatePointsAttr(Vt.Vec3fArray.FromNumpy(points))
    mesh.CreateFaceVertexCountsAttr(Vt.IntArray.FromNumpy(face_counts))
    mesh.CreateFaceVertexIndicesAttr(Vt.IntArray.FromNumpy(face_indices))
    # Sans ça, USD considère le mesh comme une surface de subdivision Catmull-Clark.
    mesh.CreateSubdivisionSchemeAttr(UsdGeom.Tokens.none)
    # Normales lissées par sommet : pas besoin de « Shade Smooth » dans le DCC,
    # et ce sont celles qu'attend la normal map.
    mesh.CreateNormalsAttr(Vt.Vec3fArray.FromNumpy(normals))
    mesh.SetNormalsInterpolation(UsdGeom.Tokens.vertex)
 
    lo, hi = points.min(axis=0), points.max(axis=0)
    mesh.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(*map(float, lo)), Gf.Vec3f(*map(float, hi))]))
 
    st = UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
        "st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex
    )
    st.Set(Vt.Vec2fArray.FromNumpy(uvs))
    # UV des textures UDIM (hires_textures.py) : st × f, l'île couvre [0, f] et chaque
    # carré unité tombe sur sa tuile. Écrites dans le maillage plutôt que calculées dans
    # le shader (UsdTransform2d) : Storm 24.11 ne compile pas UsdTransform2d + UDIM, et
    # glTF / Godot n'ont de toute façon que des jeux d'UV.
    for f in udim:
        UsdGeom.PrimvarsAPI(mesh).CreatePrimvar(
            f"st_x{f}", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex
        ).Set(Vt.Vec2fArray.FromNumpy(np.ascontiguousarray(uvs * f)))
 
    stage.GetRootLayer().Save()
    return lo, hi
 
 
def main():
    parser = argparse.ArgumentParser(description="GeoTIFF (MNT en mètres) vers maillage USD")
    parser.add_argument("input", help="GeoTIFF reprojeté en mètres, ex. data/processed/kerguelen_local_120.tif")
    parser.add_argument("output", help="fichier USD de sortie (.usda texte ou .usdc binaire)")
    parser.add_argument("--exag", type=float, default=1.0, help="exagération verticale (défaut 1)")
    parser.add_argument("--sea-level", type=float, default=1.0,
                        help="altitude du trait de côte, en mètres (défaut 1). Un peu au-dessus de 0 "
                             "car la mer vaut 0 dans le MNT : à 0 pile, la côte se colle aux pixels de mer")
    parser.add_argument("--step", type=int, default=1,
                        help="ne garder qu'un pixel sur N, pour un aperçu rapide (défaut 1)")
    parser.add_argument("--rtin", type=float, metavar="SEUIL",
                        help="maillage adaptatif RTIN : erreur verticale visée en mètres "
                             "(l'erreur réelle peut atteindre ~1,7 × SEUIL), au lieu de la grille")
    parser.add_argument("--rtin-coast", type=float, metavar="M",
                        help="avec --rtin : pas de la côte en mètres (défaut : 1 pixel). La règle "
                             "terre / mer ne force la coupe que des triangles plus grands que M")
    parser.add_argument("--name", default="Kerguelen", help="nom du prim racine")
    parser.add_argument("--udim", type=int, nargs="*", default=[3, 4], metavar="F",
                        help="facteurs UDIM : primvars st_xF = st × F (défaut 3 4 ; aucun : --udim)")
    args = parser.parse_args()
 
    heights, valid, transform = read_dem(args.input)
    print(f"Raster : {heights.shape[1]} x {heights.shape[0]} pixels, "
          f"pixel de {transform.a:g} m, altitude max {np.nanmax(np.where(valid, heights, np.nan)):.0f} m")
 
    points, counts, indices, uvs, normals = build_mesh(
        heights, valid, transform, args.sea_level, args.exag, max(args.step, 1), args.rtin,
        args.rtin_coast,
    )
    lo, hi = write_usd(args.output, points, counts, indices, uvs, normals, args.name, args.udim)
 
    print(f"Maillage : {len(points):,} sommets, {len(counts):,} faces".replace(",", " "))
    print(f"Emprise : X {lo[0]:.0f} à {hi[0]:.0f} m, Z {lo[2]:.0f} à {hi[2]:.0f} m, "
          f"Y {lo[1]:.0f} à {hi[1]:.0f}")
    print(f"Écrit : {args.output}")
 
 
if __name__ == "__main__":
    main()
 