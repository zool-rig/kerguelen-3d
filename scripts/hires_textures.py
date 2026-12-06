#!/usr/bin/env python3
"""Albedo, masque d'eau et splat map plus fins que le MNT, en tuiles UDIM.

Le MNT est à 30 m : une texture plus fine n'apporte pas de nouvelle information, mais
elle peut porter des **frontières plus nettes**. On n'agrandit donc pas l'albedo 30 m (ce
qui ne ferait que l'étirer) : on sur-échantillonne les couches d'entrée en bilinéaire
(altitude, pente, TPI, champs flous des lacs et des glaciers…), puis on applique les mêmes
règles que splat.py, pixel fin par pixel fin. La limite des neiges, le bord d'un lac ou le
pied d'une paroi deviennent des courbes lisses au lieu de dégradés de 30 m.

Facteur f : résolution 30 / f m. L'image complète fait (6500 f) x (6000 f) px, découpée
en f x f tuiles de 6000 x 6500 px (la taille de la grille 30 m), au-delà de la limite
d'une texture GPU (16 384 px). Convention UDIM :
    tuile 1001 + a + 10 b, a = colonne (0 à l'ouest), b = rangée (0 au sud)
    elle couvre u dans [a, a + 1], v dans [b, b + 1] des UV st multipliées par f.
Les UV du maillage (0 à 1 sur l'emprise) restent inchangées : le shader les multiplie
par f (nœud Mapping dans Blender, UsdTransform2d dans l'USD).

Sorties, dans output/udim/ :
    kerguelen_albedo_x{f}.<UDIM>.png   sRGB, 3 canaux
    kerguelen_water_x{f}.<UDIM>.png    masque d'eau, 1 canal (rugosité)
    kerguelen_splat_x{f}.<UDIM>.png    splat map RGBA (textures de détail, plus tard)

Usage : python scripts/hires_textures.py [--factor 4] [--tiles 1001 1002 …]
    --factor 3 : 10 m, 9 tuiles ; --factor 4 : 7,5 m, 16 tuiles (~5 min, ~400 Mo)
Après splat.py (mêmes couches, mêmes PARAMS, même PALETTE).
"""

import argparse
import os
from pathlib import Path

import numpy as np
import rasterio

import splat
import splat_to_albedo as alb

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output" / "udim"
SEA_LEVEL = 1.0      # m, comme land.tif (derive_layers.sh)
STRIP = 1300         # lignes fines traitées à la fois (mémoire)


def bilinear(a, r, c):
    """Valeurs de `a` aux positions fractionnaires r (lignes) x c (colonnes), en pixels de
    la grille 30 m (centres des pixels aux entiers). Bords prolongés."""
    rows, cols = a.shape
    r = np.clip(r, 0, rows - 1)
    c = np.clip(c, 0, cols - 1)
    r0 = np.minimum(r.astype(int), rows - 2)
    c0 = np.minimum(c.astype(int), cols - 2)
    tr = (r - r0).astype(np.float32)[:, None]
    tc = (c - c0).astype(np.float32)[None, :]
    top = a[r0][:, c0] * (1 - tc) + a[r0][:, c0 + 1] * tc
    bot = a[r0 + 1][:, c0] * (1 - tc) + a[r0 + 1][:, c0 + 1] * tc
    return top * (1 - tr) + bot * tr


def render_strip(L, fields, grids, f, J, I):
    """Lignes fines J x colonnes fines I (indices globaux) → (splat, eau, albedo) uint8."""
    # Position des centres des pixels fins dans la grille 30 m.
    r = (J + 0.5) / f - 0.5
    c = (I + 0.5) / f - 0.5
    H = {k: bilinear(L[k], r, c) for k in ("z", "slope", "north", "tpi300", "coast")}
    t = L["transform"]
    H["x"] = (t.c + (I + 0.5) * t.a / f)[None, :].astype(np.float32)
    land = (H["z"] > SEA_LEVEL).astype(np.float32)

    # Bords des lacs et des glaciers : ligne de niveau 0,5 du champ flou sur-échantillonné,
    # avec une transition f fois plus étroite (même largeur en pixels qu'à 30 m).
    water = splat.edge(bilinear(fields["water"], r, c), 0.25 / f) * land
    ice = splat.edge(bilinear(fields["ice"], r, c), 0.25 / f) * land

    w, _ = splat.assemble(splat.class_weights(H, splat.PARAMS), land, water, ice)
    splat_u8 = np.round(np.moveaxis(w, 0, -1) * 255).astype(np.uint8)
    water_u8 = np.round(water * 255).astype(np.uint8)

    # Albedo : comme splat_to_albedo.py, à partir des valeurs 8 bits (mêmes arrondis) et
    # du même bruit de luminosité, échantillonné aux positions fines.
    rows30, cols30 = L["z"].shape
    noise = alb.brightness_noise(grids, np.clip(r, 0, rows30 - 1), np.clip(c, 0, cols30 - 1))
    w8 = np.moveaxis(splat_u8, -1, 0).astype(np.float32) / 255
    albedo_u8 = alb.shade(w8, land == 1, water_u8.astype(np.float32) / 255, noise)
    return splat_u8, water_u8, albedo_u8


def write(path, data):
    """data (rows, cols[, bandes]) uint8 → PNG."""
    if data.ndim == 2:
        data = data[..., None]
    rows, cols, count = data.shape
    with rasterio.open(path, "w", driver="PNG", width=cols, height=rows,
                       count=count, dtype="uint8") as dst:
        dst.write(np.moveaxis(data, -1, 0))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--factor", type=int, default=4, help="résolution 30 / f m (défaut 4 : 7,5 m)")
    ap.add_argument("--tiles", type=int, nargs="*", help="UDIM à calculer (défaut : toutes)")
    args = ap.parse_args()
    f = args.factor
    os.chdir(ROOT)                       # chemins de splat.py relatifs à la racine
    OUT.mkdir(parents=True, exist_ok=True)

    L = splat.load_layers()
    fields = {"water": splat.water_field(L), "ice": splat.ice_field(L)}
    rows30, cols30 = L["z"].shape
    grids = alb.noise_grids((rows30, cols30), np.random.default_rng(alb.SEED))
    th, tw = rows30, cols30              # taille d'une tuile, en pixels fins

    tiles = [(a, b) for b in range(f) for a in range(f)]
    if args.tiles:
        tiles = [(a, b) for a, b in tiles if 1001 + a + 10 * b in args.tiles]
    print(f"{30 / f:g} m par pixel, {f} x {f} tuiles de {tw} x {th} px → {OUT.relative_to(ROOT)}/")

    sums = np.zeros(5)                   # parts des 4 classes et de l'eau, sur terre
    for a, b in tiles:
        udim = 1001 + a + 10 * b
        I = np.arange(a * tw, (a + 1) * tw)
        row0 = (f - 1 - b) * th          # b = 0 au sud, la ligne 0 de l'image au nord
        out = [np.zeros((th, tw, n), np.uint8) for n in (4, 1, 3)]
        for s0 in range(0, th, STRIP):
            J = np.arange(row0 + s0, row0 + min(s0 + STRIP, th))
            for o, part in zip(out, render_strip(L, fields, grids, f, J, I)):
                o[s0:s0 + len(J)] = part.reshape(len(J), tw, -1)
        splat_t, water_t, albedo_t = out
        for kind, data in (("splat", splat_t), ("water", water_t), ("albedo", albedo_t)):
            write(OUT / f"kerguelen_{kind}_x{f}.{udim}.png", data)
        sums[:4] += splat_t.reshape(-1, 4).sum(0) / 255
        sums[4] += water_t.sum() / 255
        print(f"  {udim}  (colonne {a}, rangée {b})")

    land = sums.sum()
    if land:
        print("parts sur terre : " + "  ".join(
            f"{n} {v / land:.1%}" for n, v in zip(("neige", "roche", "éboulis", "végétation", "eau"), sums)))


if __name__ == "__main__":
    main()
