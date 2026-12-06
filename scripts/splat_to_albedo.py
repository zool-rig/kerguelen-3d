#!/usr/bin/env python3
"""Albedo (couleur de base) à partir de la splat map : une couleur par classe,
mélangées selon les poids de la splat map, plus une légère variation à grande échelle
pour casser l'aspect « aplat de couleur ».

Usage : python scripts/splat_to_albedo.py     (après scripts/splat.py)

Les couleurs sont en sRGB (comme dans un sélecteur de couleur), mais le mélange se fait
en linéaire : mélanger directement des valeurs sRGB assombrit les transitions.
"""

import numpy as np
import rasterio

SPLAT = "output/kerguelen_splat_30.png"
LAND = "data/processed/derived/land.tif"
WATER = "output/kerguelen_water_30.png"   # écrit par splat.py, bords adoucis
OUT = "output/kerguelen_albedo_30.png"

# Couleurs sRGB 0-1, dans l'ordre des canaux de la splat map. Éboulis et végétation
# sont mesurés sur l'image satellite NASA de references/ (moyennes de zones de
# 12 x 12 px) : vue d'en haut, l'île est brun-kaki, même là où elle est végétalisée ;
# le vert franc est rare.
PALETTE = np.array([
    [0.90, 0.92, 0.95],   # R  neige / glace (un peu bleutée, pas blanc pur)
    [0.24, 0.22, 0.19],   # G  roche : basalte sombre
    [0.42, 0.38, 0.27],   # B  éboulis / désert de froid : plateau central (0.41, 0.37, 0.26)
    [0.38, 0.37, 0.20],   # A  végétation : brun-olive, entre Courbet (0.44, 0.40, 0.27)
                          #    et ses rares zones vertes (0.15, 0.34, 0.14)
], dtype=np.float32)
LAKE_COLOR = np.array([0.08, 0.12, 0.14], dtype=np.float32)   # eau sombre

VARIATION = 0.12          # amplitude de la variation de luminosité (±12 %)
SEED = 1


def srgb_to_linear(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def noise_grids(shape, rng):
    """Grilles aléatoires du bruit de luminosité, pour une image de la taille de la
    grille 30 m : un point tous les 128 px (~4 km) et tous les 32 px (~1 km)."""
    rows, cols = shape
    return [(rng.uniform(-1, 1, (rows // cell + 2, cols // cell + 2)).astype(np.float32), cell)
            for cell in (128, 32)]


def sample_grid(grid, cell, fy, fx):
    """Bruit lisse : la grille interpolée en bilinéaire (lissée par smoothstep) aux
    positions fy (lignes) et fx (colonnes), en pixels de la grille 30 m. Valeurs dans
    [-1, 1]. Les positions peuvent être fractionnaires : hires_textures.py échantillonne
    le même bruit sur une grille plus fine."""
    fy, fx = np.asarray(fy) / cell, np.asarray(fx) / cell
    j0, i0 = fy.astype(int), fx.astype(int)
    ty, tx = fy - j0, fx - i0
    ty = (ty * ty * (3 - 2 * ty))[:, None].astype(np.float32)
    tx = (tx * tx * (3 - 2 * tx))[None, :].astype(np.float32)
    top = grid[j0][:, i0] * (1 - tx) + grid[j0][:, i0 + 1] * tx
    bot = grid[j0 + 1][:, i0] * (1 - tx) + grid[j0 + 1][:, i0 + 1] * tx
    return top * (1 - ty) + bot * ty


def brightness_noise(grids, fy, fx):
    """Variation de luminosité à deux échelles, identique pour toutes les classes : elle
    imite les différences d'humidité, de lichens, de sol…"""
    (g1, c1), (g2, c2) = grids
    return 0.6 * sample_grid(g1, c1, fy, fx) + 0.4 * sample_grid(g2, c2, fy, fx)


def shade(w, land, water, noise, palette=PALETTE):
    """Poids (4, rows, cols), terre (bool), eau et bruit (rows, cols) → albedo sRGB uint8
    (rows, cols, 3). Modifie w."""
    # Mer : pas de maillage dessus, mais le filtrage de texture lit les texels voisins du
    # trait de côte. On la remplit avec la végétation (la classe dominante sur la côte)
    # pour éviter un liseré sombre au bord de l'île.
    w[:, ~land] = 0.0
    w[3, ~land] = 1.0

    # Mélange en linéaire : (rows, cols, 3) = somme des poids * couleurs.
    lin = np.einsum("kjr,kc->jrc", w, srgb_to_linear(palette))
    lin *= (1.0 + VARIATION * noise)[..., None]
    # Fondu terrain / eau au bord des lacs : la splat map est déjà multipliée par
    # (1 - eau), il ne reste qu'à ajouter la part de l'eau.
    lin += srgb_to_linear(LAKE_COLOR) * water[..., None]

    srgb = linear_to_srgb(np.clip(lin, 0.0, 1.0))
    return np.round(srgb * 255).astype(np.uint8)


def main():
    with rasterio.open(SPLAT) as src:
        w = src.read().astype(np.float32) / 255.0          # (4, rows, cols)
    with rasterio.open(LAND) as src:
        land = src.read(1) == 1
    with rasterio.open(WATER) as src:
        water = src.read(1).astype(np.float32) / 255.0
    rows, cols = w.shape[1:]

    grids = noise_grids((rows, cols), np.random.default_rng(SEED))
    noise = brightness_noise(grids, np.arange(rows), np.arange(cols))
    rgb = shade(w, land, water, noise)
    with rasterio.open(OUT, "w", driver="PNG", width=cols, height=rows,
                       count=3, dtype="uint8") as dst:
        dst.write(np.moveaxis(rgb, -1, 0))
    print(f"Écrit : {OUT} ({cols} x {rows}, sRGB 8 bits)")


if __name__ == "__main__":
    main()
