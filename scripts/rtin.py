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
"""

from typing import NamedTuple

import numpy as np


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


def compute_errors(heights: np.ndarray, sea_level: float | None = None) -> np.ndarray:
    """Passe 1 : erreur de chaque milieu d'hypoténuse, max sur tout le sous-arbre.

    heights : (n, n), n = 2^k + 1. Renvoie un tableau float32 (n, n), à 0 aux pixels
    qui ne sont le milieu d'aucune hypoténuse (les coins, par exemple).

    sea_level : si donné, l'erreur est infinie quand le milieu passe de la terre à la
    mer (ou l'inverse) entre le vrai relief et l'interpolation. Sans ça, un grand
    triangle dont les coins sont sur la côte (quelques mètres) recouvre la mer qu'il
    enjambe, puisque l'erreur verticale reste sous le seuil : 567 km² de mer couverts
    au seuil 20 m sur le MNT 120 m, contre ~2 km² avec cette règle (+27 % de triangles).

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
            if sea_level is not None and (
                (true_height > sea_level) != (calculated_height > sea_level)
            ):
                error = np.inf  # terre affichée sur la mer (ou l'inverse) : toujours couper
            for child in children(tri):
                if is_minimal(child):
                    continue
                child_m = midpoint(child.a, child.b)
                error = max(error, errors[child_m])
            errors[m] = max(error, errors[m])

    return errors


def extract(errors: np.ndarray, max_error: float) -> tuple[np.ndarray, np.ndarray]:
    """Passe 2 : triangles gardés pour un seuil donné.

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
