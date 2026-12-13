"""Tests du RTIN (scripts/rtin.py). Lancer : .venv/bin/python -m pytest tests -q"""

from collections import Counter

import numpy as np
import pytest

import rtin

# --------------------------------------------------------------------------- outils


def tri(a, b, c):
    """Triangle rtin à partir de trois couples (j, i), tuples ou lignes numpy."""
    return rtin.Triangle(*(rtin.Vertex(int(p[0]), int(p[1])) for p in (a, b, c)))


def signed_area(a, b, c):
    """Aire signée dans le repère (j, i). > 0 pour (0,0) → (1,0) → (1,1), le sens des
    quads de tif_to_usd.py (k → k+cols → k+cols+1 → k+1), donc normale vers +Y."""
    return ((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) / 2


def is_right_isoceles(tri):
    """Vrai si c est l'angle droit et les deux côtés de l'angle droit sont égaux."""
    a, b, c = (np.array(p) for p in tri)
    ca, cb = a - c, b - c
    return ca @ cb == 0 and ca @ ca == cb @ cb


def max_interpolation_error(heights, vertices, triangles):
    """Écart max entre le MNT et le maillage, sur tous les pixels couverts.

    Pour chaque triangle, interpole l'altitude en barycentrique sur les pixels de sa
    boîte englobante qui sont dedans (bords compris), et compare au MNT.
    """
    worst = 0.0
    for tri in triangles:
        p = vertices[tri].astype(float)  # (3, 2) en (j, i)
        h = heights[vertices[tri][:, 0], vertices[tri][:, 1]]
        j0, i0 = p.min(axis=0).astype(int)
        j1, i1 = p.max(axis=0).astype(int)
        jj, ii = np.mgrid[j0:j1 + 1, i0:i1 + 1]
        q = np.stack([jj.ravel(), ii.ravel()], axis=1).astype(float)

        # Coordonnées barycentriques : q = p0 + u (p1 - p0) + v (p2 - p0).
        m = np.array([p[1] - p[0], p[2] - p[0]]).T
        u, v = np.linalg.solve(m, (q - p[0]).T)
        w = 1 - u - v
        inside = (u >= -1e-9) & (v >= -1e-9) & (w >= -1e-9)
        interp = w * h[0] + u * h[1] + v * h[2]
        real = heights[jj.ravel(), ii.ravel()]
        if inside.any():
            worst = max(worst, float(np.abs(interp - real)[inside].max()))
    return worst


def edge_counts(triangles):
    """Nombre de triangles par arête (paire d'indices triée)."""
    counts = Counter()
    for a, b, c in triangles:
        for e in ((a, b), (b, c), (c, a)):
            counts[tuple(sorted(e))] += 1
    return counts


def on_border(p, q, n):
    """Vrai si l'arête pq est sur le bord du carré."""
    return any(p[k] == q[k] and p[k] in (0, n - 1) for k in (0, 1))


def mesh(heights, max_error):
    return rtin.extract(rtin.compute_errors(heights), max_error)


def noise(n, seed=0):
    return np.random.default_rng(seed).normal(0, 1, (n, n)).astype(np.float32)


# --------------------------------------------------------------------------- géométrie de base


@pytest.mark.parametrize("n", [3, 5, 17, 2049])
def test_check_size_ok(n):
    assert 1 << rtin.check_size(n) == n - 1


@pytest.mark.parametrize("n", [1, 2, 4, 6, 16, 1500])
def test_check_size_refuse(n):
    with pytest.raises(ValueError):
        rtin.check_size(n)


@pytest.mark.parametrize("n", [3, 5, 9])
def test_roots_couvrent_le_carre(n):
    r = rtin.roots(n)
    assert len(r) == 2
    for t in r:
        assert isinstance(t, rtin.Triangle)
        assert is_right_isoceles(t)
        assert signed_area(*t) > 0
    assert sum(signed_area(*t) for t in r) == (n - 1) ** 2


def test_midpoint():
    m = rtin.midpoint(rtin.Vertex(0, 0), rtin.Vertex(2, 4))
    assert isinstance(m, rtin.Vertex)
    assert m == rtin.Vertex(j=1, i=2)


def test_is_minimal():
    # Hypoténuse = diagonale d'un pixel : le milieu tombe entre deux pixels.
    assert rtin.is_minimal(tri((0, 0), (1, 1), (1, 0)))
    # Hypoténuse horizontale de 2 pixels : le milieu (0, 1) est un pixel.
    assert not rtin.is_minimal(tri((0, 2), (0, 0), (1, 1)))
    # Racine d'une grille 3 × 3.
    for t in rtin.roots(3):
        assert not rtin.is_minimal(t)


@pytest.mark.parametrize("n", [3, 5, 9])
def test_children_jusquau_pixel(n):
    """Découpe tout l'arbre : chaque enfant est rectangle isocèle, garde le sens,
    vaut la moitié du parent, a pour angle droit le milieu de l'hypoténuse du parent,
    et on finit avec exactement 2 (n-1)² triangles minimaux."""
    stack, leaves = list(rtin.roots(n)), 0
    while stack:
        t = stack.pop()
        if rtin.is_minimal(t):
            leaves += 1
            continue
        kids = rtin.children(t)
        assert len(kids) == 2
        m = rtin.midpoint(t.a, t.b)
        for kid in kids:
            assert isinstance(kid, rtin.Triangle)
            assert is_right_isoceles(kid)
            assert kid.c == m
            assert signed_area(*kid) == signed_area(*t) / 2
        stack.extend(kids)
    assert leaves == 2 * (n - 1) ** 2


# --------------------------------------------------------------------------- numérotation


def all_levels(n):
    """Tous les niveaux de l'arbre, en largeur, enfants dans l'ordre de children()."""
    levels = [list(rtin.roots(n))]
    while not rtin.is_minimal(levels[-1][0]):
        levels.append([kid for t in levels[-1] for kid in rtin.children(t)])
    return levels


def test_decode_racines():
    r0, r1 = rtin.roots(9)
    assert rtin.decode(2, 9) == r0
    assert rtin.decode(3, 9) == r1
    assert isinstance(rtin.decode(2, 9), rtin.Triangle)


def test_decode_enfants():
    # 0b100 = 4 : racine 0, enfant 0 ; 0b111 = 7 : racine 1, enfant 1.
    r0, r1 = rtin.roots(9)
    assert rtin.decode(4, 9) == rtin.children(r0)[0]
    assert rtin.decode(7, 9) == rtin.children(r1)[1]
    # 0b1101 = 13 : racine 1, enfant 0, puis enfant 1.
    assert rtin.decode(13, 9) == rtin.children(rtin.children(r1)[0])[1]


@pytest.mark.parametrize("n", [3, 5, 9, 17])
def test_decode_ordre_du_tas(n):
    """Le parcours en largeur range les triangles dans l'ordre du tas :
    levels[d][j] a le numéro 2^(d+1) + j, pour tout l'arbre."""
    for d, level in enumerate(all_levels(n)):
        assert len(level) == 2 ** (d + 1)
        for j, t in enumerate(level):
            assert rtin.decode(2 ** (d + 1) + j, n) == t, f"niveau {d}, triangle {j}"


def test_decode_numero_invalide():
    for bad in (-1, 0, 1):
        with pytest.raises(ValueError):
            rtin.decode(bad, 9)


# --------------------------------------------------------------------------- passe 1


def test_errors_forme_et_type():
    e = rtin.compute_errors(noise(9))
    assert e.shape == (9, 9)
    assert e.dtype == np.float32
    assert (e >= 0).all()


def test_errors_grille_non_valide():
    with pytest.raises(ValueError):
        rtin.compute_errors(np.zeros((8, 8), np.float32))
    with pytest.raises(ValueError):
        rtin.compute_errors(np.zeros((9, 5), np.float32))


@pytest.mark.parametrize("pic", [(1, 1), (3, 1), (1, 3)])
def test_errors_pic_remonte(pic):
    """Un pic de 10 m loin du centre doit remonter jusqu'au milieu des racines (2, 2),
    où l'erreur propre est nulle (tout est à 0 autour) : c'est le max avec les enfants.
    (3, 1) n'est vu que par la racine du sud-ouest, traitée la première : sans le max
    avec la valeur déjà rangée, la racine du nord-est écraserait ensuite le 10 par 0.
    (1, 3) est le cas symétrique, utile si l'ordre des racines change."""
    h = np.zeros((5, 5), np.float32)
    h[pic] = 10
    assert rtin.compute_errors(h)[2, 2] == 10


def displayed_heights(n, vertices, triangles, h):
    """Altitude affichée par le maillage à chaque pixel (barycentrique)."""
    out = np.full((n, n), np.nan)
    for t in triangles:
        p = vertices[t].astype(float)
        z = h[vertices[t][:, 0], vertices[t][:, 1]]
        (j0, i0), (j1, i1) = p.min(axis=0).astype(int), p.max(axis=0).astype(int)
        jj, ii = np.mgrid[j0:j1 + 1, i0:i1 + 1]
        q = np.stack([jj.ravel(), ii.ravel()], axis=1) - p[0]
        u, v = np.linalg.solve(np.array([p[1] - p[0], p[2] - p[0]]).T, q.T)
        w = 1 - u - v
        inside = (u >= -1e-9) & (v >= -1e-9) & (w >= -1e-9)
        out[jj.ravel()[inside], ii.ravel()[inside]] = (w * z[0] + u * z[1] + v * z[2])[inside]
    return out


def ilots_dans_les_coins(n=17):
    """Mer à 0 m, un îlot à 5 m dans chaque coin : les racines ont leurs coins à terre."""
    h = np.zeros((n, n), np.float32)
    for j in (0, n - 1):
        for i in (0, n - 1):
            h[j, i] = 5
    return h


def test_sans_niveau_de_la_mer_la_mer_est_recouverte():
    """Le défaut que corrige sea_level : erreur ≤ 5 m < seuil, deux triangles à 5 m
    posés sur toute la mer."""
    h = ilots_dans_les_coins()
    _, triangles = mesh(h, 20)
    assert len(triangles) == 2


def test_niveau_de_la_mer_ni_terre_sur_la_mer_ni_mer_sur_la_terre():
    h = ilots_dans_les_coins()
    vertices, triangles = rtin.extract(rtin.compute_errors(h, sea_level=1), 20)
    shown = displayed_heights(17, vertices, triangles, h)
    assert not np.isnan(shown).any()
    assert ((shown > 1) == (h > 1)).all()


def test_niveau_de_la_mer_sans_effet_loin_de_la_cote():
    """Tout à terre : la règle ne change rien."""
    h = noise(17) + 100
    assert np.array_equal(rtin.compute_errors(h), rtin.compute_errors(h, sea_level=1))


def test_errors_plan_nulles():
    j, i = np.mgrid[0:9, 0:9]
    assert np.allclose(rtin.compute_errors((2 * j + 3 * i + 5).astype(np.float32)), 0)


# --------------------------------------------------------------------------- passe 2 : cas simples


def test_plan_deux_triangles():
    j, i = np.mgrid[0:17, 0:17]
    vertices, triangles = mesh((2 * j - 3 * i + 5).astype(np.float32), 0)
    assert len(triangles) == 2
    assert len(vertices) == 4


@pytest.mark.parametrize("n", [3, 5, 9])
def test_bruit_seuil_nul_grille_complete(n):
    vertices, triangles = mesh(noise(n), 0)
    assert len(triangles) == 2 * (n - 1) ** 2
    assert len(vertices) == n * n


def test_pic_au_centre():
    h = np.zeros((5, 5), np.float32)
    h[2, 2] = 10
    vertices, _ = mesh(h, 5)
    assert [2, 2] in vertices.tolist()
    _, triangles = mesh(h, 20)
    assert len(triangles) == 2


def test_pic_hors_du_milieu():
    """Le pic n'est le milieu d'aucune grande hypoténuse : il n'est gardé que si
    son erreur remonte jusqu'aux racines (le max de la passe 1)."""
    h = np.zeros((5, 5), np.float32)
    h[1, 1] = 10
    vertices, _ = mesh(h, 1)
    assert [1, 1] in vertices.tolist()


# --------------------------------------------------------------------------- passe 2 : propriétés

# Les seuils élevés et les grilles de 17 servent à attraper les fissures dues à un
# mauvais ordre de parcours dans la passe 1 (elles n'apparaissent pas à tous les coups).
CAS = [(n, seuil, seed) for n in (5, 9, 17) for seuil in (0, 0.3, 1, 3) for seed in (0, 1, 2)]


@pytest.mark.parametrize("n,seuil,seed", CAS)
def test_proprietes(n, seuil, seed):
    h = noise(n, seed)
    vertices, triangles = mesh(h, seuil)

    assert vertices.ndim == 2 and vertices.shape[1] == 2
    assert triangles.ndim == 2 and triangles.shape[1] == 3
    # Sommets sans doublon, tous dans la grille.
    assert len({tuple(v) for v in vertices.tolist()}) == len(vertices)
    assert vertices.min() >= 0 and vertices.max() <= n - 1

    # Sens cohérent et carré couvert exactement.
    areas = [signed_area(*vertices[t]) for t in triangles]
    assert min(areas) > 0
    assert sum(areas) == (n - 1) ** 2

    # Pas de fissure : arête intérieure dans 2 triangles, arête du bord dans 1.
    for (p, q), count in edge_counts(triangles.tolist()).items():
        expected = 1 if on_border(vertices[p], vertices[q], n) else 2
        assert count == expected, f"arête {vertices[p]}–{vertices[q]} : {count} triangle(s)"

    # Ce que garantit la passe 2 : pour chaque triangle gardé et non minimal, l'erreur
    # en son milieu d'hypoténuse (recalculée ici depuis le MNT) est sous le seuil.
    for t in triangles:
        a, b, c = tri(*vertices[t])
        if not rtin.is_minimal(rtin.Triangle(a, b, c)):
            m = rtin.midpoint(a, b)
            assert abs(h[m] - (h[a] + h[b]) / 2) <= seuil + 1e-5


def smooth(n, seed=0):
    """Relief lisse en mètres : somme de bosses et de creux gaussiens."""
    rng = np.random.default_rng(seed)
    j, i = np.mgrid[0:n, 0:n] / (n - 1)
    h = np.zeros((n, n))
    for _ in range(8):
        cj, ci = rng.uniform(0, 1, 2)
        s, a = rng.uniform(0.05, 0.3), rng.uniform(-300, 600)
        h += a * np.exp(-((j - cj) ** 2 + (i - ci) ** 2) / (2 * s * s))
    return h.astype(np.float32)


@pytest.mark.parametrize("n", [5, 9, 17])
def test_erreur_reelle_seuil_nul(n):
    h = noise(n)
    assert max_interpolation_error(h, *mesh(h, 0)) <= 1e-5


@pytest.mark.parametrize("seuil", [1, 5, 20])
def test_erreur_reelle_proche_du_seuil(seuil):
    """L'erreur réelle (sur tous les pixels) N'EST PAS strictement bornée par le seuil :
    l'erreur d'un enfant est mesurée par rapport à SON hypoténuse, pas par rapport au
    plan de l'ancêtre gardé, et les écarts de plusieurs niveaux peuvent s'additionner.
    Mesuré sur une implémentation de référence : jusqu'à ~1,2 × le seuil sur relief
    lisse, ~1,35 × sur du bruit (et jusqu'à ~1,7 × sur le vrai MNT, voir
    rtin_preview.py). Marge de 1,5 × sur ce relief synthétique."""
    for seed in range(4):
        h = smooth(65, seed)
        assert max_interpolation_error(h, *mesh(h, seuil)) <= 1.5 * seuil


def test_seuil_plus_grand_moins_de_triangles():
    errors = rtin.compute_errors(noise(33))
    counts = [len(rtin.extract(errors, s)[1]) for s in (0, 0.5, 1, 2, 4, 100)]
    assert counts == sorted(counts, reverse=True)
    assert counts[-1] == 2


# --------------------------------------------------------------------------- numba = référence


@pytest.mark.parametrize("n", [3, 5, 9, 17, 65])
@pytest.mark.parametrize("sea_level,coast_px", [(None, 1), (1.0, 1), (1.0, 4)])
def test_numba_identique_a_la_version_arbre(n, sea_level, coast_px):
    """compute_errors / extract (numba, numéros) donnent exactement, au bit près et dans
    le même ordre, ce que donnent compute_errors_tree / extract_tree (Vertex, Triangle)."""
    for h in (noise(n) * 3, smooth(n), ilots_dans_les_coins(n)):
        ref = rtin.compute_errors_tree(h, sea_level, coast_px)
        fast = rtin.compute_errors(h, sea_level, coast_px)
        assert np.array_equal(ref, fast)
        for seuil in (0, 1, 20):
            for a, b in zip(rtin.extract_tree(ref, seuil), rtin.extract(ref, seuil)):
                assert np.array_equal(a, b)


def test_tolerance_de_cote():
    """coast_px : la règle terre / mer ne coupe que les triangles plus grands. Une côte
    plus grossière donne moins de triangles ; les îlots d'un pixel dans les coins
    (plus petits que la tolérance) peuvent alors disparaître sous la mer."""
    h = ilots_dans_les_coins(17)
    counts = [len(rtin.extract(rtin.compute_errors(h, 1.0, c), 20)[1]) for c in (1, 2, 4, 8, 16)]
    assert counts == sorted(counts, reverse=True)
    assert counts[0] > counts[-1]
    # Tolérance 1 pixel = règle d'origine (côte au pixel près).
    assert np.array_equal(rtin.compute_errors(h, 1.0), rtin.compute_errors(h, 1.0, 1))
