#!/usr/bin/env python3
"""RTIN (Right-Triangulated Irregular Network), à la Martini de Mapbox.

Maillage adaptatif d'une grille de hauteurs carrée de n × n sommets, n = 2^k + 1.
On part de deux triangles rectangles isocèles qui couvrent le carré, et on coupe un
triangle en deux (angle droit → milieu de l'hypoténuse) seulement si l'erreur
verticale commise en ne le coupant pas dépasse un seuil (en mètres).

Le seuil n'est pas une borne stricte de l'erreur réelle (voir
test_erreur_reelle_proche_du_seuil) : ~1,2 × le seuil sur un relief lisse synthétique,
jusqu'à ~1,7 × sur le MNT réel (extrait du mont Ross à 120 m, seuils 20 et 50 m).

Conventions :
    sommet    (j, i) = (ligne, colonne), comme dans le reste du projet (ligne 0 au nord).
    triangle  (a, b, c) : c est l'angle droit, ab l'hypoténuse.
    sens      aire signée > 0 dans le repère (j, i) (voir signed_area dans les tests),
              c'est-à-dire le même sens que les quads de tif_to_usd.py : normale vers +Y.
    erreurs   tableau (n, n), rangée au pixel du milieu de l'hypoténuse. Ce pixel est
              partagé par les deux triangles du « losange », qui lisent donc la même
              valeur et prennent la même décision : pas de fissure.

Deux passes :
    compute_errors(heights)      une seule fois, des plus petits triangles aux plus grands ;
    extract(errors, max_error)   autant de fois qu'on veut (un seuil par LOD).

Deux implémentations, aux résultats identiques (vérifié par les tests) :
    compute_errors_tree, extract_tree   lisibles, sur Vertex / Triangle : la référence ;
    compute_errors, extract             compilées par numba, triangles numérotés comme un
                                        tas binaire (voir decode), sommets en entiers.
"""

from typing import NamedTuple

import numpy as np
from numba import njit


class Vertex(NamedTuple):
    j: int
    i: int


class Triangle(NamedTuple):
    a: Vertex
    b: Vertex
    c: Vertex


def check_size(n: int) -> int:
    """Renvoie k si n = 2^k + 1 (k ≥ 1), sinon lève ValueError."""
    k = (n - 1).bit_length() - 1
    if n < 3 or (1 << k) + 1 != n:
        raise ValueError(f"la grille doit faire 2^k + 1 sommets de côté, pas {n}")
    return k


def midpoint(a: Vertex, b: Vertex) -> Vertex:
    """Milieu de l'hypoténuse ab. N'a de sens que si le triangle n'est pas minimal."""
    return Vertex((a.j + b.j) // 2, (a.i + b.i) // 2)


def roots(n: int) -> tuple[Triangle, Triangle]:
    """Les deux triangles qui couvrent le carré, coupé par la diagonale NO–SE."""
    m = n - 1
    return (
        Triangle(Vertex(m, m), Vertex(0, 0), Vertex(m, 0)),
        Triangle(Vertex(0, 0), Vertex(m, m), Vertex(0, m)),
    )


def is_minimal(tri: Triangle) -> bool:
    """Vrai si le triangle ne peut plus être coupé : le milieu de l'hypoténuse ne tombe
    pas sur un pixel (une des deux sommes a + b est impaire)."""
    return (tri.a.j + tri.b.j) % 2 == 1 or (tri.a.i + tri.b.i) % 2 == 1


def children(tri: Triangle) -> tuple[Triangle, Triangle]:
    """Les deux moitiés de tri, avec le milieu de l'hypoténuse comme nouvel angle droit.

    (a, m, c) et (m, b, c) tournés pour mettre m en dernier : une permutation circulaire
    garde le sens du parent."""
    m = midpoint(tri.a, tri.b)
    return (
        Triangle(tri.c, tri.a, m),
        Triangle(tri.b, tri.c, m),
    )


# --------------------------------------------------------------------------- numérotation
# Triangles numérotés comme un tas binaire : racines 2 et 3, enfants de id = 2·id et
# 2·id + 1. En binaire, id = 1 suivi du chemin depuis la racine : le premier bit après
# le 1 de tête choisit la racine, chaque bit suivant choisit l'enfant (children()[bit]).
# Le niveau d va de 2^(d+1) à 2^(d+2) - 1 : parcourir les id à l'envers, c'est parcourir
# les niveaux du plus fin au plus grossier, sans liste de niveaux.


def decode(tri_id: int, n: int) -> Triangle:
    """Triangle de numéro tri_id (≥ 2) dans une grille de n × n sommets.

    On part de roots(n)[premier bit après le 1 de tête], puis on descend avec
    children(...)[bit] pour chacun des bits suivants, du plus fort au plus faible.
    Exemple : 13 = 0b1101 → racine 1, puis enfant 0, puis enfant 1.
    """
    if tri_id < 2:
        raise ValueError(f"numéro de triangle invalide : {tri_id} (les racines sont 2 et 3)")
    depth = tri_id.bit_length() - 2           # choix après la racine (13 → 2)
    tri = roots(n)[(tri_id >> depth) & 1]     # bit juste après le 1 de tête
    for k in range(depth - 1, -1, -1):        # bits suivants, du plus fort au plus faible
        tri = children(tri)[(tri_id >> k) & 1]
    return tri


def compute_errors_tree(heights: np.ndarray, sea_level: float | None = None,
                        coast_px: int = 1) -> np.ndarray:
    """Passe 1 (version lisible) : erreur de chaque milieu d'hypoténuse, max sur tout
    le sous-arbre.

    heights : (n, n), n = 2^k + 1. Renvoie un tableau float32 (n, n), à 0 aux pixels
    qui ne sont le milieu d'aucune hypoténuse (les coins, par exemple).

    sea_level : si donné, l'erreur est infinie quand le milieu passe de la terre à la
    mer (ou l'inverse) entre le vrai relief et l'interpolation. Sans ça, un grand
    triangle dont les coins sont sur la côte (quelques mètres) recouvre la mer qu'il
    enjambe, puisque l'erreur verticale reste sous le seuil : 567 km² de mer couverts
    au seuil 20 m sur le MNT 120 m, contre ~2 km² avec cette règle (+27 % de triangles).

    coast_px : la règle terre / mer ne coupe que les triangles dont l'hypoténuse s'étend
    sur plus de coast_px pixels (1 : côte au pixel près). Au-delà de 1, la côte est
    décrite avec un pas de ~coast_px pixels : beaucoup moins de sommets (au 30 m,
    seuil 20 m : 468 008 sommets à 1 px, 324 010 à 2 px, 261 606 à 4 px), au prix
    d'erreurs terre / mer à cette échelle.

    Les triangles sont traités niveau par niveau, du plus fin au plus grossier. Un
    parcours récursif postfixe ne suffirait pas : un parent lirait l'erreur au milieu
    d'un enfant avant que l'autre triangle du losange (dans une autre branche de
    l'arbre) l'ait complétée, d'où des fissures. Le milieu est visité par les deux
    triangles du losange : max avec la valeur déjà rangée.
    """
    n = heights.shape[0]
    check_size(n)
    if n != heights.shape[1]:
        raise ValueError(f"grille non carrée : {heights.shape}")

    # On s'arrête avant le niveau des triangles minimaux : ils n'ont pas de milieu.
    # Tous les triangles d'un niveau ont la même taille, le premier suffit.
    levels = [roots(n)]
    while True:
        next_level = []
        for tri in levels[-1]:
            next_level.extend(children(tri))
        if is_minimal(next_level[0]):
            break
        levels.append(next_level)

    errors = np.zeros((n, n), np.float32)

    for level in reversed(levels):
        for tri in level:
            m = midpoint(tri.a, tri.b)
            true_height = heights[m]
            calculated_height = (heights[tri.a] + heights[tri.b]) / 2
            error = abs(true_height - calculated_height)
            extent = max(abs(tri.a.j - tri.b.j), abs(tri.a.i - tri.b.i))
            if sea_level is not None and extent > coast_px and (
                (true_height > sea_level) != (calculated_height > sea_level)
            ):
                error = np.inf  # terre affichée sur la mer (ou l'inverse) : couper
            for child in children(tri):
                if is_minimal(child):
                    continue
                child_m = midpoint(child.a, child.b)
                error = max(error, errors[child_m])
            errors[m] = max(error, errors[m])

    return errors


def extract_tree(errors: np.ndarray, max_error: float) -> tuple[np.ndarray, np.ndarray]:
    """Passe 2 (version lisible) : triangles gardés pour un seuil donné.

    Coupe un triangle tant qu'il n'est pas minimal et que errors[milieu] > max_error.
    Renvoie (vertices, triangles) :
        vertices  int (V, 2), couples (j, i) sans doublon ;
        triangles int (T, 3), indices dans vertices, dans l'ordre (a, b, c).

    La descente peut être récursive (contrairement à la passe 1) : elle ne fait que lire
    errors, qui ne change plus, donc l'ordre de visite est sans importance. Profondeur
    2k (22 pour n = 2049), loin de la limite de récursion de Python.
    """
    n = errors.shape[0]
    index = np.full((n, n), -1, np.int64)   # numéro de chaque pixel, -1 = pas encore vu
    vertices: list[Vertex] = []             # vertices[k] = pixel du sommet k
    triangles: list[list[int]] = []         # numéros de a, b, c

    def vertex_id(p: Vertex) -> int:
        if index[p] < 0:
            index[p] = len(vertices)
            vertices.append(p)
        return int(index[p])

    def descend(tri: Triangle) -> None:
        # is_minimal avant midpoint : midpoint arrondit si le milieu n'est pas un pixel.
        if not is_minimal(tri) and errors[midpoint(tri.a, tri.b)] > max_error:
            for child in children(tri):
                descend(child)
        else:
            triangles.append([vertex_id(tri.a), vertex_id(tri.b), vertex_id(tri.c)])

    for root in roots(n):
        descend(root)

    return np.array(vertices, np.int64), np.array(triangles, np.int64)


# --------------------------------------------------------------------------- version numba
# Même algorithme, sans objets Python : un triangle est six entiers (aj, ai, bj, bi, cj,
# ci) et children() devient « (a, b, c) → (c, a, m) si bit = 0, (b, c, m) si bit = 1 ».
# Pour n = 2^k + 1, l'arbre a 2k + 1 niveaux (0 à 2k, les triangles minimaux au niveau
# 2k) ; les triangles non minimaux sont ceux des niveaux 0 à 2k - 1, soit les numéros
# 2 à 2^(2k+1) - 1.


@njit(cache=True)
def _errors_kernel(h, sea_level, use_sea, coast_px, errors):
    n = h.shape[0]
    m = n - 1
    k2 = 0                                   # 2k : niveau des triangles minimaux
    while (1 << (k2 // 2)) < m:
        k2 += 2
    last_parent = (1 << (k2 + 1)) - 1        # plus grand numéro non minimal (niveau 2k - 1)
    first_kid_minimal = 1 << k2              # à partir d'ici, les enfants sont minimaux
    two = np.float32(2.0)
    for tid in range(last_parent, 1, -1):    # du plus fin au plus grossier
        # decode(tid) en entiers : profondeur, racine, puis un bit par niveau.
        depth = 0
        t = tid
        while t > 3:
            t >>= 1
            depth += 1
        if t & 1:
            aj, ai, bj, bi, cj, ci = 0, 0, m, m, 0, m
        else:
            aj, ai, bj, bi, cj, ci = m, m, 0, 0, m, 0
        for s in range(depth - 1, -1, -1):
            mj, mi = (aj + bj) >> 1, (ai + bi) >> 1
            if (tid >> s) & 1:
                aj, ai, bj, bi, cj, ci = bj, bi, cj, ci, mj, mi
            else:
                aj, ai, bj, bi, cj, ci = cj, ci, aj, ai, mj, mi
        mj, mi = (aj + bj) >> 1, (ai + bi) >> 1

        # Mêmes calculs (et même précision, float32) que compute_errors_tree.
        true_height = h[mj, mi]
        calculated = (h[aj, ai] + h[bj, bi]) / two
        err = abs(true_height - calculated)
        extent = max(abs(aj - bj), abs(ai - bi))
        if use_sea and extent > coast_px and ((true_height > sea_level) != (calculated > sea_level)):
            err = np.float32(np.inf)
        if tid < first_kid_minimal:          # enfants non minimaux : (c, a, m) et (b, c, m)
            e = errors[(cj + aj) >> 1, (ci + ai) >> 1]
            if e > err:
                err = e
            e = errors[(bj + cj) >> 1, (bi + ci) >> 1]
            if e > err:
                err = e
        if err > errors[mj, mi]:
            errors[mj, mi] = err


def compute_errors(heights: np.ndarray, sea_level: float | None = None,
                   coast_px: int = 1) -> np.ndarray:
    """Passe 1 (numba) : mêmes entrées et même résultat que compute_errors_tree."""
    n = heights.shape[0]
    check_size(n)
    if n != heights.shape[1]:
        raise ValueError(f"grille non carrée : {heights.shape}")
    h = np.ascontiguousarray(heights, dtype=np.float32)
    errors = np.zeros((n, n), np.float32)
    use_sea = sea_level is not None
    _errors_kernel(h, np.float32(sea_level if use_sea else 0.0), use_sea, int(coast_px), errors)
    return errors


@njit(cache=True)
def _extract_kernel(errors, max_error, fill, index, vertices, triangles):
    """Descente en profondeur avec une pile de triangles (six entiers chacun), dans le
    même ordre que extract_tree (racine 0 puis 1, enfant 0 puis 1). fill = False : ne
    fait que compter les triangles gardés."""
    n = errors.shape[0]
    m = n - 1
    stack = np.empty((128, 6), np.int64)     # profondeur ≤ 2k + 1, largement assez
    stack[0] = (0, 0, m, m, 0, m)            # racine 1, dépilée en second
    stack[1] = (m, m, 0, 0, m, 0)            # racine 0
    top = 2
    n_tri = 0
    n_vert = 0
    while top > 0:
        top -= 1
        aj, ai, bj, bi, cj, ci = stack[top]
        minimal = ((aj + bj) & 1) or ((ai + bi) & 1)
        if not minimal:
            mj, mi = (aj + bj) >> 1, (ai + bi) >> 1
            if errors[mj, mi] > max_error:
                stack[top] = (bj, bi, cj, ci, mj, mi)       # enfant 1, dépilé en second
                stack[top + 1] = (cj, ci, aj, ai, mj, mi)   # enfant 0
                top += 2
                continue
        if fill:
            for v, (pj, pi) in enumerate(((aj, ai), (bj, bi), (cj, ci))):
                if index[pj, pi] < 0:
                    index[pj, pi] = n_vert
                    vertices[n_vert, 0] = pj
                    vertices[n_vert, 1] = pi
                    n_vert += 1
                triangles[n_tri, v] = index[pj, pi]
        n_tri += 1
    return n_tri, n_vert


def extract(errors: np.ndarray, max_error: float) -> tuple[np.ndarray, np.ndarray]:
    """Passe 2 (numba) : mêmes sommets et triangles, dans le même ordre, qu'extract_tree.

    Deux descentes : la première compte les triangles, la seconde remplit des tableaux
    de la bonne taille (au plus T + 2 sommets pour T triangles d'un carré)."""
    n = errors.shape[0]
    index = np.full((n, n), -1, np.int64)
    dummy = np.empty((0, 3), np.int64)
    n_tri, _ = _extract_kernel(errors, float(max_error), False, index, dummy, dummy)
    vertices = np.empty((n_tri + 2, 2), np.int64)
    triangles = np.empty((n_tri, 3), np.int64)
    _, n_vert = _extract_kernel(errors, float(max_error), True, index, vertices, triangles)
    return vertices[:n_vert], triangles
