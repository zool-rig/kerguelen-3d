#!/usr/bin/env python3
"""Figures de la documentation → docs/img/<page>/.

Usage :
    python scripts/doc_figures.py              # toutes les figures
    python scripts/doc_figures.py mnt_relief   # seulement celles nommées
    python scripts/doc_figures.py --list

Chaque figure est une fonction enregistrée par @figure("page", "nom") ; elle lit les
données de data/processed et output/ (à construire avant) et renvoie une figure
matplotlib, enregistrée en JPG (cartes) ou PNG (schémas).
"""

import argparse
import io
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import matplotlib.patches  # noqa: E402,F401
import matplotlib.lines  # noqa: E402,F401
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from PIL import Image  # noqa: E402
from rasterio.warp import transform as warp_transform  # noqa: E402
from rasterio.windows import Window  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))   # rtin, tif_to_usd
PROC = ROOT / "data" / "processed"
IMG = ROOT / "docs" / "img"

TMERC = ("+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 "
         "+datum=WGS84 +units=m")
EXTENT = (-90000, -85000, 90000, 110000)  # -te : xmin ymin xmax ymax

# Lieux repères (x, y en mètres, projection locale ; names.csv)
PLACES = {
    "Mont Ross": (-444.7, -26866.8),
    "Calotte Cook": (-31676.4, 4021.8),
    "Péninsule Courbet": (51321.4, 14370.1),
    "Port-aux-Français": (52310.4, -222.7),
}

# Style : fond blanc, axes discrets, texte gris foncé
TEXT = "#333333"
MUTED = "#777777"
SEA = "#d5e3ec"
plt.rcParams.update({
    "font.size": 9,
    "axes.edgecolor": "#bbbbbb",
    "axes.labelcolor": MUTED,
    "axes.titlesize": 10,
    "axes.titlecolor": TEXT,
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "figure.dpi": 150,
    "savefig.dpi": 150,
})

# Teintes hypsométriques sobres : vert olive → brun → gris → blanc
HYPSO = LinearSegmentedColormap.from_list("hypso", [
    (0.00, "#8eaa78"), (0.15, "#b7b67f"), (0.35, "#b39a74"),
    (0.60, "#9a8f86"), (0.85, "#d9d6d2"), (1.00, "#ffffff"),
])
HMAX = 1700.0

FIGURES = {}


def figure(page, name, fmt="jpg"):
    def deco(fn):
        FIGURES[name] = (page, fmt, fn)
        return fn
    return deco


# --- outils ---------------------------------------------------------------

def read_dem(path, window=None, decimate=1):
    """MNT en float64, nodata → nan. window = (col0, row0, cols, rows)."""
    with rasterio.open(path) as src:
        win = Window(*window) if window else None
        w = window[2] if window else src.width
        h = window[3] if window else src.height
        shape = (h // decimate, w // decimate)
        a = src.read(1, window=win, out_shape=shape).astype(np.float64)
        if src.nodata is not None:
            a[a == src.nodata] = np.nan
    return a


def window_m(x, y, size_m, res):
    """Fenêtre (col0, row0, cols, rows) d'un carré de size_m centré en (x, y)."""
    n = int(round(size_m / res))
    col0 = int(round((x - EXTENT[0]) / res - n / 2))
    row0 = int(round((EXTENT[3] - y) / res - n / 2))
    return col0, row0, n, n


def hillshade(h, res_x, res_y=None, azimuth=315.0, altitude=40.0, z=1.0):
    """Ombrage 0–1, lumière du nord-ouest. Ligne 0 au nord."""
    res_y = res_y or res_x
    h = np.nan_to_num(h, nan=0.0)
    gy, gx = np.gradient(h * z)
    dzdx = gx / res_x
    dzdy = -gy / res_y            # y vers le nord
    az = np.radians(azimuth)
    alt = np.radians(altitude)
    lx, ly, lz = np.sin(az) * np.cos(alt), np.cos(az) * np.cos(alt), np.sin(alt)
    shade = (-dzdx * lx - dzdy * ly + lz) / np.sqrt(1 + dzdx**2 + dzdy**2)
    return np.clip(shade, 0, 1)


def shaded_relief(h, res_x, res_y=None, sea_level=1.0, z=1.0):
    """Image RGB : teintes d'altitude × ombrage, mer en aplat."""
    shade = hillshade(h, res_x, res_y, z=z)
    rgb = HYPSO(np.clip(np.nan_to_num(h) / HMAX, 0, 1))[..., :3]
    rgb = rgb * (0.35 + 0.75 * shade[..., None])
    sea = ~(h > sea_level)
    rgb[sea] = matplotlib.colors.to_rgb(SEA)
    return np.clip(rgb, 0, 1)


def km_extent(window, res):
    """extent matplotlib (km) d'une fenêtre de la grille locale."""
    col0, row0, cols, rows = window
    x0 = EXTENT[0] + col0 * res
    y1 = EXTENT[3] - row0 * res
    return [x0 / 1000, (x0 + cols * res) / 1000, (y1 - rows * res) / 1000, y1 / 1000]


def scalebar(ax, length_km, x, y, color=TEXT):
    """Barre d'échelle en coordonnées km du graphique, coin gauche en (x, y)."""
    ax.plot([x, x + length_km], [y, y], color=color, lw=2, solid_capstyle="butt")
    ax.text(x + length_km / 2, y, f"{length_km:g} km", ha="center", va="bottom",
            color=color, fontsize=8)


def bare(ax):
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(False)


def save(fig, path, fmt):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "webp":   # animation : (images PIL, durée d'une image en ms)
        frames, duration = fig
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=duration,
                       loop=0, quality=70, method=4)
        return path.stat().st_size
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor="white", bbox_inches="tight",
                pad_inches=0.08)
    plt.close(fig)
    buf.seek(0)
    im = Image.open(buf).convert("RGB")
    if fmt == "jpg":
        im.save(path, quality=85, optimize=True, progressive=True)
    else:
        im.quantize(256, method=Image.Quantize.MEDIANCUT).save(path, optimize=True)
    return path.stat().st_size


# --- page 01-mnt.md ----------------------------------------------------------

@figure("mnt", "mnt_projection")
def fig_mnt_projection():
    """Les 5 tuiles en degrés (pixels carrés en degrés) et la grille locale en mètres."""
    vrt = PROC / "kerguelen.vrt"
    dec = 6
    with rasterio.open(vrt) as src:
        lon0, lat1 = src.transform.c, src.transform.f
        lon1 = lon0 + src.width * src.transform.a
        lat0 = lat1 + src.height * src.transform.e
    h_deg = read_dem(vrt, decimate=dec)
    res_deg_m = 30.0 * dec        # ~ 1" × dec, pour l'ombrage seulement
    lat_c = np.radians(-49.35)
    relief_deg = shaded_relief(h_deg, res_deg_m * np.cos(lat_c), res_deg_m)

    h_loc = read_dem(PROC / "kerguelen_local_120.tif")
    relief_loc = shaded_relief(h_loc, 120)

    fig, (a, b) = plt.subplots(1, 2, figsize=(10, 4.6), layout="constrained",
                               width_ratios=[1.5, 1])
    # à gauche : degrés, un degré de longitude = un degré de latitude à l'écran
    a.imshow(relief_deg, extent=[lon0, lon1, lat0, lat1], interpolation="bilinear")
    a.set_aspect(1.0)
    tiles = ["S49 E068", "S49 E069", "S50 E068", "S50 E069", "S50 E070"]
    for t in tiles:
        lat = -int(t[1:3])
        lon = int(t[5:8])
        # le nom donne le coin sud-ouest : S49 E068 couvre 49°–48° S, 68°–69° E
        a.add_patch(plt.Rectangle((lon, lat), 1, 1, fill=False, ec="#c0392b",
                                  lw=1, ls="--"))
        a.text(lon + 0.03, lat + 0.97, t, va="top", fontsize=7, color="#c0392b")
    # emprise -te vue en degrés (rectangle en mètres → courbe)
    xs = np.r_[np.linspace(EXTENT[0], EXTENT[2], 50), np.full(50, EXTENT[2]),
               np.linspace(EXTENT[2], EXTENT[0], 50), np.full(50, EXTENT[0])]
    ys = np.r_[np.full(50, EXTENT[1]), np.linspace(EXTENT[1], EXTENT[3], 50),
               np.full(50, EXTENT[3]), np.linspace(EXTENT[3], EXTENT[1], 50)]
    lons, lats = warp_transform(TMERC, "EPSG:4326", xs, ys)
    a.plot(lons, lats, color=TEXT, lw=1.2)
    a.set_xlim(lon0, lon1)
    a.set_ylim(lat0 - 0.15, lat1)
    a.set_xticks([68, 69, 70, 71])
    a.set_xticklabels(["68° E", "69° E", "70° E", "71° E"])
    a.set_yticks([-50, -49, -48])
    a.set_yticklabels(["50° S", "49° S", "48° S"])
    a.set_title("Copernicus : 5 tuiles de 1° × 1°, pixels de 1″ (degrés)")
    a.text(0.99, 0.90, "1° de longitude ≈ 72 km, 1° de latitude ≈ 111 km :\n"
           "affichée en degrés, l'île est étirée d'est en ouest (× 1,5)",
           transform=a.transAxes, fontsize=7.5, color=TEXT, va="top", ha="right",
           bbox=dict(fc="white", ec="none", alpha=0.8, pad=2))

    # à droite : grille locale en mètres, graticule courbé par-dessus
    b.imshow(relief_loc, extent=[e / 1000 for e in
                                 (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])],
             interpolation="bilinear")
    for lon in (68.5, 69, 69.5, 70, 70.5):
        la = np.linspace(-50.2, -48.3, 60)
        x, y = warp_transform("EPSG:4326", TMERC, np.full_like(la, lon), la)
        b.plot(np.array(x) / 1000, np.array(y) / 1000, color=MUTED, lw=0.6)
    for lat in (-50, -49.5, -49, -48.5):
        lo = np.linspace(68, 71, 60)
        x, y = warp_transform("EPSG:4326", TMERC, lo, np.full_like(lo, lat))
        b.plot(np.array(x) / 1000, np.array(y) / 1000, color=MUTED, lw=0.6)
    b.plot(0, 0, "+", color="#c0392b", ms=9, mew=1.5)
    b.text(2, 2, "(0, 0)", color="#c0392b", fontsize=7.5)
    b.set_xlim(EXTENT[0] / 1000, EXTENT[2] / 1000)
    b.set_ylim(EXTENT[1] / 1000, EXTENT[3] / 1000)
    b.set_xlabel("x (km, vers l'est)")
    b.set_ylabel("y (km, vers le nord)")
    b.set_title("Projection locale : mètres, origine au centre")
    return fig


@figure("mnt", "mnt_relief")
def fig_mnt_relief():
    """L'île entière : relief ombré et teintes d'altitude, lieux repères."""
    res = 60
    h = read_dem(PROC / f"kerguelen_local_{res}.tif")
    rgb = shaded_relief(h, res)
    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]

    fig, ax = plt.subplots(figsize=(8, 8.2), layout="constrained")
    ax.imshow(rgb, extent=ext, interpolation="bilinear")
    for name, (x, y) in PLACES.items():
        ax.plot(x / 1000, y / 1000, "o", ms=4, mfc="white", mec=TEXT, mew=0.8)
        ax.annotate(name, (x / 1000, y / 1000), xytext=(6, 4),
                    textcoords="offset points", fontsize=8.5, color=TEXT,
                    bbox=dict(fc="white", ec="none", alpha=0.75, pad=1.5))
    scalebar(ax, 20, -80, -78)
    bare(ax)
    # légende des altitudes
    cax = ax.inset_axes([0.70, 0.05, 0.25, 0.018])
    cb = fig.colorbar(plt.cm.ScalarMappable(cmap=HYPSO,
                                            norm=plt.Normalize(0, HMAX)),
                      cax=cax, orientation="horizontal")
    cb.set_ticks([0, 500, 1000, 1500])
    cb.ax.tick_params(labelsize=7, length=2)
    cb.outline.set_visible(False)
    cax.set_title("altitude (m)", fontsize=7.5, color=TEXT, pad=3)
    return fig


@figure("mnt", "mnt_resolution")
def fig_mnt_resolution():
    """Le même carré de 9 km autour du mont Ross aux résolutions 30, 120 et 600 m."""
    x, y = PLACES["Mont Ross"]
    size = 9000
    fig, axs = plt.subplots(1, 3, figsize=(10, 3.7), layout="constrained")
    for ax, res in zip(axs, (30, 120, 600)):
        win = window_m(x, y, size, res)
        h = read_dem(PROC / f"kerguelen_local_{res}.tif", window=win)
        ax.imshow(shaded_relief(h, res), extent=km_extent(win, res),
                  interpolation="nearest")
        n = win[2]
        ax.set_title(f"{res} m : {n} × {n} pixels")
        bare(ax)
    ext = km_extent(window_m(x, y, size, 30), 30)
    scalebar(axs[0], 2, ext[0] + 0.4, ext[2] + 0.4, color="white")
    return fig


@figure("mnt", "mnt_lacs")
def fig_mnt_lacs():
    """Lacs aplanis par Copernicus : ombrage, pixels détectés, profil d'altitude."""
    x, y = 3000.0, -1000.0          # carré de 6 km le plus riche en lacs
    size = 6000
    res = 30
    win = window_m(x, y, size, res)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    with rasterio.open(PROC / "derived" / "lakes_raw.tif") as src:
        lakes = src.read(1, window=Window(*win)) == 1
    ext = km_extent(win, res)

    # profil : la ligne du carré qui traverse le plus de pixels de lac
    row = int(np.argmax(lakes.sum(axis=1)))
    prof = h[row]
    xs_km = ext[0] + (np.arange(h.shape[1]) + 0.5) * res / 1000
    y_km = ext[3] - (row + 0.5) * res / 1000

    fig = plt.figure(figsize=(10, 5.6), layout="constrained")
    gs = fig.add_gridspec(2, 2, height_ratios=[3, 1.3])
    a = fig.add_subplot(gs[0, 0])
    b = fig.add_subplot(gs[0, 1])
    c = fig.add_subplot(gs[1, :])

    rgb = shaded_relief(h, res)
    a.imshow(rgb, extent=ext, interpolation="nearest")
    a.set_title("MNT 30 m ombré : les lacs sont parfaitement plats")
    over = rgb.copy()
    over[lakes] = matplotlib.colors.to_rgb("#2f78c4")
    b.imshow(over, extent=ext, interpolation="nearest")
    b.set_title("pixels dont les 8 voisins ont la même altitude")
    for ax in (a, b):
        ax.axhline(y_km, color="#c0392b", lw=1, ls="--")
        bare(ax)
    scalebar(a, 1, ext[0] + 0.3, ext[2] + 0.3, color="white")

    c.plot(xs_km, prof, color=TEXT, lw=1)
    in_lake = lakes[row]
    c.fill_between(xs_km, prof.min() - 5, prof, where=in_lake, step="mid",
                   color="#2f78c4", alpha=0.35, lw=0)
    c.set_xlim(ext[0], ext[1])
    c.set_xlabel("x (km)")
    c.set_ylabel("altitude (m)")
    c.set_title("profil le long de la ligne rouge : paliers horizontaux sur les lacs",
                loc="left")
    for s in ("top", "right"):
        c.spines[s].set_visible(False)
    return fig


# --- page 02-maillage.md --------------------------------------------------

BLUE = "#257de0"
ORANGE = "#f47230"
LAND_FILL = "#e7e1d3"


def usd_mesh(path):
    """Points (x, y nord, altitude) et liste des faces d'un maillage terrain USD."""
    from pxr import Usd, UsdGeom
    stage = Usd.Stage.Open(str(path))
    mesh = UsdGeom.Mesh(stage.GetPrimAtPath("/Kerguelen/terrain"))
    p = np.asarray(mesh.GetPointsAttr().Get(), dtype=np.float64)
    counts = np.asarray(mesh.GetFaceVertexCountsAttr().Get())
    idx = np.asarray(mesh.GetFaceVertexIndicesAttr().Get())
    xyz = np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1)  # USD → (est, nord, haut)
    return xyz, counts, idx


def faces_in_box(xyz, counts, idx, box):
    """Polygones (listes de (x, y) en km) dont le premier sommet est dans box (m)."""
    x0, x1, y0, y1 = box
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    first = idx[starts]
    inside = ((xyz[first, 0] >= x0) & (xyz[first, 0] <= x1)
              & (xyz[first, 1] >= y0) & (xyz[first, 1] <= y1))
    polys = []
    for s, n in zip(starts[inside], counts[inside]):
        v = idx[s:s + n]
        polys.append(xyz[v, :2] / 1000)
    return polys


def synthetic_island(rows=7, cols=9):
    """Petit relief en dôme coupé par la mer, pour les schémas de côte."""
    j, i = np.mgrid[0:rows, 0:cols].astype(float)
    h = 9 - 0.55 * ((i - 3.2) ** 2 + 1.6 * (j - 3.0) ** 2) ** 0.9 + 1.5 * np.sin(i * 1.3)
    return h


@figure("maillage", "maillage_grille", fmt="png")
def fig_maillage_grille():
    """Schéma : pixels, sommets au centre, quads, UV bord à bord."""
    rows, cols = 4, 6
    rng = np.random.default_rng(3)
    h = (40 + 30 * np.add.outer(np.arange(rows), np.arange(cols)) / 6
         + rng.integers(0, 15, (rows, cols)))
    fig, ax = plt.subplots(figsize=(8.5, 5), layout="constrained")
    # pixels
    for j in range(rows):
        for i in range(cols):
            ax.add_patch(plt.Rectangle((i, rows - 1 - j), 1, 1, fc="#f4f1ea",
                                       ec="#c9c2b2", lw=0.8))
            ax.text(i + 0.5, rows - 1 - j + 0.22, f"{h[j, i]:.0f} m", ha="center",
                    fontsize=7.5, color=MUTED)
    # quads entre centres
    for j in range(rows - 1):
        for i in range(cols - 1):
            ax.add_patch(plt.Rectangle((i + 0.5, rows - 1 - j - 0.5), 1, 1,
                                       fill=False, ec=BLUE, lw=1.4))
    cj, ci = np.mgrid[0:rows, 0:cols]
    ax.plot(ci.ravel() + 0.5, rows - 1 - cj.ravel() + 0.5, "o", color=BLUE, ms=6,
            mec="white", mew=1)
    # un quad mis en avant
    ax.add_patch(plt.Rectangle((2.5, 1.5), 1, 1, fc=BLUE, alpha=0.18, ec="none"))
    ax.text(3.0, 2.0, "1 quad", ha="center", va="center", fontsize=8, color=BLUE)
    # emprise et UV
    ax.add_patch(plt.Rectangle((0, 0), cols, rows, fill=False, ec=TEXT, lw=1.6))
    ax.annotate("", (cols, -0.45), (0, -0.45),
                arrowprops=dict(arrowstyle="<->", color=TEXT, lw=1))
    ax.text(0, -0.65, "u = 0", ha="center", va="top", fontsize=8, color=TEXT)
    ax.text(cols, -0.65, "u = 1", ha="center", va="top", fontsize=8, color=TEXT)
    ax.text(0.6, -0.2, "premier sommet : u = 0,5 / cols", ha="left", va="center",
            fontsize=8, color=BLUE)
    ax.plot([0.5, 0.5], [-0.3, 0.5], color=BLUE, lw=0.8, ls=":")
    ax.annotate("", (cols + 0.45, rows), (cols + 0.45, 0),
                arrowprops=dict(arrowstyle="<->", color=TEXT, lw=1))
    ax.text(cols + 0.6, 0, "v = 0", va="center", fontsize=8, color=TEXT)
    ax.text(cols + 0.6, rows, "v = 1 (nord)", va="center", fontsize=8, color=TEXT)
    # légende
    ax.text(0, rows + 0.35, "pixel du MNT (une altitude)", fontsize=8.5,
            color="#9a9180")
    ax.plot(3.2, rows + 0.43, "o", color=BLUE, ms=6, mec="white", mew=1)
    ax.text(3.35, rows + 0.35, "sommet = centre du pixel", fontsize=8.5, color=BLUE)
    ax.set_xlim(-0.5, cols + 1.8)
    ax.set_ylim(-1.1, rows + 0.8)
    ax.set_aspect(1)
    bare(ax)
    return fig


def _coast_mesh(h, sea_level=1.0):
    """Maillage de tif_to_usd.build_mesh sur un petit tableau, en coordonnées pixel."""
    from rasterio.transform import Affine
    import tif_to_usd
    rows = h.shape[0]
    tr = Affine(1, 0, 0, 0, -1, rows)       # x = i + 0,5 ; y nord = rows − j − 0,5
    pts, counts, idx, _, _ = tif_to_usd.build_mesh(
        h, np.ones_like(h, bool), tr, sea_level, 1.0, 1)
    xy = np.stack([pts[:, 0], -pts[:, 2]], axis=1)
    starts = np.r_[0, np.cumsum(counts)[:-1]]
    return xy, [idx[s:s + n] for s, n in zip(starts, counts)], pts[:, 1]


@figure("maillage", "maillage_cote", fmt="png")
def fig_maillage_cote():
    """Schéma : côte en marches d'escalier, puis cellules découpées au niveau de la mer."""
    from matplotlib.collections import PolyCollection
    h = synthetic_island()
    rows, cols = h.shape
    cx, cy = np.meshgrid(np.arange(cols) + 0.5, rows - np.arange(rows) - 0.5)
    land = h > 1.0
    xy, faces, z = _coast_mesh(h)

    fig, axs = plt.subplots(1, 2, figsize=(10, 4.6), layout="constrained")
    for ax, cut in zip(axs, (False, True)):
        ax.add_patch(plt.Rectangle((0, 0), cols, rows, fc=SEA, ec="none"))
        if cut:
            polys = [xy[f] for f in faces]
            quads = [p for p, f in zip(polys, faces) if len(f) == 4
                     and np.all(z[f] > 1.0)]
            coast = [p for p, f in zip(polys, faces) if not (len(f) == 4
                     and np.all(z[f] > 1.0))]
        else:
            quads, coast = [], []
            for j in range(rows - 1):
                for i in range(cols - 1):
                    if land[j:j + 2, i:i + 2].all():
                        quads.append([(i + .5, rows - j - .5), (i + .5, rows - j - 1.5),
                                      (i + 1.5, rows - j - 1.5), (i + 1.5, rows - j - .5)])
        ax.add_collection(PolyCollection(quads, fc=LAND_FILL, ec=BLUE, lw=1.1))
        if coast:
            ax.add_collection(PolyCollection(coast, fc="#f3d9c6", ec=ORANGE, lw=1.1))
        ax.contour(cx, cy, h, levels=[1.0], colors=[TEXT], linewidths=1,
                   linestyles="--")
        ax.plot(cx[land], cy[land], "o", color=BLUE, ms=5, mec="white", mew=0.8)
        ax.plot(cx[~land], cy[~land], "o", color="#9fb6c6", ms=4, mec="white", mew=0.8)
        if cut:
            new = np.abs(z - 1.0) < 1e-6
            ax.plot(xy[new, 0], xy[new, 1], "o", color="#c0392b", ms=5, mec="white",
                    mew=0.8)
        ax.set_xlim(0, cols)
        ax.set_ylim(0, rows)
        ax.set_aspect(1)
        bare(ax)
    axs[0].set_title("Quads entiers seulement : la côte en marches d'escalier")
    axs[1].set_title("Cellules du littoral découpées au niveau de la mer")
    from matplotlib.lines import Line2D
    handles = [
        Line2D([], [], ls="", marker="o", color=BLUE, mec="white", label="sommet à terre"),
        Line2D([], [], ls="", marker="o", color="#9fb6c6", mec="white", label="sommet en mer"),
        Line2D([], [], ls="", marker="o", color="#c0392b", mec="white",
               label="sommet de côte (interpolé, partagé)"),
        Line2D([], [], color=TEXT, ls="--", lw=1, label="altitude = 1 m (vraie côte)"),
        plt.Rectangle((0, 0), 1, 1, fc="#f3d9c6", ec=ORANGE, label="polygone de côte"),
    ]
    fig.legend(handles=handles, loc="outside lower center", ncol=5, frameon=False,
               fontsize=8)
    return fig


LOD_ZONE = (-1500.0, -32500.0)      # côte au sud du mont Ross : relief et fjord


@figure("maillage", "maillage_lods")
def fig_maillage_lods():
    """Fil de fer des LOD 600, 120, 60 et 30 m sur le même carré de 2,4 km."""
    from matplotlib.collections import PolyCollection
    x, y = LOD_ZONE
    half = 1200
    box = (x - half, x + half, y - half, y + half)
    win = window_m(x, y, 2 * half, 30)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    relief = shaded_relief(h, 30)
    ext = km_extent(win, 30)
    out = ROOT / "output"
    fig, axs = plt.subplots(1, 4, figsize=(12, 3.5), layout="constrained")
    for ax, res in zip(axs, (600, 120, 60, 30)):
        xyz, counts, idx = usd_mesh(out / f"terrain_lod{res}.usdc")
        margin = res * 2
        polys = faces_in_box(xyz, counts, idx, (box[0] - margin, box[1] + margin,
                                                box[2] - margin, box[3] + margin))
        ax.imshow(relief, extent=ext, interpolation="bilinear")
        ax.add_collection(PolyCollection(polys, fc="none", ec="#1b3f6b",
                                         lw=0.7 if res >= 120 else 0.35))
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_title(f"LOD {res} m")
        bare(ax)
    scalebar(axs[3], 1, ext[1] - 1.15, ext[2] + 0.12)
    return fig


# --- page 03-rtin.md ------------------------------------------------------

RED = "#c0392b"


def _tri_xy(tri):
    """Sommets d'un rtin.Triangle en coordonnées de dessin (x = i, y = −j)."""
    return [(v.i, -v.j) for v in tri]


def _draw_tris(ax, tris, labels=None, fc="none", ec=BLUE, lw=1.2, fs=7):
    from matplotlib.patches import Polygon
    for k, t in enumerate(tris):
        ax.add_patch(Polygon(_tri_xy(t), closed=True, fc=fc, ec=ec, lw=lw))
        if labels is not None:
            cx = sum(v.i for v in t) / 3
            cy = -sum(v.j for v in t) / 3
            ax.text(cx, cy, labels[k], ha="center", va="center", fontsize=fs,
                    color=TEXT)


@figure("rtin", "rtin_decoupe", fmt="png")
def fig_rtin_decoupe():
    """Schéma : un triangle coupé au milieu de l'hypoténuse, puis les 5 niveaux d'une grille 5 × 5."""
    import rtin
    from matplotlib.patches import Polygon
    fig = plt.figure(figsize=(11, 4.6), layout="constrained")
    gs = fig.add_gridspec(2, 5, height_ratios=[1.25, 1])

    # en haut : un triangle et ses deux enfants
    ax = fig.add_subplot(gs[0, :])
    A, B, C = np.array([0, 0]), np.array([4, 4]), np.array([4, 0])
    M = (A + B) / 2
    ax.add_patch(Polygon([A, B, C], fc="#e8f0fb", ec=BLUE, lw=1.6))
    ax.plot(*zip(A, B), color=ORANGE, lw=2.5)
    for p, name, off in ((A, "a", (-0.25, -0.1)), (B, "b", (0.12, 0.08)),
                         (C, "c", (0.12, -0.25)), (M, "m", (-0.35, 0.12))):
        ax.plot(*p, "o", color=RED if name == "m" else BLUE, ms=6, mec="white")
        ax.text(p[0] + off[0], p[1] + off[1], name, fontsize=11, color=TEXT,
                style="italic")
    ax.add_patch(plt.Rectangle((3.65, 0), 0.35, 0.35, fill=False, ec=TEXT, lw=0.8))
    ax.text(1.7, 2.3, "hypoténuse ab", rotation=45, color=ORANGE, fontsize=9,
            ha="center", va="bottom")
    ax.text(4.25, 1.4, "c : angle droit", fontsize=9, color=TEXT)
    ax.annotate("", (7.2, 2), (5.8, 2), arrowprops=dict(arrowstyle="->", lw=1.5,
                                                         color=TEXT))
    ax.text(6.5, 2.25, "coupe en m", ha="center", fontsize=9, color=TEXT)
    off = np.array([8, 0])
    ax.add_patch(Polygon([C + off, A + off, M + off], fc="#e8f0fb", ec=BLUE, lw=1.6))
    ax.add_patch(Polygon([B + off, C + off, M + off], fc="#fdebd9", ec=BLUE, lw=1.6))
    for p, name, o in ((A, "a", (-0.25, -0.1)), (B, "b", (0.12, 0.08)),
                       (C, "c", (0.12, -0.25)), (M, "m", (-0.4, 0.1))):
        ax.text(*(p + off + o), name, fontsize=11, color=TEXT, style="italic")
    ax.text(*(np.array([2.9, 0.9]) + off), "(c, a, m)", fontsize=9, color=TEXT,
            ha="center")
    ax.text(*(np.array([3.4, 2.4]) + off), "(b, c, m)", fontsize=9, color=TEXT,
            ha="center")
    ax.text(13.2, 2.6, "Les deux enfants sont encore des triangles\n"
            "rectangles isocèles, deux fois plus petits ;\n"
            "m devient leur angle droit.\n\n"
            "On s'arrête quand le milieu de l'hypoténuse\n"
            "ne tombe plus sur un pixel.", fontsize=9, color=TEXT, va="top")
    ax.set_xlim(-0.6, 19)
    ax.set_ylim(-0.6, 4.5)
    ax.set_aspect(1)
    bare(ax)

    # en bas : tous les niveaux d'une grille 5 × 5, numéros du tas binaire
    n = 5
    for level in range(5):
        ax = fig.add_subplot(gs[1, level])
        ids = range(2 ** (level + 1), 2 ** (level + 2))
        tris = [rtin.decode(t, n) for t in ids]
        _draw_tris(ax, tris, labels=[str(t) for t in ids],
                   fs=8 if level < 3 else 6)
        jj, ii = np.mgrid[0:n, 0:n]
        ax.plot(ii.ravel(), -jj.ravel(), "o", color="#9aa7b4", ms=2.5)
        ax.set_title(f"niveau {level} : {len(tris)} triangles", fontsize=9)
        ax.set_xlim(-0.2, n - 0.8)
        ax.set_ylim(-(n - 0.8), 0.2)
        ax.set_aspect(1)
        bare(ax)
    return fig


@figure("rtin", "rtin_erreur", fmt="png")
def fig_rtin_erreur():
    """Schéma : erreur au milieu de l'hypoténuse (profil le long de ab)."""
    t = np.linspace(0, 1, 200)
    terrain = 40 + 30 * t + 38 * np.sin(np.pi * t) ** 3 + 6 * np.sin(9 * t)
    ha, hb = terrain[0], terrain[-1]
    hm = np.interp(0.5, t, terrain)
    fig, ax = plt.subplots(figsize=(7.5, 3.2), layout="constrained")
    ax.fill_between(t, 0, terrain, color="#ece6d8")
    ax.plot(t, terrain, color=TEXT, lw=1.4, label="relief du MNT")
    ax.plot([0, 1], [ha, hb], color=BLUE, lw=2, label="arête ab du triangle")
    ax.plot([0, 1], [ha, hb], "o", color=BLUE, ms=7, mec="white")
    ax.plot(0.5, hm, "o", color=RED, ms=7, mec="white")
    ax.plot(0.5, (ha + hb) / 2, "o", color=BLUE, ms=5, mfc="white")
    ax.annotate("", (0.5, hm), (0.5, (ha + hb) / 2),
                arrowprops=dict(arrowstyle="<->", color=RED, lw=1.3))
    ax.text(0.48, ((ha + hb) / 2 + hm) / 2,
            "erreur(m) = | h(m) − (h(a) + h(b)) / 2 |", color=RED, fontsize=9,
            va="center", ha="right")
    for x, s in ((0, "a"), (1, "b"), (0.5, "m")):
        ax.text(x, -6, s, ha="center", va="top", fontsize=11, style="italic",
                color=TEXT)
    ax.set_ylim(-14, 125)
    ax.set_xlim(-0.05, 1.05)
    ax.legend(loc="upper left", frameon=False, fontsize=8)
    bare(ax)
    return fig


@figure("rtin", "rtin_fissure", fmt="png")
def fig_rtin_fissure():
    """Schéma : deux triangles qui partagent une hypoténuse ; fissure si un seul est coupé."""
    from matplotlib.patches import Polygon
    A, B = np.array([0, 0]), np.array([4, 4])
    C1, C2 = np.array([4, 0]), np.array([0, 4])
    M = (A + B) / 2
    fig, axs = plt.subplots(1, 2, figsize=(10, 4.2), layout="constrained")
    for ax, both in zip(axs, (False, True)):
        ax.add_patch(Polygon([A, B, C1], fc="#e8f0fb", ec=BLUE, lw=1.5))
        ax.add_patch(Polygon([A, B, C2], fc="#fdebd9" if both else "#f6f6f6",
                             ec=BLUE, lw=1.5))
        ax.plot(*zip(C1, M), color=BLUE, lw=1.5)
        if both:
            ax.plot(*zip(C2, M), color=BLUE, lw=1.5)
        if not both:
            ax.add_patch(Polygon([A, M + np.array([-0.18, 0.18]), B], fc=RED,
                                 alpha=0.5, ec="none"))
        ax.plot(*M, "o", color=RED, ms=8, mec="white")
        ax.text(M[0] + 0.15, M[1] - 0.35, "m", fontsize=11, style="italic",
                color=RED)
        ax.text(3.0, 1.0, "T1", fontsize=10, color=TEXT, ha="center")
        ax.text(1.0, 3.0, "T2", fontsize=10, color=TEXT, ha="center")
        ax.set_xlim(-0.5, 4.5)
        ax.set_ylim(-0.5, 4.5)
        ax.set_aspect(1)
        bare(ax)
    axs[0].set_title("erreur propre à chaque triangle :\nT1 est coupé, T2 ne l'est pas")
    axs[0].text(2.0, -0.4, "T1 passe par h(m), T2 par la moyenne de a et b :\n"
                "une fente s'ouvre le long de ab (jonction en T)",
                ha="center", va="top", fontsize=8.5, color=RED)
    axs[1].set_title("erreur rangée au sommet m, partagée :\nles deux triangles sont coupés")
    axs[1].text(2.0, -0.4, "même sommet m des deux côtés : pas de fissure",
                ha="center", va="top", fontsize=8.5, color=TEXT)
    return fig


def _local_errors(h):
    """Erreur au milieu de chaque hypoténuse, sans remontée des enfants."""
    import rtin
    n = h.shape[0]
    k = rtin.check_size(n)
    err = np.zeros_like(h, dtype=np.float32)
    for tid in range(2, 2 ** (2 * k + 1)):
        t = rtin.decode(tid, n)
        if rtin.is_minimal(t):
            continue
        m = rtin.midpoint(t.a, t.b)
        e = abs(h[m.j, m.i] - (h[t.a.j, t.a.i] + h[t.b.j, t.b.i]) / 2)
        err[m.j, m.i] = max(err[m.j, m.i], e)
    return err


@figure("rtin", "rtin_passes", fmt="png")
def fig_rtin_passes():
    """Pic étroit sur un plateau : erreurs locales contre erreurs remontées (passe 1)."""
    import rtin
    from matplotlib.collections import PolyCollection
    n = 33
    jj, ii = np.mgrid[0:n, 0:n].astype(float)
    pj, pi = 11, 21
    h = (0.15 * ii + 60 * np.exp(-((ii - pi) ** 2 + (jj - pj) ** 2) / 2.5)).astype(np.float32)
    local = _local_errors(h)
    full = rtin.compute_errors(h)
    thr = 5.0
    fig, axs = plt.subplots(2, 2, figsize=(9, 8.6), layout="constrained")
    for col, (err, name) in enumerate(((local, "erreur locale seulement"),
                                       (full, "après la passe 1 (max avec les enfants)"))):
        ax = axs[0, col]
        ax.imshow(hillshade(h, 1, z=0.25), cmap="gray", vmin=-0.6, vmax=1.3,
                  extent=[-0.5, n - 0.5, -(n - 0.5), 0.5], interpolation="bicubic")
        nz = err > 0.05
        sc = ax.scatter(ii[nz], -jj[nz], c=err[nz], s=10 + 2.2 * np.sqrt(err[nz]) * 8,
                        cmap="Oranges", vmin=0, vmax=60, ec=TEXT, lw=0.3)
        ax.set_title(name)
        verts, tris = rtin.extract(err, thr)
        polys = [[(verts[v][1], -verts[v][0]) for v in t] for t in tris]
        ax2 = axs[1, col]
        ax2.imshow(hillshade(h, 1, z=0.25), cmap="gray", vmin=-0.6, vmax=1.3,
                   extent=[-0.5, n - 0.5, -(n - 0.5), 0.5], interpolation="bicubic")
        ax2.add_collection(PolyCollection(polys, fc="none", ec=BLUE, lw=0.8))
        ax2.set_title(f"passe 2, seuil {thr:g} m : {len(tris)} triangles")
        for a in (ax, ax2):
            a.plot(pi, -pj, "+", color=RED, ms=10, mew=1.5)
            a.set_xlim(-0.5, n - 0.5)
            a.set_ylim(-(n - 0.5), 0.5)
            bare(a)
    axs[1, 0].text(16, -31.5, "les grands triangles ne voient pas le pic :\n"
                   "leur milieu tombe sur le plateau",
                   ha="center", va="bottom", fontsize=8.5, color=RED,
                   bbox=dict(fc="white", ec="none", alpha=0.85))
    cb = fig.colorbar(sc, ax=axs[0, :], shrink=0.6, location="right")
    cb.set_label("erreur rangée au sommet (m)")
    cb.outline.set_visible(False)
    return fig


def _rtin_window(x, y, size, res=30):
    """Extrait size × size (2^k + 1) du MNT, nodata → 0."""
    win = window_m(x, y, size * res, res)
    win = (win[0], win[1], size, size)
    h = read_dem(PROC / f"kerguelen_local_{res}.tif", window=win)
    return np.nan_to_num(h, nan=0.0).astype(np.float32), win


def _mesh_land(h, verts, tris):
    """Altitude interpolée sur les triangles, à chaque pixel."""
    import matplotlib.tri as mtri
    tri = mtri.Triangulation(verts[:, 1].astype(float), verts[:, 0].astype(float), tris)
    n = h.shape[0]
    jj, ii = np.mgrid[0:n, 0:n]
    z = h[verts[:, 0], verts[:, 1]].astype(float)
    return np.asarray(mtri.LinearTriInterpolator(tri, z)(ii, jj).filled(0.0))


RTIN_COAST_ZONE = (68000.0, 20000.0)  # côte basse et plate de la péninsule Courbet


@figure("rtin", "rtin_mer")
def fig_rtin_mer():
    """Mer recouverte par les grands triangles : sans règle, règle au pixel, côte à 60 m."""
    import rtin
    from matplotlib.collections import PolyCollection
    size = 129
    h, win = _rtin_window(*RTIN_COAST_ZONE, size)
    real_land = h > 1.0
    ext = km_extent(win, 30)
    relief = shaded_relief(h, 30)
    cases = [("sans règle terre / mer", None, 1),
             ("règle terre / mer, côte au pixel", 1.0, 1),
             ("côte au pas de 60 m (défaut)", 1.0, 2)]
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.6), layout="constrained")
    px_km2 = 0.03 ** 2
    for ax, (name, sea, cpx) in zip(axs, cases):
        err = rtin.compute_errors(h, sea, cpx)
        verts, tris = rtin.extract(err, 20.0)
        mesh_land = _mesh_land(h, verts, tris) > 1.0
        img = relief.copy()
        img[mesh_land & ~real_land] = matplotlib.colors.to_rgb(RED)
        img[~mesh_land & real_land] = matplotlib.colors.to_rgb(ORANGE)
        ax.imshow(img, extent=ext, interpolation="nearest")
        # triangles qui touchent la terre seulement
        keep = real_land[verts[tris][:, :, 0], verts[tris][:, :, 1]].any(axis=1)
        x0, y1 = ext[0], ext[3]
        polys = [[(x0 + (verts[v][1] + 0.5) * 0.03, y1 - (verts[v][0] + 0.5) * 0.03)
                  for v in t] for t in tris[keep]]
        ax.add_collection(PolyCollection(polys, fc="none", ec="#1b3f6b", lw=0.4))
        sea_cov = (mesh_land & ~real_land).sum() * px_km2
        lost = (~mesh_land & real_land).sum() * px_km2
        ax.set_title(f"{name}\n{len(tris):_} triangles · mer couverte {sea_cov:.1f} km²"
                     .replace("_", " ").replace(".", ","), fontsize=9)
        bare(ax)
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(color=RED, label="mer recouverte par le maillage"),
                        Patch(color=ORANGE, label="terre perdue")],
               loc="outside lower center", ncol=2, frameon=False, fontsize=8.5)
    scalebar(axs[0], 1, ext[0] + 0.15, ext[2] + 0.15, color=TEXT)
    return fig


@figure("rtin", "rtin_seuils")
def fig_rtin_seuils():
    """RTIN du MNT 30 m autour du mont Ross aux seuils 5, 10, 20 et 50 m (côte 60 m)."""
    import rtin
    from matplotlib.collections import PolyCollection
    size = 257
    h, win = _rtin_window(*PLACES["Mont Ross"], size)
    ext = km_extent(win, 30)
    relief = shaded_relief(h, 30)
    land = h > 1.0
    err = rtin.compute_errors(h, 1.0, 2)
    fig, axs = plt.subplots(1, 4, figsize=(13, 3.9), layout="constrained")
    for ax, thr in zip(axs, (5, 10, 20, 50)):
        verts, tris = rtin.extract(err, float(thr))
        real = np.abs(_mesh_land(h, verts, tris) - h)[land].max()
        keep = land[verts[tris][:, :, 0], verts[tris][:, :, 1]].any(axis=1)
        polys = [[(ext[0] + (verts[v][1] + 0.5) * 0.03, ext[3] - (verts[v][0] + 0.5) * 0.03)
                  for v in t] for t in tris[keep]]
        ax.imshow(relief, extent=ext, interpolation="bilinear")
        ax.add_collection(PolyCollection(polys, fc="none", ec="#1b3f6b", lw=0.25))
        ax.set_title(f"seuil {thr} m : {len(tris):_} triangles\n"
                     f"({len(tris) / (2 * (size - 1) ** 2):.0%} de la grille) · "
                     f"erreur réelle max {real:.0f} m".replace("_", " ").replace("%", " %"),
                     fontsize=9)
        bare(ax)
    scalebar(axs[0], 2, ext[0] + 0.3, ext[2] + 0.3, color="white")
    return fig


RTIN_COMPARE_ZONE = (-1000.0, -29500.0)    # mont Ross et la côte sud


@figure("rtin", "rtin_adaptatif")
def fig_rtin_adaptatif():
    """Fil de fer : grille 120 m contre RTIN 30 m (seuil 20, côte 60) sur 10 km."""
    from matplotlib.collections import PolyCollection
    x, y = RTIN_COMPARE_ZONE
    half = 5000
    box = (x - half, x + half, y - half, y + half)
    win = window_m(x, y, 2 * half, 30)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    relief = shaded_relief(h, 30)
    ext = km_extent(win, 30)
    out = ROOT / "output"
    fig, axs = plt.subplots(1, 2, figsize=(11, 5.8), layout="constrained")
    for ax, (name, f) in zip(axs, (("grille 120 m", "terrain_lod120.usdc"),
                                   ("RTIN : MNT 30 m, seuil 20 m, côte 60 m",
                                    "terrain_lod30_rtin20_c60.usdc"))):
        xyz, counts, idx = usd_mesh(out / f)
        polys = faces_in_box(xyz, counts, idx, (box[0] - 300, box[1] + 300,
                                                box[2] - 300, box[3] + 300))
        nv = len({tuple(p) for poly in polys for p in np.round(poly, 4)})
        ax.imshow(relief, extent=ext, interpolation="bilinear")
        ax.add_collection(PolyCollection(polys, fc="none", ec="#1b3f6b", lw=0.3))
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_title(f"{name}\n~{nv:,} sommets sur ce carré".replace(",", " "))
        bare(ax)
    scalebar(axs[0], 2, ext[0] + 0.4, ext[2] + 0.4, color=TEXT)
    return fig


@figure("rtin", "rtin_gains", fmt="png")
def fig_rtin_gains():
    """Sommets en fonction du seuil (RTIN 120 et 30 m), et effet du pas de la côte."""
    seuils = [5, 10, 20, 50, 100]
    rtin120 = [333_755, 248_037, 160_343, 89_787, 71_040]
    rtin30 = [1_455_142, 774_580, 468_008, 334_561, 309_133]
    grids = {"grille 30 m": 8_132_094, "grille 60 m": 2_081_764,
             "grille 120 m": 541_938}
    coast = [30, 60, 120, 240, 480]
    coast_v = [468_008, 324_010, 261_606, 241_515, 237_339]
    coast_sea = [1.5, 45, 123, 237, 340]

    fig, axs = plt.subplots(1, 3, figsize=(12, 3.9), layout="constrained",
                            width_ratios=[1.5, 1, 1])
    ax = axs[0]
    for name, v in grids.items():
        ax.axhline(v, color="#bbbbbb", lw=1, ls="--")
        ax.text(170, v * 1.06, name, va="bottom", ha="right", fontsize=8, color=MUTED)
    ax.plot(seuils, rtin30, "o-", color=ORANGE, lw=2, ms=6, mec="white")
    ax.plot(seuils, rtin120, "o-", color=BLUE, lw=2, ms=6, mec="white")
    ax.text(5.2, rtin30[0] * 0.6, "RTIN du MNT 30 m", color=TEXT, fontsize=8.5)
    ax.text(5.2, 1.5e5, "RTIN du MNT 120 m", color=TEXT, fontsize=8.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks(seuils)
    ax.set_xticklabels([str(s) for s in seuils])
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_xlim(4.3, 180)
    ax.set_ylim(5e4, 1.2e7)
    ax.set_xlabel("seuil (m)")
    ax.set_ylabel("sommets (île entière)")
    ax.set_title("Sommets selon le seuil, côte au pixel", loc="left")

    for ax, values, label, fmt in ((axs[1], coast_v, "sommets", "{:,.0f}"),
                                   (axs[2], coast_sea, "mer couverte (km²)", "{:g}")):
        ax.plot(coast, values, "o-", color=ORANGE, lw=2, ms=6, mec="white")
        ax.plot([60], [values[1]], "o", color=ORANGE, ms=10, mec=TEXT, mew=1)
        ax.annotate("défaut", (60, values[1]), xytext=(8, 6),
                    textcoords="offset points", fontsize=8, color=TEXT)
        ax.set_xscale("log")
        ax.set_xticks(coast)
        ax.set_xticklabels([str(c) for c in coast])
        ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
        ax.set_xlabel("pas de la côte (m)")
        ax.set_title(f"RTIN 30 m, seuil 20 m : {label}", loc="left", fontsize=9)
    axs[1].set_ylim(0, 5e5)
    axs[1].yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(
        lambda v, _: f"{v / 1000:.0f} k"))
    axs[2].axhline(246, color="#bbbbbb", lw=1, ls="--")
    axs[2].text(30, 252, "grille 120 m", fontsize=8, color=MUTED, va="bottom")
    axs[2].axhline(103, color="#bbbbbb", lw=1, ls="--")
    axs[2].text(30, 109, "grille 60 m", fontsize=8, color=MUTED, va="bottom")
    for ax in axs:
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(axis="y", color="#eeeeee", lw=0.8)
        ax.set_axisbelow(True)
    return fig


# --- page 04-normal-map.md ------------------------------------------------

RAW_RENDERS = ROOT / "output" / "doc_renders"


def _compose(panels, title_size=10):
    """Rendus Blender bruts côte à côte, un titre sous chacun."""
    ims = [plt.imread(RAW_RENDERS / f"{name}.png") for name, _ in panels]
    h, w = ims[0].shape[:2]
    fig, axs = plt.subplots(1, len(panels), figsize=(4.4 * len(panels), 4.4 * h / w + 0.45),
                            layout="constrained")
    for ax, im, (_, label) in zip(axs, ims, panels):
        ax.imshow(im[..., :3])
        ax.set_title(label, fontsize=title_size)
        bare(ax)
    return fig


@figure("normal-map", "nm_lod600")
def fig_nm_lod600():
    """Rendus : LOD 600 sans normal map, avec, et le LOD 30 pour référence."""
    return _compose([("nm_lod600_sans", "maillage 600 m, sans normal map"),
                     ("nm_lod600_avec", "maillage 600 m, avec normal map"),
                     ("nm_lod30", "référence : maillage 30 m (8 M de sommets)")])


@figure("normal-map", "nm_rtin")
def fig_nm_rtin():
    """Rendus : grille 30 m, RTIN sans normal map, RTIN avec sa normal map (--mesh)."""
    return _compose([("nm_lod30", "grille 30 m"),
                     ("nm_rtin_sans", "RTIN lod30_rtin20_c60, sans normal map"),
                     ("nm_rtin_avec", "RTIN, avec sa normal map (--mesh)")])


@figure("normal-map", "nm_principe", fmt="png")
def fig_nm_principe():
    """Schéma en coupe : normale du MNT fin, normale du maillage, différence stockée."""
    x = np.linspace(0, 2400, 481)                   # pas de 5 m
    fine = (300 + 0.12 * x + 45 * np.sin(x / 260) + 14 * np.sin(x / 47)
            + 6 * np.sin(x / 19))
    xv = np.arange(0, 2401, 600.0)                  # sommets du maillage grossier
    hv = np.interp(xv, x, fine)
    coarse = np.interp(x, xv, hv)
    slope_v = np.gradient(hv, xv)                   # normale lissée par sommet
    ang_mesh = np.interp(x, xv, np.arctan(slope_v))
    ang_fine = np.arctan(np.gradient(fine, x))
    diff = ang_fine - ang_mesh                      # ce que stocke la normal map

    fig, (a, b) = plt.subplots(2, 1, figsize=(9, 5.4), layout="constrained",
                               height_ratios=[3, 1], sharex=True)
    a.fill_between(x, 200, fine, color="#ece6d8")
    a.plot(x, fine, color=TEXT, lw=1.2, label="MNT 30 m (le vrai relief)")
    a.plot(x, coarse, color=BLUE, lw=2, label="maillage 600 m")
    a.plot(xv, hv, "o", color=BLUE, ms=7, mec="white")
    a.legend(loc="upper left", frameon=False, fontsize=8.5)
    a.set_ylim(200, 720)
    a.set_xlim(-100, 2500)
    fig.canvas.draw()                       # échelles d'affichage connues
    sx, sy = np.abs(np.diag(a.transData.get_matrix())[:2])
    for xs in np.arange(150, 2400, 300.0):
        k = int(np.argmin(np.abs(x - xs)))
        for ang, col, y0 in ((ang_fine[k], TEXT, fine[k]), (ang_mesh[k], BLUE, coarse[k])):
            n = np.array([-np.tan(ang) * sy, sx])      # perpendiculaire à l'écran
            n = n / np.linalg.norm(n) * 60             # 60 pixels
            a.annotate("", (x[k] + n[0] / sx, y0 + n[1] / sy), (x[k], y0),
                       arrowprops=dict(arrowstyle="-|>", color=col, lw=1.2,
                                       mutation_scale=9))
    a.text(0.99, 0.04, "flèches noires : normale du MNT fin\n"
           "flèches bleues : normale du maillage (lissée, interpolée)",
           transform=a.transAxes, ha="right", fontsize=8, color=TEXT)
    a.set_ylabel("altitude (m)")
    a.set_title("En coupe : le maillage grossier ne suit pas le détail", loc="left")

    b.axhline(0, color="#bbbbbb", lw=0.8)
    b.fill_between(x, 0, np.degrees(diff), where=diff >= 0, color=ORANGE, alpha=0.6, lw=0)
    b.fill_between(x, 0, np.degrees(diff), where=diff < 0, color=BLUE, alpha=0.6, lw=0)
    b.set_ylabel("écart (°)")
    b.set_xlabel("distance (m)")
    b.set_title("Ce que stocke la normal map : l'écart entre les deux normales, "
                "dans le repère du maillage", loc="left", fontsize=9)
    for ax in (a, b):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    return fig


def _read_normal_png(path, win):
    """Fenêtre d'une normal map 16 bits (grille 30 m), en RGB 0–1."""
    import warnings
    warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
    with rasterio.open(path) as src:
        a = src.read(window=Window(*win)).astype(np.float64) / 65535.0
    return np.moveaxis(a, 0, -1)


@figure("normal-map", "nm_cartes")
def fig_nm_cartes():
    """La normal map elle-même sur le mont Ross : LOD 600, LOD 120, RTIN."""
    x, y = PLACES["Mont Ross"]
    win = window_m(x, y, 9000, 30)
    ext = km_extent(win, 30)
    out = ROOT / "output"
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.3), layout="constrained")
    for ax, (f, name) in zip(axs, (("kerguelen_normal_30_lod600.png", "pour le maillage 600 m"),
                                   ("kerguelen_normal_30_lod120.png", "pour le maillage 120 m"),
                                   ("kerguelen_normal_30_lod30_rtin20_c60.png",
                                    "pour le RTIN lod30_rtin20_c60"))):
        ax.imshow(_read_normal_png(out / f, win), extent=ext, interpolation="bilinear")
        ax.set_title(name)
        bare(ax)
    scalebar(axs[0], 2, ext[0] + 0.3, ext[2] + 0.3, color=TEXT)
    return fig


# --- page 05-textures.md --------------------------------------------------

TEX_ZONE = (-27000.0, 17000.0)      # nord-est de la calotte Cook : les 5 surfaces
TEX_SIZE = 12000
DERIVED = PROC / "derived"
# couleurs d'aperçu des classes (pas celles de l'albedo : distinctes et lisibles)
CLASS_COLORS = {"neige / glace": "#f4f6f8", "roche": "#6b6660", "éboulis": "#c7a46b",
                "végétation": "#6f9a4a", "lacs": "#2f78c4"}


def _png_window(path, win, band=None):
    """Fenêtre d'un PNG sur la grille 30 m (non géoréférencé), en 0–1."""
    import warnings
    warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
    with rasterio.open(path) as src:
        scale = 65535.0 if src.dtypes[0] == "uint16" else 255.0
        if band is None:
            a = src.read(window=Window(*win) if win else None)
        else:
            a = src.read(band, window=Window(*win) if win else None)[None]
    return np.moveaxis(a.astype(np.float64) / scale, 0, -1)


def _splat_classes(win=None, decimate=1):
    """Poids (neige, roche, éboulis, végétation, eau) : tableau (rows, cols, 5)."""
    s = _png_window(ROOT / "output" / "kerguelen_splat_30.png", win)
    w = _png_window(ROOT / "output" / "kerguelen_water_30.png", win)
    a = np.concatenate([s, w], axis=-1)
    return a[::decimate, ::decimate]


def _classes_rgb(weights):
    cols = np.array([matplotlib.colors.to_rgb(c) for c in CLASS_COLORS.values()])
    rgb = weights @ cols
    sea = weights.sum(axis=-1) < 0.5
    rgb[sea] = matplotlib.colors.to_rgb(SEA)
    return np.clip(rgb, 0, 1)


def _class_legend(fig, loc="outside lower center"):
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(fc=c, ec="#999999", lw=0.5, label=n)
                        for n, c in CLASS_COLORS.items()],
               loc=loc, ncol=5, frameon=False, fontsize=8.5)


@figure("textures", "tex_apercu")
def fig_tex_apercu():
    """L'île entière : classes de la splat map et albedo."""
    dec = 4
    weights = _splat_classes(decimate=dec)
    albedo = _png_window(ROOT / "output" / "kerguelen_albedo_30.png", None)[::dec, ::dec, :3]
    land = weights.sum(axis=-1) > 0.5
    albedo = albedo.copy()
    albedo[~land] = matplotlib.colors.to_rgb(SEA)
    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]
    fig, axs = plt.subplots(1, 2, figsize=(11, 6.2), layout="constrained")
    axs[0].imshow(_classes_rgb(weights), extent=ext, interpolation="bilinear")
    axs[0].set_title("splat map : part de chaque surface")
    axs[1].imshow(albedo, extent=ext, interpolation="bilinear")
    axs[1].set_title("albedo : la couleur qui en découle")
    x, y = TEX_ZONE
    h = TEX_SIZE / 2000
    for ax in axs:
        ax.add_patch(plt.Rectangle((x / 1000 - h, y / 1000 - h), 2 * h, 2 * h,
                                   fill=False, ec=RED, lw=1.2))
        bare(ax)
    scalebar(axs[0], 20, -80, -78)
    _class_legend(fig)
    return fig


@figure("textures", "tex_couches")
def fig_tex_couches():
    """Les couches dérivées du MNT sur un carré de 12 km."""
    win = window_m(*TEX_ZONE, TEX_SIZE, 30)
    ext = km_extent(win, 30)
    z = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    sea = ~(z > 1)

    def layer(name):
        a = read_dem(DERIVED / f"{name}.tif", window=win)
        a[sea] = np.nan
        return a

    panels = [
        ("altitude (m)", z, "Greys_r", 0, 900),
        ("pente (°)", layer("slope"), "Oranges", 0, 45),
        ("northness : versants au nord (+1, au soleil) / au sud (−1)",
         layer("northness"), "RdBu_r", -0.8, 0.8),
        ("TPI 300 m : crêtes (+) / creux (−), en m", layer("tpi_300"), "PuOr_r", -60, 60),
        ("eastness : versants à l'est (+1) / à l'ouest (−1, au vent)",
         layer("eastness"), "RdBu_r", -0.8, 0.8),
        ("lacs : 8 voisins à la même altitude", layer("lakes"), "Blues", 0, 1.3),
    ]
    fig, axs = plt.subplots(2, 3, figsize=(11, 8), layout="constrained")
    for ax, (title, a, cmap, lo, hi) in zip(axs.ravel(), panels):
        a = np.where(np.isnan(z), np.nan, a)
        cm = plt.get_cmap(cmap).copy()
        cm.set_bad(SEA)
        im = ax.imshow(np.ma.masked_invalid(np.where(sea, np.nan, a)), cmap=cm,
                       vmin=lo, vmax=hi, extent=ext, interpolation="bilinear")
        ax.set_title(title, fontsize=8.5)
        bare(ax)
        if "lacs" not in title:
            cb = fig.colorbar(im, ax=ax, shrink=0.75, pad=0.02)
            cb.ax.tick_params(labelsize=7)
            cb.outline.set_visible(False)
    scalebar(axs[0, 0], 2, ext[0] + 0.4, ext[2] + 0.4, color="white")
    return fig


@figure("textures", "tex_regle", fmt="png")
def fig_tex_regle():
    """Anatomie d'une règle : neige = smoothstep(altitude) × smoothstep(pente)."""
    import splat
    p = splat.PARAMS
    fig, axs = plt.subplots(1, 3, figsize=(11, 3.2), layout="constrained",
                            width_ratios=[1.2, 1, 0.25])
    z = np.linspace(300, 1100, 400)
    for north, col, name in ((-1, BLUE, "versant au sud (ombre)"),
                             (0, TEXT, "terrain plat"),
                             (1, ORANGE, "versant au nord (soleil)")):
        line = p["SNOW_LINE"] + 100 * north
        axs[0].plot(z, splat.smoothstep(line - 100, line + 100, z), color=col, lw=2,
                    label=name)
    axs[0].axvline(p["SNOW_LINE"], color="#bbbbbb", lw=0.8, ls="--")
    axs[0].text(p["SNOW_LINE"] + 8, 0.04, f"SNOW_LINE = {p['SNOW_LINE']} m",
                fontsize=8, color=MUTED)
    axs[0].set_xlabel("altitude (m), au centre de l'île (x = 0)")
    axs[0].set_title("facteur altitude : smoothstep(limite − 100, limite + 100, z)",
                     loc="left", fontsize=9)
    axs[0].legend(frameon=False, fontsize=8, loc="center right")
    sl = np.linspace(0, 70, 300)
    axs[1].plot(sl, splat.smoothstep(55, 40, sl), color=TEXT, lw=2)
    axs[1].set_xlabel("pente (°)")
    axs[1].set_title("facteur pente : smoothstep(55, 40, pente)", loc="left", fontsize=9)
    for ax in axs[:2]:
        ax.set_ylim(-0.05, 1.08)
        ax.set_yticks([0, 0.5, 1])
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.grid(axis="y", color="#eeeeee")
    axs[2].axis("off")
    axs[2].text(0, 0.5, "neige =\nfacteur altitude\n× facteur pente\n\n"
                "× = « ET »\nmax = « OU »", fontsize=9.5, color=TEXT, va="center")
    return fig


@figure("textures", "tex_canaux")
def fig_tex_canaux():
    """Les 4 canaux de la splat map, le masque d'eau et l'albedo sur un carré de 12 km."""
    win = window_m(*TEX_ZONE, TEX_SIZE, 30)
    ext = km_extent(win, 30)
    w = _splat_classes(win)
    albedo = _png_window(ROOT / "output" / "kerguelen_albedo_30.png", win)[..., :3].copy()
    land = w.sum(axis=-1) > 0.5
    albedo[~land] = matplotlib.colors.to_rgb(SEA)
    names = ["R : neige / glace", "G : roche", "B : éboulis, désert de froid",
             "A : végétation", "masque d'eau (lacs)"]
    fig, axs = plt.subplots(2, 3, figsize=(11, 7.6), layout="constrained")
    for k, (ax, name) in enumerate(zip(axs.ravel(), names)):
        img = np.repeat(w[..., k:k + 1], 3, axis=-1)
        img[~land] = matplotlib.colors.to_rgb(SEA)
        ax.imshow(img, extent=ext, interpolation="bilinear")
        ax.set_title(name, fontsize=9)
        bare(ax)
    axs[1, 2].imshow(albedo, extent=ext, interpolation="bilinear")
    axs[1, 2].set_title("albedo (splat map + palette)", fontsize=9)
    bare(axs[1, 2])
    scalebar(axs[0, 0], 2, ext[0] + 0.4, ext[2] + 0.4, color=TEXT)
    return fig


@figure("textures", "tex_stockage")
def fig_tex_stockage():
    """Comment la splat map est stockée : RGB brut, canal alpha, valeurs de 3 pixels."""
    win = window_m(*TEX_ZONE, TEX_SIZE, 30)
    ext = km_extent(win, 30)
    splat_png = _png_window(ROOT / "output" / "kerguelen_splat_30.png", win)
    water = _png_window(ROOT / "output" / "kerguelen_water_30.png", win)[..., 0]
    fig = plt.figure(figsize=(12, 4.4), layout="constrained")
    gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.15])
    a = fig.add_subplot(gs[0])
    a.imshow(splat_png[..., :3], extent=ext, interpolation="bilinear")
    a.set_title("canaux R, G, B tels quels\n(rouge = neige, vert = roche, bleu = éboulis)",
                fontsize=9)
    b = fig.add_subplot(gs[1])
    b.imshow(splat_png[..., 3], cmap="gray", vmin=0, vmax=1, extent=ext,
             interpolation="bilinear")
    b.set_title("canal A (alpha) = végétation\n(blanc = 255)", fontsize=9)
    for ax in (a, b):
        bare(ax)
    # trois pixels typiques : valeurs stockées, empilées jusqu'à 255
    rows, cols = splat_png.shape[:2]
    inner = np.zeros((rows, cols))
    inner[40:-40, 40:-40] = 1                # loin des bords, pour bien voir les repères
    ground = (1 - water) * inner
    mix = np.sort(splat_png, axis=-1)
    cand = {
        "versant\nvégétalisé": np.argmax(splat_png[..., 3] * ground
                                          * (splat_png[..., 3] < 0.97)),
        "mélange neige,\nroche, éboulis": np.argmax(mix[..., 1] * mix[..., 2] * ground),
        "bord de lac": np.argmin(np.abs(water - 0.5) + 2 * (1 - inner)
                                 + (splat_png.sum(-1) + water < 0.9)),
    }
    c = fig.add_subplot(gs[2])
    names = ["R neige", "G roche", "B éboulis", "A végétation", "eau (autre PNG)"]
    colors = list(CLASS_COLORS.values())
    for k, (label, flat) in enumerate(cand.items()):
        j, i = divmod(int(flat), cols)
        vals = np.r_[splat_png[j, i], water[j, i]] * 255
        left = 0
        for v, col in zip(vals, colors):
            if v >= 1:
                c.barh(k, v, left=left, color=col, ec="#888888", lw=0.5, height=0.6)
                if v >= 22:
                    c.text(left + v / 2, k, f"{v:.0f}", ha="center", va="center",
                           fontsize=8, color="white" if col in ("#6b6660", "#2f78c4",
                                                                 "#6f9a4a") else TEXT)
            left += v
        for ax in (a, b):
            ax.plot(ext[0] + (i + 0.5) * 0.03, ext[3] - (j + 0.5) * 0.03, "o", ms=7,
                    mfc="none", mec=RED, mew=1.5)
            ax.text(ext[0] + (i + 0.5) * 0.03 + 0.25, ext[3] - (j + 0.5) * 0.03,
                    str(k + 1), color=RED, fontsize=9, va="center")
    c.set_yticks(range(len(cand)))
    c.set_yticklabels([f"{k + 1}. {n}" for k, n in enumerate(cand)], fontsize=8.5)
    c.invert_yaxis()
    c.set_xlim(0, 255)
    c.set_xticks([0, 64, 128, 192, 255])
    c.set_xlabel("valeur stockée (0–255) : la somme fait toujours 255 sur terre")
    c.set_title("trois pixels de la zone", fontsize=9, loc="left")
    for s in ("top", "right", "left"):
        c.spines[s].set_visible(False)
    from matplotlib.patches import Patch
    c.legend(handles=[Patch(fc=col, ec="#888888", lw=0.5, label=n)
                      for n, col in zip(names, colors)],
             loc="upper center", bbox_to_anchor=(0.5, -0.28), ncol=3, frameon=False,
             fontsize=7.5)
    return fig


@figure("textures", "tex_glaciers")
def fig_tex_glaciers():
    """Règle de neige seule contre glaciers OSM : accord, manques, excès."""
    import splat
    stride = 2
    L = splat.load_layers(stride)
    land = L["land"] > 0
    snow = splat.splat_weights(L, ice=np.zeros_like(L["z"]))[0][0] >= 0.5
    glacier = L["glaciers"] > 0
    snow &= land
    glacier &= land
    px = (30 * stride) ** 2 / 1e6
    both, osm_only, rule_only = snow & glacier, glacier & ~snow, snow & ~glacier
    iou = both.sum() / max((snow | glacier).sum(), 1)
    img = shaded_relief(L["z"], 30 * stride)
    img = img * 0.55 + 0.45                       # relief pâli en fond
    for mask, col in ((both, "#2f78c4"), (osm_only, ORANGE), (rule_only, "#9b59b6")):
        img[mask] = matplotlib.colors.to_rgb(col)
    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 5.6), layout="constrained",
                               width_ratios=[1.25, 1])
    a.imshow(img, extent=ext, interpolation="nearest")
    a.set_xlim(-75, 15)
    a.set_ylim(-45, 40)
    bare(a)
    a.set_title(f"Règle de neige seule (SNOW_LINE {splat.PARAMS['SNOW_LINE']} m) "
                f"contre glaciers OSM · IoU {iou:.2f}".replace(".", ","), fontsize=9)
    from matplotlib.patches import Patch
    a.legend(handles=[
        Patch(color="#2f78c4", label=f"les deux : {both.sum() * px:.0f} km²"),
        Patch(color=ORANGE, label=f"glacier OSM, pas de neige : {osm_only.sum() * px:.0f} km²"),
        Patch(color="#9b59b6", label=f"neige, pas de glacier OSM : {rule_only.sum() * px:.0f} km²")],
        loc="lower left", fontsize=8, frameon=True, framealpha=0.9)
    # altitude des glaciers OSM : ils descendent sous la limite des neiges
    z = L["z"]
    bins = np.arange(0, 1500, 50)
    b.hist(z[glacier], bins=bins, color=ORANGE, histtype="step", lw=2, label="glaciers OSM")
    b.hist(z[snow], bins=bins, color="#9b59b6", histtype="step", lw=2,
           label="neige de la règle")
    b.axvline(splat.PARAMS["SNOW_LINE"], color=TEXT, lw=1, ls="--")
    b.text(splat.PARAMS["SNOW_LINE"] + 15, b.get_ylim()[1] * 0.92, "SNOW_LINE",
           fontsize=8, color=TEXT)
    b.set_xlabel("altitude (m)")
    b.set_ylabel("pixels de 60 m")
    b.set_title("Les langues glaciaires descendent bien plus bas que la neige",
                fontsize=9, loc="left")
    b.legend(frameon=False, fontsize=8)
    for s in ("top", "right"):
        b.spines[s].set_visible(False)
    return fig


@figure("textures", "tex_neige")
def fig_tex_neige():
    """Neige saisonnière selon SNOW_LINE : 700 m / 3 m par km (défaut) et 600 m / 4."""
    import splat
    stride = 4
    L = splat.load_layers(stride)
    land = L["land"] > 0
    rgb_relief = shaded_relief(L["z"], 30 * stride)
    ice = splat.ice_mask(L)
    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]
    fig, axs = plt.subplots(1, 2, figsize=(11, 6), layout="constrained")
    for ax, (line, per_km) in zip(axs, ((700, 3), (600, 4))):
        p = dict(splat.PARAMS, SNOW_LINE=line, SNOW_LINE_PER_KM=per_km)
        snow = splat.class_weights(L, p)[0] * land
        img = rgb_relief.copy()
        white = np.ones(3)
        img = img * (1 - snow[..., None]) + white * snow[..., None]
        img[ice > 0.5] = img[ice > 0.5] * 0.4 + np.array(matplotlib.colors.to_rgb("#9cc9e8")) * 0.6
        ax.imshow(img, extent=ext, interpolation="bilinear")
        area = (np.maximum(snow, ice) * land).sum() * (30 * stride) ** 2 / 1e6
        ax.set_title(f"SNOW_LINE = {line} m, {per_km} m par km vers l'est\n"
                     f"neige et glace : {area:.0f} km²".replace(".", ","), fontsize=9)
        bare(ax)
    from matplotlib.patches import Patch
    fig.legend(handles=[Patch(fc="white", ec="#999999", label="neige saisonnière (règle)"),
                        Patch(fc="#9cc9e8", label="glace permanente (glaciers OSM)")],
               loc="outside lower center", ncol=2, frameon=False, fontsize=8.5)
    return fig


def _udim_window(name, f, win, tw=6000, th=6500):
    """Fenêtre (col0, row0, cols, rows) de l'image UDIM ×f, assemblée sur ses tuiles
    (tuile 1001 + a + 10 b : a = colonne depuis l'ouest, b = rangée depuis le sud)."""
    c0, r0, cols, rows = win
    out = None
    for r in range(r0 // th, (r0 + rows - 1) // th + 1):
        for c in range(c0 // tw, (c0 + cols - 1) // tw + 1):
            x0, x1 = max(c0, c * tw), min(c0 + cols, (c + 1) * tw)
            y0, y1 = max(r0, r * th), min(r0 + rows, (r + 1) * th)
            tile = ROOT / "output" / "udim" / f"kerguelen_{name}_x{f}.{1001 + c + 10 * (f - 1 - r)}.png"
            part = _png_window(tile, (x0 - c * tw, y0 - r * th, x1 - x0, y1 - y0))
            if out is None:
                out = np.zeros((rows, cols, part.shape[-1]))
            out[y0 - r0:y1 - r0, x0 - c0:x1 - c0] = part
    return out


@figure("textures", "tex_udim")
def fig_tex_udim():
    """Albedo 30 m contre UDIM 7,5 m : lac, roche et neige (2 km)."""
    x, y = -25600.0, 12700.0              # lac, roche et neige au nord-est de la calotte Cook
    size = 2000
    win = window_m(x, y, size, 30)
    a30 = _png_window(ROOT / "output" / "kerguelen_albedo_30.png", win)[..., :3]
    a75 = _udim_window("albedo", 4, [v * 4 for v in win])[..., :3]
    ext = km_extent(win, 30)
    fig, axs = plt.subplots(1, 2, figsize=(10, 5.3), layout="constrained")
    for ax, img, name in ((axs[0], a30, "albedo 30 m (texels visibles)"),
                          (axs[1], a75, "UDIM 7,5 m : mêmes règles sur couches sur-échantillonnées")):
        ax.imshow(img, extent=ext, interpolation="nearest")
        ax.set_title(name, fontsize=9)
        bare(ax)
    scalebar(axs[0], 0.5, ext[0] + 0.08, ext[2] + 0.08, color="white")
    return fig


@figure("textures", "tex_modis")
def fig_tex_modis():
    """Végétation : verdure MODIS (PC1), notre part de végétation, score selon VEG_LINE."""
    import splat
    import calibrate_veg as cv
    stride, block = cv.STRIDE, cv.BLOCK
    L = splat.load_layers(stride)
    water = splat.water_mask(L)
    ice = splat.ice_mask(L)
    land = L["land"]
    w, _, _ = splat.splat_weights(L, splat.PARAMS, water, ice)
    with rasterio.open(DERIVED / "modis_pca.tif") as src:
        pc1 = src.read(1)[::stride, ::stride].astype(np.float32)
        nodata = src.nodata
    with rasterio.open(DERIVED / "modis_landscapes.tif") as src:
        cls = src.read(1)[::stride, ::stride]
    ground = land * (1 - water)
    valid = ((cls > 0) & (cls != 255) & (pc1 != nodata)).astype(np.float32)
    keep = ((cv.block_mean(land) >= cv.MIN_LAND) & (cv.block_mean(ground) >= 0.8)
            & (cv.block_mean(valid) == 1))
    pc1_b = cv.block_mean(np.where(pc1 != nodata, pc1, 0))
    veg_b = cv.block_mean(w[3]) / np.maximum(cv.block_mean(ground), 1e-6)
    rho = cv.spearman(veg_b[keep], pc1_b[keep])

    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]
    fig, axs = plt.subplots(1, 3, figsize=(13, 4.8), layout="constrained",
                            width_ratios=[1, 1, 1.05])
    land_b = cv.block_mean(land) > 0.5
    for ax, a, title, cmap in ((axs[0], np.where(keep, pc1_b, np.nan),
                                "MODIS : verdure moyenne (PC1 du NDVI)", "Greens"),
                               (axs[1], np.where(keep, veg_b, np.nan),
                                "nos règles : part de végétation", "Greens")):
        bg = np.where(land_b, 0.86, 1.0)
        ax.imshow(np.dstack([bg] * 3), extent=ext)
        lo, hi = np.nanpercentile(a, [2, 98])
        ax.imshow(a, cmap=cmap, vmin=lo, vmax=hi, extent=ext, interpolation="nearest")
        ax.set_title(title, fontsize=9)
        bare(ax)
    axs[0].text(0.02, 0.02, "gris : hors comparaison\n(glaciers, hautes terres, côte)",
                transform=axs[0].transAxes, fontsize=7.5, color=MUTED)
    # score selon VEG_LINE, pour trois valeurs de VEG_LINE_PER_KM (comme calibrate_veg.py)
    ground_b = cv.block_mean(ground)[keep]
    lines = np.arange(50, 351, 25)
    ax = axs[2]
    for per_km, col in ((0.0, "#9aa7b4"), (1.5, ORANGE), (3.0, BLUE)):
        scores = []
        for vl in lines:
            p = dict(splat.PARAMS, VEG_LINE=float(vl), VEG_LINE_PER_KM=per_km)
            wv, _, _ = splat.splat_weights(L, p, water, ice)
            scores.append(cv.spearman(cv.block_mean(wv[3])[keep] / ground_b, pc1_b[keep]))
        ax.plot(lines, scores, "o-", color=col, lw=2, ms=4, mec="white",
                label=f"{per_km:g} m par km vers l'est".replace(".", ","))
    best = splat.PARAMS["VEG_LINE"]
    ax.plot([best], [rho], "o", ms=11, mfc="none", mec=TEXT, mew=1.5)
    ax.annotate(f"retenu : {best} m, 1,5 m/km\nSpearman {rho:.3f}".replace(".", ","),
                (best, rho), xytext=(30, -70), textcoords="offset points",
                arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.8), fontsize=8,
                color=TEXT)
    ax.set_xlabel("VEG_LINE : limite de la végétation au centre (m)")
    ax.set_ylabel("accord avec MODIS (Spearman)")
    ax.set_title(f"Le score pour chaque réglage ({keep.sum():_} blocs de 240 m)"
                 .replace("_", " "), fontsize=9, loc="left")
    ax.legend(frameon=False, fontsize=8, loc="lower center")
    ax.grid(axis="y", color="#eeeeee")
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return fig


# --- page 06-osm.md -------------------------------------------------------

FAMILY_FR = {"Peaks": "sommets", "Lakes": "lacs", "Places": "lieux habités",
             "Rivers": "rivières", "Sea": "mer (baies, fjords…)", "Islands": "îles",
             "Coast": "côte (caps, plages…)", "Relief": "relief (cols, crêtes…)",
             "Glaciers": "glaciers", "Land": "milieux (prairies, tourbières)"}


def _names():
    import csv
    from names_to_usd import FAMILY_OF
    rows = list(csv.DictReader(open(PROC / "osm" / "names.csv", encoding="utf-8")))
    for r in rows:
        r["family"] = FAMILY_OF.get(r["kind"], "Other")
        r["x"], r["y"] = float(r["x"]), float(r["y"])
    x0, y0, x1, y1 = EXTENT
    return [r for r in rows if x0 <= r["x"] <= x1 and y0 <= r["y"] <= y1]


def _island_bg(dec=8):
    z = read_dem(PROC / "kerguelen_local_120.tif", decimate=dec // 4 if dec >= 4 else 1)
    img = np.ones(z.shape + (3,))
    img[z > 1] = matplotlib.colors.to_rgb("#dcd6c8")
    img[~(z > 1)] = matplotlib.colors.to_rgb("#eef3f6")
    return img


@figure("osm", "osm_familles")
def fig_osm_familles():
    """Les toponymes OSM, une carte par famille."""
    rows = _names()
    bg = _island_bg()
    ext = [e / 1000 for e in (EXTENT[0], EXTENT[2], EXTENT[1], EXTENT[3])]
    fams = sorted(FAMILY_FR, key=lambda f: -sum(r["family"] == f for r in rows))
    fig, axs = plt.subplots(2, 5, figsize=(13, 6.2), layout="constrained")
    for ax, fam in zip(axs.ravel(), fams):
        pts = np.array([(r["x"], r["y"]) for r in rows if r["family"] == fam]) / 1000
        ax.imshow(bg, extent=ext)
        ax.plot(pts[:, 0], pts[:, 1], "o", ms=2.6, color="#1b3f6b", mec="none")
        ax.set_title(f"{FAMILY_FR[fam]} : {len(pts)}", fontsize=9)
        ax.set_xlim(-75, 75)
        ax.set_ylim(-50, 80)
        bare(ax)
    return fig


NAMES_ZONE = (-11000.0, -19500.0)    # nord-ouest du mont Ross


@figure("osm", "osm_noms")
def fig_osm_noms():
    """Les noms sur le relief (sans les rivières), carré de 20 km au nord du mont Ross."""
    x, y = NAMES_ZONE
    size = 20000
    win = window_m(x, y, size, 30)
    ext = km_extent(win, 30)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    rows = [r for r in _names() if abs(r["x"] - x) < size / 2 - 300
            and abs(r["y"] - y) < size / 2 - 300 and r["family"] != "Rivers"]
    marker = {"Peaks": "^", "Lakes": "o", "Places": "s", "Rivers": "o", "Sea": "o",
              "Islands": "o", "Coast": "o", "Relief": "v", "Glaciers": "*", "Land": "o"}
    color = {"Peaks": TEXT, "Lakes": BLUE, "Rivers": BLUE, "Glaciers": "#5dade2",
             "Places": RED}
    fig, ax = plt.subplots(figsize=(9, 9), layout="constrained")
    ax.imshow(shaded_relief(h, 30), extent=ext, interpolation="bilinear")
    for r in rows:
        px, py = r["x"] / 1000, r["y"] / 1000
        c = color.get(r["family"], "#555555")
        ax.plot(px, py, marker[r["family"]], ms=6 if r["family"] != "Glaciers" else 9,
                color=c, mec="white", mew=0.8)
        ax.annotate(r["name"], (px, py), xytext=(4, 3), textcoords="offset points",
                    fontsize=7, color=TEXT, style="italic" if c == BLUE else "normal",
                    bbox=dict(fc="white", ec="none", alpha=0.6, pad=0.6))
    from matplotlib.lines import Line2D
    fig.legend(handles=[Line2D([], [], ls="", marker="^", color=TEXT, mec="white", label="sommet"),
                       Line2D([], [], ls="", marker="o", color=BLUE, mec="white", label="lac"),
                       Line2D([], [], ls="", marker="s", color=RED, mec="white",
                              label="lieu (cabane, site)"),
                       Line2D([], [], ls="", marker="*", color="#5dade2", mec="white", ms=9,
                              label="glacier"),
                       Line2D([], [], ls="", marker="v", color="#555555", mec="white",
                              label="relief"),
                       Line2D([], [], ls="", marker="o", color="#555555", mec="white",
                              label="autre")],
               loc="outside lower center", ncol=6, fontsize=8.5, frameon=False)
    scalebar(ax, 2, ext[0] + 0.5, ext[2] + 0.5, color=TEXT)
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    bare(ax)
    return fig


def _osm_peaks():
    import csv
    with open(PROC / "osm" / "names.csv", newline="", encoding="utf-8") as f:
        return {r["name"]: (float(r["x"]), float(r["y"])) for r in csv.DictReader(f)
                if r["kind"] in ("peak", "volcano")}


def _peak_panel(ax, center, size, names, radius, levels, old_radius=None, label_dx=None):
    """Relief, nœuds OSM, disque de recherche limité à la cellule de Voronoï de chacun,
    et maximum trouvé (même règle que names_to_usd.local_max)."""
    from matplotlib.colors import ListedColormap
    peaks = _osm_peaks()
    win = window_m(*center, size, 30)
    ext = km_extent(win, 30)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    n = h.shape[0]
    jj, ii = np.mgrid[0:n, 0:n]
    cx = (ext[0] + (ii + 0.5) * 0.03) * 1000      # m
    cy = (ext[3] - (jj + 0.5) * 0.03) * 1000
    ax.imshow(shaded_relief(h, 30), extent=ext, interpolation="bilinear")
    ax.contour(cx / 1000, cy / 1000, h, levels=levels, colors="#555555", linewidths=0.4)
    others = np.array([p for p in peaks.values()])
    # limites des cellules de Voronoï : d(a) = d(b) entre les deux sommets OSM les plus
    # proches de chaque pixel (niveau 0 de d(a) − d(b), là où a et b sont ces deux-là)
    near = others[np.hypot(others[:, 0] - center[0], others[:, 1] - center[1]) < 2 * size]
    dist = np.array([np.hypot(cx - ox, cy - oy) for ox, oy in near])
    order = np.argsort(dist, axis=0)
    first, second = order[0], order[1]
    for a, b in {tuple(sorted(p)) for p in zip(first.ravel(), second.ravel())}:
        pair = ((first == a) & (second == b)) | ((first == b) & (second == a))
        field = np.ma.masked_where(~pair, dist[a] - dist[b])
        ax.contour(cx / 1000, cy / 1000, field, levels=[0], colors="white", linewidths=1.6)
    for k, name in enumerate(names):
        x, y = peaks[name]
        d2 = (cx - x) ** 2 + (cy - y) ** 2
        disk = d2 <= radius ** 2
        cell = disk.copy()
        for ox, oy in others:
            if (ox, oy) != (x, y) and np.hypot(ox - x, oy - y) < 2 * radius:
                cell &= d2 <= (cx - ox) ** 2 + (cy - oy) ** 2
        ax.add_patch(plt.Circle((x / 1000, y / 1000), radius / 1000, fill=False, ec=RED,
                                lw=1.2, ls="--"))
        if old_radius:
            ax.add_patch(plt.Circle((x / 1000, y / 1000), old_radius / 1000, fill=False,
                                    ec=MUTED, lw=1, ls=":"))
        m = np.argmax(np.where(cell, h, -np.inf))
        mj, mi = divmod(int(m), n)
        ax.plot(x / 1000, y / 1000, "o", color=RED, ms=6, mec="white")
        ax.plot(cx[mj, mi] / 1000, cy[mj, mi] / 1000, "^", color=TEXT, ms=8, mec="white")
        dx, dy = (label_dx or {}).get(name, (8, 6))
        ax.annotate(f"{name}\nnœud {h[n // 2, n // 2] if len(names) == 1 else _h_at(h, ext, x, y):.0f} m"
                    f" → posé à {h[mj, mi]:.0f} m",
                    (x / 1000, y / 1000), xytext=(dx, dy), textcoords="offset points",
                    fontsize=8, color=TEXT, bbox=dict(fc="white", ec="none", alpha=0.85),
                    arrowprops=dict(arrowstyle="-", color=TEXT, lw=0.7, shrinkA=0,
                                    shrinkB=4) if label_dx else None)
    scalebar(ax, 0.2 if size < 1500 else 0.5, ext[0] + 0.06, ext[2] + 0.06, color=TEXT)
    bare(ax)
    return h, ext


def _h_at(h, ext, x, y):
    i = int((x / 1000 - ext[0]) / 0.03)
    j = int((ext[3] - y / 1000) / 0.03)
    return h[j, i]


@figure("osm", "osm_sommet")
def fig_osm_sommet():
    """Altitude d'un sommet : maximum du MNT dans 300 m, limité à la cellule de Voronoï."""
    fig, axs = plt.subplots(1, 2, figsize=(11, 5.6), layout="constrained")
    ross = PLACES["Mont Ross"]
    _peak_panel(axs[0], ross, 1500, ["Mont Ross"], 300, np.arange(1000, 1700, 50),
                old_radius=200, label_dx={"Mont Ross": (40, 40)})
    axs[0].set_title("mont Ross : le sommet du MNT est à 278 m du nœud\n"
                     "(rouge : rayon de 300 m ; pointillé gris : ancien rayon de 200 m)",
                     fontsize=9)
    peaks = _osm_peaks()
    trio = ["Mont Magnétique-Nord", "Mont Magnétique-Sud", "Mont de la Station"]
    c = np.mean([peaks[t] for t in trio], axis=0)
    _peak_panel(axs[1], tuple(c), 1200, trio, 300, np.arange(0, 120, 10),
                label_dx={"Mont Magnétique-Nord": (-150, 60), "Mont Magnétique-Sud": (30, -45),
                          "Mont de la Station": (-40, 60)})
    axs[1].set_title("trois buttes voisines : chacune ne cherche que dans sa cellule\n"
                     "(trait blanc : limites des cellules de Voronoï)", fontsize=9)
    return fig


@figure("osm", "osm_lacs")
def fig_osm_lacs():
    """Lacs détectés dans le MNT contre eau douce OSM, sur un carré de 12 km."""
    x, y = 3000.0, -1000.0
    win = window_m(x, y, 12000, 30)
    ext = km_extent(win, 30)
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    dem = read_dem(DERIVED / "lakes.tif", window=win) == 1
    osm = read_dem(DERIVED / "osm_lakes.tif", window=win) == 1
    land = h > 1
    dem &= land
    osm &= land
    img = shaded_relief(h, 30) * 0.5 + 0.5
    for mask, col in ((dem & osm, "#2f78c4"), (osm & ~dem, ORANGE), (dem & ~osm, "#9b59b6")):
        img[mask] = matplotlib.colors.to_rgb(col)
    px = 0.03 ** 2
    fig, ax = plt.subplots(figsize=(8, 8), layout="constrained")
    ax.imshow(img, extent=ext, interpolation="nearest")
    from matplotlib.patches import Patch
    ax.legend(handles=[
        Patch(color="#2f78c4", label=f"les deux : {(dem & osm).sum() * px:.1f} km²"),
        Patch(color=ORANGE, label=f"OSM seulement : {(osm & ~dem).sum() * px:.1f} km²"),
        Patch(color="#9b59b6", label=f"MNT seulement : {(dem & ~osm).sum() * px:.1f} km²")],
        loc="lower left", fontsize=8.5, framealpha=0.9)
    scalebar(ax, 2, ext[1] - 2.5, ext[2] + 0.4, color=TEXT)
    bare(ax)
    return fig


# --- page 07-usd.md -------------------------------------------------------

STORM_VIEW = dict(target=(-1000.0, -28000.0, 700.0), elevation=30.0, distance=14000.0)


def storm_render(name, lod, textures, width=900, view=STORM_VIEW):
    """Rendu Storm (usdrecord) de kerguelen.usda avec une sélection de variants.

    Un calque temporaire sous-calque la racine, change les sélections, désactive les
    noms et ajoute une caméra au sud, un soleil du nord-ouest et une lumière d'appoint.
    Storm (usdrecord 25.8) veut des intensités ~10⁴ fois plus fortes que prévu, et
    ses ombres font des taches sur un terrain de cette taille : ombres coupées.
    Un DomeLight sans texture n'éclaire rien, d'où la seconde lumière directionnelle."""
    import subprocess
    import tempfile
    x, y, z = view["target"]
    el = np.radians(view["elevation"])
    d = view["distance"]
    cam = (x, z + d * np.sin(el), -y + d * np.cos(el))     # USD : (est, haut, −nord)
    out = RAW_RENDERS / f"{name}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    layer = f"""#usda 1.0
(
    defaultPrim = "Kerguelen"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@{(ROOT / 'output' / 'kerguelen.usda').as_posix()}@]
)

over "Kerguelen" (
    variants = {{
        string lod = "{lod}"
        string textures = "{textures}"
    }}
)
{{
    over "Names" (active = false) {{}}
}}

def Camera "Cam"
{{
    float focalLength = 35
    float2 clippingRange = (10, 200000)
    double3 xformOp:translate = ({cam[0]}, {cam[1]}, {cam[2]})
    float3 xformOp:rotateXYZ = ({-view['elevation']}, 0, 0)
    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:rotateXYZ"]
}}

def DistantLight "Sun"
{{
    float inputs:intensity = 22000
    bool inputs:shadow:enable = false
    float3 xformOp:rotateXYZ = (-40, -135, 0)
    uniform token[] xformOpOrder = ["xformOp:rotateXYZ"]
}}

def DistantLight "Fill"
{{
    float inputs:intensity = 7000
    bool inputs:shadow:enable = false
    color3f inputs:color = (0.75, 0.85, 1.0)
    float3 xformOp:rotateXYZ = (-60, 45, 0)
    uniform token[] xformOpOrder = ["xformOp:rotateXYZ"]
}}
"""
    with tempfile.NamedTemporaryFile("w", suffix=".usda", delete=False) as f:
        f.write(layer)
    import os
    # OpenUSD complet (usdrecord n'est pas dans usd-core) : USD_ROOT, défaut ~/usd_root
    usd = os.environ.get("USD_ROOT", "~/usd_root")
    cmd = (f"source {usd}/scripts/set_usd_env.sh >/dev/null && "
           f"python3.12 {usd}/bin/usdrecord --disableCameraLight --camera /Cam "
           f"--imageWidth {width} {f.name} {out}")
    subprocess.run(["bash", "-c", cmd], check=True, capture_output=True)
    Path(f.name).unlink()
    return out


@figure("usd", "usd_variants")
def fig_usd_variants():
    """Rendus Storm du même fichier avec quatre sélections de variants."""
    panels = [("600", "tex30m", "lod = lod600, textures = tex30m"),
              ("120", "tex30m", "lod = lod120, textures = tex30m"),
              ("30_rtin20_c60", "tex30m", "lod = lod30_rtin20_c60, textures = tex30m"),
              ("30_rtin20_c60", "tex10m", "lod = lod30_rtin20_c60, textures = tex10m")]
    ims = []
    for lod, tex, _ in panels:
        path = storm_render(f"storm_lod{lod}_{tex}", f"lod{lod}", tex)
        ims.append(plt.imread(path))
    h, w = ims[0].shape[:2]
    fig, axs = plt.subplots(2, 2, figsize=(11, 11 * h / w + 0.7), layout="constrained")
    for ax, im, (_, _, label) in zip(axs.ravel(), ims, panels):
        ax.imshow(im[..., :3])
        ax.set_title(label, fontsize=9, family="monospace")
        bare(ax)
    return fig


def _box(ax, x, y, w, h, text, fc="#ffffff", ec="#888888", fs=8.5, mono=True, bold=False):
    from matplotlib.patches import FancyBboxPatch
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=fc, ec=ec, lw=1))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs,
            family="monospace" if mono else None, weight="bold" if bold else None,
            color=TEXT)


def _arrow(ax, p0, p1, color=MUTED, text=None, style="-|>", ls="-"):
    ax.annotate("", p1, p0, arrowprops=dict(arrowstyle=style, color=color, lw=1.2, ls=ls,
                                            shrinkA=2, shrinkB=2))
    if text:
        ax.text((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 + 0.12, text, ha="center",
                fontsize=7.5, color=color, style="italic")


@figure("usd", "usd_fichiers", fmt="png")
def fig_usd_fichiers():
    """Schéma : la racine kerguelen.usda et les fichiers qu'elle assemble."""
    fig, ax = plt.subplots(figsize=(11, 5.6), layout="constrained")
    VAR_LOD, VAR_TEX, COMMON = "#e8f0fb", "#fdebd9", "#f2f2f2"
    # racine
    _box(ax, 3.6, 2.2, 3.4, 2.6, "", fc="#fafafa", ec=TEXT)
    ax.text(5.3, 4.55, "kerguelen.usda", ha="center", fontsize=10, weight="bold",
            family="monospace", color=TEXT)
    _box(ax, 3.8, 3.75, 3.0, 0.55, "/Kerguelen  (defaultPrim)", fc=COMMON)
    _box(ax, 3.8, 3.05, 1.45, 0.55, "variantSet\nlod", fc=VAR_LOD, fs=8)
    _box(ax, 5.35, 3.05, 1.45, 0.55, "variantSet\ntextures", fc=VAR_TEX, fs=8)
    _box(ax, 3.8, 2.35, 0.95, 0.55, "Terrain", fc=COMMON, fs=8)
    _box(ax, 4.82, 2.35, 0.95, 0.55, "Names", fc=COMMON, fs=8)
    _box(ax, 5.85, 2.35, 0.95, 0.55, "Looks", fc=COMMON, fs=8)
    # payloads
    lods = ["terrain_lod30.usdc", "terrain_lod60.usdc", "terrain_lod120.usdc",
            "terrain_lod600.usdc", "terrain_lod30_rtin20_c60.usdc"]
    for k, f in enumerate(lods):
        yk = 4.6 - k * 0.62
        _box(ax, 0.0, yk, 2.7, 0.5, f, fc=VAR_LOD, fs=7.5)
        _arrow(ax, (3.8, 2.62), (2.7, yk + 0.25), color=BLUE)
    ax.text(1.35, 5.25, "payloads (un seul chargé)", ha="center", fontsize=8.5, color=BLUE)
    # textures et normal map, lues par le matériau
    tex = [("kerguelen_albedo_30.png", VAR_TEX, ORANGE),
           ("kerguelen_water_30.png", VAR_TEX, ORANGE),
           ("udim/kerguelen_{albedo,water}_x3.<UDIM>.png", VAR_TEX, ORANGE),
           ("udim/kerguelen_{albedo,water}_x4.<UDIM>.png", VAR_TEX, ORANGE),
           ("kerguelen_normal_30_lodN.png", VAR_LOD, BLUE)]
    for k, (f, fc, col) in enumerate(tex):
        yk = 4.6 - k * 0.62 - (0.2 if k == 4 else 0)
        _box(ax, 7.9, yk, 3.1, 0.5, f, fc=fc, fs=7.5)
        _arrow(ax, (6.8, 2.62), (7.9, yk + 0.25), color=col)
    ax.text(9.45, 5.25, "textures du matériau", ha="center", fontsize=8.5, color=TEXT)
    # noms
    _box(ax, 3.75, 0.85, 3.1, 0.5, "kerguelen_names.usda", fc=COMMON, fs=7.5)
    _arrow(ax, (5.3, 2.35), (5.3, 1.35), color=TEXT)
    ax.text(5.4, 1.8, "référence", fontsize=8, style="italic", color=TEXT)
    ax.text(5.3, 0.25, "bleu : choisi par le variant lod · orange : par le variant "
            "textures · gris : commun", ha="center", fontsize=8, color=MUTED)
    ax.set_xlim(-0.2, 11.2)
    ax.set_ylim(0, 5.5)
    ax.axis("off")
    return fig


@figure("usd", "usd_materiau", fmt="png")
def fig_usd_materiau():
    """Schéma : le réseau UsdPreviewSurface du terrain."""
    fig, ax = plt.subplots(figsize=(11, 4.6), layout="constrained")
    COMMON, VAR_LOD, VAR_TEX = "#f2f2f2", "#e8f0fb", "#fdebd9"
    _box(ax, 0.0, 2.6, 2.2, 0.75, "StReader\nprimvar st", fc=COMMON)
    _box(ax, 0.0, 0.9, 2.2, 0.75, "UdimSt\nprimvar st_x3 / st_x4", fc=VAR_TEX, fs=8)
    _box(ax, 3.4, 3.4, 2.6, 0.75, "Albedo\nUsdUVTexture, sRGB", fc=VAR_TEX, fs=8)
    _box(ax, 3.4, 2.2, 2.6, 0.95, "Water\nUsdUVTexture, raw\nscale −0,85 · bias 0,9",
         fc=VAR_TEX, fs=8)
    _box(ax, 3.4, 0.7, 2.6, 0.95, "Normal\nUsdUVTexture, raw\nscale 2 · bias −1",
         fc=VAR_LOD, fs=8)
    _box(ax, 7.6, 1.2, 2.8, 2.6, "", fc="#fafafa", ec=TEXT)
    ax.text(9.0, 3.5, "Surface", ha="center", fontsize=9.5, weight="bold", color=TEXT)
    ax.text(9.0, 3.2, "UsdPreviewSurface", ha="center", fontsize=8, family="monospace",
            color=MUTED)
    for yy, port in ((2.75, "diffuseColor"), (2.2, "roughness"), (1.65, "normal")):
        ax.text(7.75, yy, "● " + port, fontsize=8, family="monospace", color=TEXT,
                va="center")
    ax.text(7.75, 1.35, "  metallic = 0", fontsize=8, family="monospace", color=MUTED,
            va="center")
    _arrow(ax, (2.2, 2.98), (3.4, 3.7), text="st")
    _arrow(ax, (2.2, 2.98), (3.4, 2.7))
    _arrow(ax, (2.2, 2.98), (3.4, 1.2))
    _arrow(ax, (2.2, 1.28), (3.4, 3.55), color=ORANGE, ls="--")
    ax.text(2.55, 1.9, "UDIM : remplace st\npour Albedo et Water", fontsize=7.5,
            color=ORANGE, style="italic")
    _arrow(ax, (6.0, 3.77), (7.7, 2.75), text="rgb")
    _arrow(ax, (6.0, 2.67), (7.7, 2.2), text="r")
    _arrow(ax, (6.0, 1.17), (7.7, 1.65), text="rgb")
    ax.text(10.6, 2.2, "rugosité :\nterre 0,9\nlac 0,05", fontsize=8, color=TEXT,
            va="center")
    ax.text(5.2, 0.2, "gris : commun · bleu : ajouté par le variant lod · orange : par "
            "le variant textures (fichiers, UDIM)", ha="center", fontsize=8, color=MUTED)
    ax.set_xlim(-0.2, 11.6)
    ax.set_ylim(0, 4.4)
    ax.axis("off")
    return fig


# --- programme ------------------------------------------------------------

# --- index (docs/README.md) -----------------------------------------------

@figure("index", "pipeline", fmt="png")
def fig_pipeline():
    """Schéma : des sources aux logiciels, chaque bloc avec sa page de documentation."""
    fig, ax = plt.subplots(figsize=(12, 6.2), layout="constrained")
    SRC, STEP, USD_C, DCC = "#f2f2f2", "#ffffff", "#e8f0fb", "#fdebd9"
    W, H = 2.25, 0.8
    boxes = {
        "cop": (0.0, 5.4, "Copernicus GLO-30\nMNT 30 m, degrés", SRC),
        "osm": (0.0, 3.0, "OpenStreetMap\nnoms, glaciers, eau", SRC),
        "modis": (0.0, 0.8, "MODIS NDVI\npaysages de végétation", SRC),
        "mnt": (2.85, 5.4, "01 MNT\ngdalwarp → grilles 30…600 m", STEP),
        "osmi": (2.85, 3.0, "06 OSM\nimport_osm.sh", STEP),
        "mesh": (5.7, 6.1, "02 · 03 maillages\ntif_to_usd.py (grille, RTIN)", STEP),
        "nm": (5.7, 4.75, "04 normal maps\ndem_to_normalmap.py", STEP),
        "names": (5.7, 3.4, "06 noms\nnames_to_usd.py", STEP),
        "tex": (5.7, 2.05, "05 textures\nsplat.py, albedo, UDIM", STEP),
        "calib": (2.85, 0.8, "05 calibrage\ncalibrate_veg.py", STEP),
        "usd": (8.55, 4.0, "07 kerguelen.usda\nassemble_usd.py", USD_C),
        "blend": (11.2, 5.0, "08 Blender\nbuild_scene.py", DCC),
        "godot": (11.2, 2.9, "09 Godot\nmake_tiles.py → tuiles", DCC),
    }
    for x, y, text, fc in boxes.values():
        _box(ax, x, y, W, H, text, fc=fc, fs=8)

    def left(k):
        x, y, *_ = boxes[k]
        return (x, y + H / 2)

    def right(k):
        x, y, *_ = boxes[k]
        return (x + W, y + H / 2)

    for a, b in [("cop", "mnt"), ("osm", "osmi"), ("mnt", "mesh"), ("mnt", "nm"),
                 ("mnt", "tex"), ("mnt", "names"), ("osmi", "tex"), ("osmi", "names"),
                 ("mesh", "usd"), ("nm", "usd"), ("tex", "usd"), ("names", "usd"),
                 ("usd", "blend")]:
        _arrow(ax, right(a), left(b))
    _arrow(ax, right("modis"), left("calib"), color=ORANGE, ls="--")
    _arrow(ax, right("calib"), left("tex"), color=ORANGE, ls="--")
    ax.text(5.75, 1.2, "valeurs reportées\ndans PARAMS", fontsize=7.5, color=ORANGE,
            style="italic", ha="left")
    _arrow(ax, right("usd"), left("godot"), ls="--")
    ax.text(10.35, 3.6, "noms (glTF)", fontsize=7.5, color=MUTED, style="italic",
            ha="center")
    _arrow(ax, right("tex"), left("godot"))
    ax.text(9.6, 2.35, "MNT 30 m + albedo 7,5 m", fontsize=7.5, color=MUTED,
            style="italic", ha="center")
    for x, label in [(1.12, "sources"), (3.97, "préparation"), (6.82, "produits"),
                     (9.67, "assemblage"), (12.32, "logiciels")]:
        ax.text(x, 7.25, label, ha="center", fontsize=9, color=MUTED)
    ax.text(6.9, 0.2, "le numéro est celui de la page de documentation ; "
            "scripts/build_all.sh enchaîne tout", ha="center", fontsize=8, color=MUTED)
    ax.set_xlim(-0.2, 13.6)
    ax.set_ylim(0, 7.5)
    ax.axis("off")
    return fig


def _crop_frac(im, box):
    """Recadre une image PIL avec une boîte en fractions (x0, y0, x1, y1)."""
    w, h = im.size
    return im.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))


@figure("index", "parcours")
def fig_parcours():
    """Le parcours en images : une vignette par étape, du MNT au jeu."""
    steps = [
        ("1. Le relief (MNT)", IMG / "mnt/mnt_relief.jpg", (0.08, 0.18, 0.92, 0.66)),
        ("2. Le maillage", IMG / "maillage/maillage_ross_lod120.jpg", (0, 0, 1, 1)),
        ("3. Le maillage adaptatif", IMG / "rtin/rtin_ross.jpg", (0, 0, 1, 1)),
        ("4. La normal map", RAW_RENDERS / "nm_lod600_avec.png", (0, 0, 1, 1)),
        ("5. La texture", IMG / "textures/tex_apercu.jpg", (0.53, 0.12, 0.98, 0.6)),
        ("6. Les noms (OSM)", IMG / "osm/osm_noms.jpg", (0.05, 0.25, 0.95, 0.75)),
        ("7. L'USD", RAW_RENDERS / "storm_lod30_rtin20_c60_tex10m.png", (0, 0, 1, 1)),
        ("8. Blender", RAW_RENDERS / "screen_noms.png", (0, 0.05, 1, 0.95)),
        ("9. Godot", RAW_RENDERS / "godot_vue.png", (0.25, 0.3, 0.8, 0.76)),
    ]
    fig, axes = plt.subplots(3, 3, figsize=(12, 7.4), layout="constrained")
    for ax, (title, path, box) in zip(axes.flat, steps):
        im = _crop_frac(Image.open(path).convert("RGB"), box)
        # vignettes au format 16:9, recadrées au centre
        w, h = im.size
        if w / h > 16 / 9:
            nw = round(h * 16 / 9)
            im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
        else:
            nh = round(w * 9 / 16)
            im = im.crop((0, (h - nh) // 2, w, (h - nh) // 2 + nh))
        im = im.resize((640, 360), Image.LANCZOS)
        ax.imshow(np.asarray(im))
        ax.set_title(title, loc="left", fontsize=11)
        ax.axis("off")
    return fig


@figure("index", "kerguelen_vol", fmt="webp")
def fig_kerguelen_vol():
    """Animation du README : vol scripté dans Godot (doc_godot_video.gd)."""
    import json
    d = RAW_RENDERS / "video"
    if not (d / "keep.json").exists():
        sys.exit(f"{d}/keep.json manque : voir l'en-tête de scripts/doc_godot_video.gd")
    info = json.loads((d / "keep.json").read_text())
    drop = set(info["drop"])
    frames = [Image.open(d / f"frame{i:08d}.png").convert("RGB").resize((640, 360), Image.LANCZOS)
              for i in range(info["frames"]) if i not in drop]
    return frames, round(1000 / info["fps"])


# --- page 08-blender.md ---------------------------------------------------
# Captures de l'interface : blender --factory-startup --python scripts/doc_screens.py
# (écrit output/doc_renders/screen_*.png) ; ici, recadrage et compression.

def screenshot(name, box=None, width=None):
    """Figure matplotlib qui contient la capture telle quelle (recadrée, réduite)."""
    path = RAW_RENDERS / f"{name}.png"
    if not path.exists():
        sys.exit(f"{path} manque : blender --factory-startup --python scripts/doc_screens.py")
    im = Image.open(path).convert("RGB")
    if box:
        im = im.crop(box)
    if width and im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    dpi = plt.rcParams["savefig.dpi"]
    fig = plt.figure(figsize=(im.width / dpi, im.height / dpi))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.imshow(np.asarray(im), interpolation="none")
    ax.axis("off")
    return fig


@figure("blender", "blender_noms")
def fig_blender_noms():
    """Viewport Blender : noms de lieux autour du mont Ross (Material Preview)."""
    return screenshot("screen_noms", box=(0, 0, 1573, 800), width=1400)


@figure("blender", "blender_interface")
def fig_blender_interface():
    """Fenêtre Blender entière : l'île, l'Outliner rangé par familles de noms."""
    return screenshot("screen_interface", box=(0, 0, 1920, 1050), width=1500)


@figure("blender", "blender_materiau")
def fig_blender_materiau():
    """Éditeur de shaders : le matériau Terrain tel que l'import USD le traduit."""
    return screenshot("screen_materiau", box=(300, 175, 1260, 800))


# --- page 09-godot.md -----------------------------------------------------
# Captures du jeu : godot --path godot -s "$PWD/scripts/doc_godot.gd"
# (écrit output/doc_renders/godot_*.png, 3072 × 1728 sur l'écran de capture).

@figure("godot", "godot_vue")
def fig_godot_vue():
    """Godot : le mont Ross depuis le sud-est, noms et icônes par famille, HUD."""
    return screenshot("godot_vue", width=1500)


@figure("godot", "godot_depart")
def fig_godot_depart():
    """Godot : la vue au lancement, avec le HUD, l'aide et la barre des familles."""
    return screenshot("godot_depart", width=1200)


@figure("godot", "godot_menu")
def fig_godot_menu():
    """Godot : le menu des lieux (Tab), recherche « mont r », Mont Ross sélectionné."""
    return screenshot("godot_menu", box=(902, 230, 2172, 1500), width=900)


@figure("godot", "godot_marqueur")
def fig_godot_marqueur():
    """Godot : le marqueur posé sur le mont Ross (colonne de lumière et pointe)."""
    return screenshot("godot_marqueur", box=(830, 330, 2250, 1330), width=1200)


@figure("godot", "godot_mer")
def fig_godot_mer():
    """Godot : la mer près de l'île Longue (vagues, reflet, écume, écueils)."""
    return screenshot("godot_mer", box=(0, 300, 3072, 1728), width=1300)


@figure("godot", "godot_nuages")
def fig_godot_nuages():
    """Godot : la couche de nuages à 1 500 m et ses ombres, vue oblique à 6 km."""
    return screenshot("godot_nuages", width=1300)


@figure("godot", "godot_tuiles")
def fig_godot_tuiles():
    """Godot : la même vue, rendu normal et tuiles colorées par niveau (F4)."""
    panels = []
    for name in ("godot_tuiles_a", "godot_tuiles_b"):
        path = RAW_RENDERS / f"{name}.png"
        if not path.exists():
            sys.exit(f"{path} manque : godot --path godot -s \"$PWD/scripts/doc_godot.gd\"")
        im = _crop_frac(Image.open(path).convert("RGB"), (0, 0.3, 1, 1))
        panels.append(im.resize((900, round(900 * im.height / im.width)), Image.LANCZOS))
    fig, axes = plt.subplots(1, 2, figsize=(12, 2.85), layout="constrained")
    for ax, im, title in zip(axes, panels, ["Rendu normal",
                                            "F4 : tuiles teintées selon leur niveau"]):
        ax.imshow(np.asarray(im))
        ax.set_title(title, loc="left")
        ax.axis("off")
    handles = [matplotlib.patches.Patch(color=c, label=f"niveau {i} ({30 * 2 ** (5 - i)} m)")
               for i, c in enumerate(TILE_COLORS)]
    fig.legend(handles=handles, loc="outside lower center", ncol=6, frameon=False, fontsize=8)
    return fig


@figure("godot", "godot_rtin")
def fig_godot_rtin():
    """Godot : la même vue, rendu normal et maillages RTIN des tuiles en fil de fer."""
    panels = []
    for name in ("godot_rtin_a", "godot_rtin_b"):
        path = RAW_RENDERS / f"{name}.png"
        if not path.exists():
            sys.exit(f"{path} manque : godot --path godot -s \"$PWD/scripts/doc_godot.gd\"")
        im = _crop_frac(Image.open(path).convert("RGB"), (0.2, 0.4, 1, 1))
        panels.append(im.resize((1800, round(1800 * im.height / im.width)), Image.LANCZOS))
    fig, axes = plt.subplots(2, 1, figsize=(10, 8.6), layout="constrained")
    for ax, im, title in zip(axes, panels, [
            "Rendu normal",
            "Fil de fer : les triangles RTIN des tuiles (mer masquée)"]):
        ax.imshow(np.asarray(im))
        ax.set_title(title, loc="left")
        ax.axis("off")
    return fig


@figure("godot", "godot_lacs")
def fig_godot_lacs():
    """Godot : le lac Bontemps, mat puis avec la rugosité de l'eau."""
    panels = []
    for name in ("godot_lacs_a", "godot_lacs_b"):
        path = RAW_RENDERS / f"{name}.png"
        if not path.exists():
            sys.exit(f"{path} manque : godot --path godot -s \"$PWD/scripts/doc_godot.gd\"")
        im = _crop_frac(Image.open(path).convert("RGB"), (0.2, 0.37, 0.8, 0.8))
        panels.append(im.resize((900, round(900 * im.height / im.width)), Image.LANCZOS))
    fig, axes = plt.subplots(1, 2, figsize=(12, 3.9), layout="constrained")
    for ax, im, title in zip(axes, panels, ["Rugosité du sol (0,9) : lacs mats",
                                            "Rugosité de l'eau (0,05) : le ciel s'y reflète"]):
        ax.imshow(np.asarray(im))
        ax.set_title(title, loc="left")
        ax.axis("off")
    return fig


# Couleurs de LEVEL_COLORS (terrain_tiles.gd)
TILE_COLORS = [(0.9, 0.3, 0.3), (0.9, 0.6, 0.2), (0.9, 0.9, 0.3),
               (0.3, 0.8, 0.3), (0.3, 0.6, 0.9), (0.7, 0.4, 0.9)]


def _tiles_selection(cam, k=469.0, pixel_error=4.0):
    """Tuiles affichées pour une caméra (x, y, z Godot), même règle que terrain_tiles.gd
    (toutes supposées chargées). k : pixels pour 1 m à 1 m (720 px, fov 75°)."""
    import json
    index = json.loads((ROOT / "godot/assets/tiles/tiles.json").read_text())
    levels, cells, leaf = index["levels"], index["tile_cells"], index["leaf_spacing"]
    ox, oz = index["origin"]
    tiles = {}
    for key, (hmin, hmax) in index["tiles"].items():
        lv, tx, ty = map(int, key.split("/"))
        spacing = leaf * 2 ** (levels - 1 - lv)
        size = spacing * cells
        bottom = hmin - max(spacing, 20.0)
        lo = np.array([ox + tx * size, bottom, oz + ty * size])
        tiles[(lv, tx, ty)] = (spacing, lo, lo + [size, hmax - bottom, size])
    cam = np.asarray(cam, float)
    shown = []

    def select(key):
        spacing, lo, hi = tiles[key]
        children = [c for c in ((key[0] + 1, 2 * key[1] + i, 2 * key[2] + j)
                                for j in (0, 1) for i in (0, 1)) if c in tiles]
        d = max(np.linalg.norm(cam - np.clip(cam, lo, hi)), 1.0)
        if children and spacing * k / d > pixel_error:
            for c in children:
                select(c)
        else:
            shown.append(key)
    select((0, 0, 0))
    return [(key, tiles[key]) for key in shown]


@figure("godot", "godot_quadtree", fmt="png")
def fig_godot_quadtree():
    """Godot : tuiles choisies vues de dessus, pour la caméra de la figure godot_tuiles."""
    ross = np.array([-445.0, 1850.0, 26867.0])
    cams = [("Au-dessus du mont Ross, à 5,4 km d'altitude", ross + [7000, 3500, 17000]),
            ("Au-dessus de la péninsule Courbet, à 800 m", np.array([50000.0, 800, -15000]))]
    h = read_dem(PROC / "kerguelen_local_120.tif", decimate=2)
    land = np.where(h > 1, 0.82, 1.0)
    fig, axes = plt.subplots(1, 2, figsize=(11, 6), layout="constrained")
    for ax, (title, cam) in zip(axes, cams):
        ax.imshow(land, cmap="gray", vmin=0, vmax=1,
                  extent=[EXTENT[0] / 1000, EXTENT[2] / 1000, EXTENT[1] / 1000, EXTENT[3] / 1000])
        counts = [0] * 6
        for (lv, _, _), (spacing, lo, hi) in _tiles_selection(cam):
            counts[lv] += 1
            # Godot : z vers le sud ; carte : y vers le nord
            x0, x1, y0, y1 = lo[0] / 1000, hi[0] / 1000, -hi[2] / 1000, -lo[2] / 1000
            ax.add_patch(matplotlib.patches.Rectangle(
                (x0, y0), x1 - x0, y1 - y0, fc=TILE_COLORS[lv] + (0.45,),
                ec=TILE_COLORS[lv], lw=0.8))
        ax.plot(cam[0] / 1000, -cam[2] / 1000, marker="*", ms=14, color="black", mec="white")
        ax.set_xlim(EXTENT[0] / 1000, EXTENT[2] / 1000)
        ax.set_ylim(EXTENT[1] / 1000, EXTENT[3] / 1000)
        ax.set_title(f"{title} : {sum(counts)} tuiles", loc="left")
        ax.set_xlabel("km vers l'est")
        ax.set_aspect("equal")
    axes[0].set_ylabel("km vers le nord")
    handles = [matplotlib.patches.Patch(color=c, label=f"niveau {i} : pas {30 * 2 ** (5 - i)} m")
               for i, c in enumerate(TILE_COLORS)]
    handles.append(matplotlib.lines.Line2D([], [], marker="*", ls="", ms=12, color="black",
                                           label="caméra"))
    fig.legend(handles=handles, loc="outside lower center", ncol=7, frameon=False, fontsize=8)
    return fig


@figure("godot", "godot_cote", fmt="png")
def fig_godot_cote():
    """Godot : trait de côte des tuiles, en escalier puis tracé par le masque lissé."""
    x, y, size = 30200.0, -22000.0, 2400.0     # côte de l'île Longue (projection locale)
    col0, row0, n, _ = window_m(x, y, size, 30)
    win = (col0 - col0 % 4, row0 - row0 % 4, n, n)   # aligné sur les sommets du niveau 3
    h = read_dem(PROC / "kerguelen_local_30.tif", window=win)
    h = np.nan_to_num(h)
    land = h > 1
    col0, row0, n, _ = win
    mask = np.asarray(Image.open(ROOT / "godot/assets/tiles/coast_mask.png").convert("L"),
                      dtype=float)[row0:row0 + n, col0:col0 + n] / 255
    ext = km_extent(win, 30)
    # centres des pixels, en km
    xs = np.linspace(ext[0], ext[1], n, endpoint=False) + 0.015
    ys = np.linspace(ext[3], ext[2], n, endpoint=False) - 0.015
    tile_h = np.where(land, h, -20.0)          # altitudes des tuiles : mer à −20 m

    fig, axes = plt.subplots(1, 2, figsize=(11, 5.6), layout="constrained")
    ax = axes[0]
    ax.imshow(mask, cmap="gray", vmin=0, vmax=1, extent=ext, interpolation="nearest")
    ax.contour(xs, ys, mask, levels=[0.5], colors=[BLUE], linewidths=2)
    ax.set_title("coast_mask.png : la terre floutée, seuil 0,5 (bleu)", loc="left")
    ax = axes[1]
    ax.imshow(np.where(land, 0.75, 0.93), cmap="gray", vmin=0, vmax=1, extent=ext,
              interpolation="nearest")
    ax.contour(xs[::4], ys[::4], tile_h[::4, ::4], levels=[0.0], colors=[ORANGE],
               linewidths=1.5, linestyles="--")
    ax.contour(xs, ys, tile_h, levels=[0.0], colors=[RED], linewidths=1.5)
    ax.contour(xs, ys, mask, levels=[0.5], colors=[BLUE], linewidths=2)
    ax.set_title("Pixels de terre (gris) et côtes", loc="left")
    ax.legend(handles=[
        matplotlib.lines.Line2D([], [], color=ORANGE, ls="--", label="tuile de niveau 3 (pas 120 m)"),
        matplotlib.lines.Line2D([], [], color=RED, label="tuile de niveau 5 (pas 30 m)"),
        matplotlib.lines.Line2D([], [], color=BLUE, lw=2, label="masque lissé, à tous les niveaux"),
    ], loc="upper right", fontsize=8, framealpha=0.9)
    for ax in axes:
        bare(ax)
    scalebar(axes[1], 0.5, ext[0] + 0.08, ext[2] + 0.08)
    return fig


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("names", nargs="*", help="figures à refaire (défaut : toutes)")
    p.add_argument("--list", action="store_true", help="liste les figures")
    args = p.parse_args(argv)
    if args.list:
        for name, (page, fmt, fn) in FIGURES.items():
            print(f"{name:24} docs/img/{page}/{name}.{fmt}  {fn.__doc__.strip()}")
        return 0
    names = args.names or list(FIGURES)
    unknown = [n for n in names if n not in FIGURES]
    if unknown:
        p.error(f"figures inconnues : {', '.join(unknown)}")
    for name in names:
        page, fmt, fn = FIGURES[name]
        path = IMG / page / f"{name}.{fmt}"
        size = save(fn(), path, fmt)
        print(f"{path.relative_to(ROOT)}  {size / 1024:.0f} Ko")
    return 0


if __name__ == "__main__":
    sys.exit(main())
