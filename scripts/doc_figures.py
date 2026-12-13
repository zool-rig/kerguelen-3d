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
import numpy as np  # noqa: E402
import rasterio  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from PIL import Image  # noqa: E402
from rasterio.warp import transform as warp_transform  # noqa: E402
from rasterio.windows import Window  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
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
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor="white")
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


# --- programme ------------------------------------------------------------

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
