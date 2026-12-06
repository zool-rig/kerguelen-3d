#!/usr/bin/env python3
"""Splat map RGBA des 4 classes de terrain, à partir des couches dérivées du MNT 30 m.

    R = neige / glace     G = roche     B = éboulis / désert de froid     A = végétation

Écrit aussi le masque d'eau des lacs (output/kerguelen_water_30.png, 8 bits) : 255 dans
un lac, 0 ailleurs, avec des bords adoucis. Sur terre, les 4 canaux de la splat map
plus l'eau font 255 au total ; en mer, tout vaut 0.

Deux couches OpenStreetMap (scripts/import_osm.sh), facultatives :
    - osm_glaciers.tif : glace permanente, imposée dans le canal R. Les règles ne
      décrivent plus que la neige saisonnière, au-dessus de SNOW_LINE ;
    - osm_lakes.tif : ajoutée aux lacs détectés dans le MNT (union).
Sans elles, le script tourne sur le MNT seul et le signale.

Usage : python scripts/splat.py     (après scripts/derive_layers.sh et scripts/import_osm.sh)

Les règles sont dans class_weights() ; leurs paramètres réglables sont dans PARAMS.
calibrate_veg.py importe ce module pour tester d'autres valeurs.
"""

from pathlib import Path

import numpy as np
import rasterio

DEM = "data/processed/kerguelen_local_30.tif"
D = "data/processed/derived"
OUT = "output/kerguelen_splat_30.png"
OUT_WATER = "output/kerguelen_water_30.png"

# Paramètres réglables des règles (voir les commentaires dans class_weights).
PARAMS = dict(
    # Neige saisonnière seulement : la glace permanente vient des glaciers OSM.
    # Calé à l'œil sur les images de references/ : 700 / 3 reproduit la fin de l'été
    # (calotte Cook, Rallier du Baty, sommet du mont Ross) ; 600 / 4 ressemble à l'image
    # NASA, plus enneigée (autre saison).
    SNOW_LINE=700,         # m, limite des neiges au centre (x = 0)
    SNOW_LINE_PER_KM=3,    # m par km vers l'est
    # Limite de la végétation sur terrain neutre, utilisée par les éboulis et la végétation.
    # Calibrée par calibrate_veg.py sur la verdure MODIS (PC1 de l'ACP du NDVI) :
    # Spearman 0,725 (150 / 0) -> 0,758 (200 / 1,5).
    VEG_LINE=200,          # m, au centre (x = 0)
    VEG_LINE_PER_KM=1.5,   # m par km vers l'est : ±135 m d'ouest en est (vents d'ouest)
    COAST_FRINGE=250,      # m, largeur de la frange côtière végétalisée
)


def read(path, stride=1):
    with rasterio.open(path) as src:
        return src.read(1)[::stride, ::stride].astype(np.float32), src.transform


def box_blur(a, r, axis):
    """Moyenne glissante sur 2r+1 pixels le long d'un axe (bords prolongés), via cumsum."""
    pad = [(0, 0), (0, 0)]
    pad[axis] = (r + 1, r)
    c = np.pad(a, pad, mode="edge").cumsum(axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, n + 2 * r + 1), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def soften(mask, passes=3, r=1):
    """Flou quasi gaussien : 3 passes de moyenne 3x3 ≈ gaussienne de sigma 1,4 pixel."""
    out = mask.astype(np.float32)
    for _ in range(passes):
        out = box_blur(box_blur(out, r, 0), r, 1)
    return out


def smoothstep(a, b, x):
    """0 sous a, 1 au-dessus de b, transition douce entre les deux.
    Avec a > b, c'est l'inverse : 1 sous b, 0 au-dessus de a."""
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def load_layers(stride=1):
    """Les couches : des tableaux (6500, 6000), alignés pixel à pixel.
    stride > 1 : un pixel sur `stride` dans chaque direction (calibration plus rapide)."""
    L = {}
    L["z"], transform = read(DEM, stride)          # altitude, m
    L["slope"], _ = read(f"{D}/slope.tif", stride)       # pente, degrés
    L["north"], _ = read(f"{D}/northness.tif", stride)   # -1 face au sud … +1 face au nord (au soleil)
    L["east"], _ = read(f"{D}/eastness.tif", stride)     # -1 face à l'ouest (au vent) … +1 face à l'est
    L["tpi300"], _ = read(f"{D}/tpi_300.tif", stride)    # m, > 0 crête, < 0 creux (échelle ~600 m)
    L["tpi1500"], _ = read(f"{D}/tpi_1500.tif", stride)  # m, idem à l'échelle de la vallée (~3 km)
    L["coast"], _ = read(f"{D}/coast_dist.tif", stride)  # distance à la mer, m
    L["land"], _ = read(f"{D}/land.tif", stride)         # 1 terre, 0 mer
    L["lakes"], _ = read(f"{D}/lakes.tif", stride)       # 1 lac (plan d'eau aplani dans le MNT)
    # Couches OSM : 1 glacier / 1 eau douce. Absentes → zéros (MNT seul).
    for key, name in (("glaciers", "osm_glaciers"), ("osm_lakes", "osm_lakes")):
        path = f"{D}/{name}.tif"
        if Path(path).exists():
            L[key], _ = read(path, stride)
        else:
            print(f"absent : {path} (scripts/import_osm.sh), ignoré")
            L[key] = np.zeros_like(L["z"])
    # Coordonnée x (vers l'est, m) de chaque colonne. Forme (1, cols) : numpy la
    # « répète » automatiquement sur toutes les lignes quand on la combine à un tableau.
    cols = L["z"].shape[1]
    L["x"] = (transform.c + (np.arange(cols) * stride + 0.5) * transform.a)[None, :]
    L["transform"] = transform
    return L


def class_weights(L, p=PARAMS):
    """Les règles : renvoie (neige, roche, éboulis, végétation), chacun entre 0 et 1.

    Anatomie d'une règle : on multiplie des facteurs entre 0 et 1, un par condition.
    Multiplier = « ET » : si un seul facteur vaut 0, le poids vaut 0.
    Pour combiner deux conditions par un « OU », on prend le maximum des deux poids.
    Les valeurs numériques sont des points de départ, à caler sur la réalité, pas des faits.
    """
    z, slope, north, tpi300 = L["z"], L["slope"], L["north"], L["tpi300"]
    coast, x = L["coast"], L["x"]

    # Neige / glace : au-dessus d'une limite des neiges, sauf sur les parois trop raides.
    # La limite n'est pas fixe :
    #   - plus basse à l'ouest (vents d'ouest humides, calotte Cook) : x va de -90 km à
    #     +90 km, donc SNOW_LINE_PER_KM = 3 fait varier la limite de -270 m à +270 m ;
    #   - plus haute sur les versants face au nord, qui reçoivent le soleil (hémisphère sud).
    snow_line = p["SNOW_LINE"] + p["SNOW_LINE_PER_KM"] * x / 1000 + 100 * north
    snow = (
        smoothstep(snow_line - 100, snow_line + 100, z)  # 0 sous la limite, 1 au-dessus
        * smoothstep(55, 40, slope)                      # 1 sous 40°, 0 au-dessus de 55°
    )

    # Roche : parois raides (rien ne tient au-delà de ~35°) OU crêtes exposées en altitude,
    # balayées par le vent, même si elles sont moins pentues.
    rock = np.maximum(
        smoothstep(28, 42, slope),
        smoothstep(15, 60, tpi300) * smoothstep(250, 450, z) * smoothstep(8, 20, slope),
    )

    # Limite de la végétation : comme la neige, elle varie d'ouest en est (vents d'ouest).
    # Le fellfield s'en sert aussi, pour que les deux zones restent jointives.
    veg_base = p["VEG_LINE"] + p["VEG_LINE_PER_KM"] * x / 1000

    # Éboulis / désert de froid : deux situations.
    #   - le « fellfield » : le haut des plateaux, trop froid et venté pour la végétation,
    #     sous la limite des neiges (au-dessus, il s'efface devant la neige) ;
    #   - les talus au pied des parois, à toute altitude : pente moyenne, en creux.
    # Le fellfield démarre un peu sous la limite de la végétation pour que les deux zones
    # se chevauchent : sinon, des pixels restent sans aucune classe. Il s'efface sous la
    # neige (1 - snow) : sans ce facteur, neige et fellfield valent 1 tous les deux sur
    # les plateaux enneigés, et la normalisation les mélange à 50 / 50.
    fellfield = (smoothstep(veg_base - 50, veg_base + 150, z) * smoothstep(35, 25, slope)
                 * (1 - snow))
    talus = smoothstep(15, 25, slope) * smoothstep(40, 30, slope) * smoothstep(10, -15, tpi300)
    scree = np.maximum(fellfield, talus)

    # Végétation : basse altitude et pente faible. La limite monte sur les versants au
    # soleil (face au nord) et dans les creux abrités, où l'eau et le sol s'accumulent.
    veg_line = veg_base + 100 * north - 1.0 * tpi300   # un creux de -50 m remonte la limite de 50 m
    veg = (
        smoothstep(veg_line + 100, veg_line - 100, z)  # 1 sous la limite, 0 au-dessus
        * smoothstep(30, 18, slope)                    # 1 sous 18°, 0 au-dessus de 30°
    )
    # Frange côtière : végétation dense (embruns, apports des oiseaux marins) sur les
    # premières centaines de mètres, tant que ce n'est pas une falaise.
    f = p["COAST_FRINGE"]
    veg = np.maximum(veg, smoothstep(f, f * 0.3, coast) * smoothstep(30, 20, slope))

    return snow, rock, scree, veg


def water_field(L):
    """Champ flou des lacs, entre 0 et 1 : union des lacs du MNT (précis mais incomplets)
    et de l'eau douce OSM (mares, lacs non aplanis dans le MNT). Les masques sont
    binaires, donc leurs bords suivent les marches d'escalier des pixels ; le flou les
    arrondit. Le bord du lac est la ligne de niveau 0,5 de ce champ."""
    return soften(np.maximum(L["lakes"], L["osm_lakes"]))


def ice_field(L):
    """Champ flou des glaciers OSM (glace permanente), comme water_field."""
    return soften(L["glaciers"])


def edge(field, width=0.25):
    """Masque doux autour de la ligne de niveau 0,5 d'un champ flou : smoothstep de
    0,5 - width à 0,5 + width. Avec 0,25, la transition fait environ un pixel et demi.
    hires_textures.py réduit width pour garder la même transition en pixels plus fins."""
    return smoothstep(0.5 - width, 0.5 + width, field)


def water_mask(L):
    """Eau des lacs, bords adoucis (0 à 1)."""
    return edge(water_field(L)) * L["land"]


def ice_mask(L):
    """Glace permanente, bords adoucis (0 à 1)."""
    return edge(ice_field(L)) * L["land"]


def assemble(classes, land, water, ice):
    """Poids des règles → poids finaux (4, rows, cols) ; sur terre, splat + eau = 1.

    Ordre de priorité : eau > glace permanente > règles. Chaque couche prend sa part et
    les suivantes se partagent le reste, comme des calques empilés.
    Renvoie aussi la somme brute des règles (0 = pixel sans aucune classe)."""
    w = np.stack(classes) * land                             # mer à 0
    total = w.sum(axis=0)
    w = np.where(total > 0, w / np.maximum(total, 1e-6), 0)  # somme = 1 sur terre
    w *= 1 - ice                                             # la glace recouvre les règles…
    w[0] += ice                                              # … dans le canal neige / glace
    w *= 1 - water                                           # l'eau prend sa part au bord des lacs
    return w, total


def splat_weights(L, p=PARAMS, water=None, ice=None):
    """Assemblage sur la grille 30 m : (poids, eau, nombre de pixels sans classe)."""
    land = L["land"]
    if water is None:
        water = water_mask(L)
    if ice is None:
        ice = ice_mask(L)
    w, total = assemble(class_weights(L, p), land, water, ice)
    uncovered = int(((land == 1) & (water < 1) & (ice < 1) & (total == 0)).sum())
    return w, water, uncovered


def write_png(path, bands):
    data = np.round(np.moveaxis(bands, 0, -1) * 255).astype(np.uint8)
    rows, cols, count = data.shape
    with rasterio.open(path, "w", driver="PNG", width=cols, height=rows,
                       count=count, dtype="uint8") as dst:
        dst.write(np.moveaxis(data, -1, 0))
    print(f"Écrit : {path}")


def main():
    L = load_layers()
    w, water, uncovered = splat_weights(L)
    land = L["land"]
    ground = land * (1 - water)
    print(f"lacs : {water.sum() / land.sum():.1%} de la terre "
          f"(MNT seul : {L['lakes'][land == 1].mean():.1%})")
    print(f"glace permanente (OSM) : {(ice_mask(L) * (1 - water)).sum() / land.sum():.1%} de la terre")
    print(f"pixels de terre (hors lacs) sans aucune classe : {uncovered}")
    for name, wi in zip(("neige", "roche", "éboulis", "végétation"), w):
        print(f"{name:11s}: {wi.sum() / ground.sum():.1%} de la terre hors lacs")
    write_png(OUT, w)
    write_png(OUT_WATER, water[None])


if __name__ == "__main__":
    main()
