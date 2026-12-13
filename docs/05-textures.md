# Étapes 5 à 7. Texture procédurale : couches dérivées, splat map, végétation

Toutes les commandes se lancent depuis la racine du dépôt.

## 5. Couches dérivées (entrées de la texture procédurale)

```bash
scripts/derive_layers.sh        # ~25 s, nécessite le MNT 30 m de l'étape 4
```

Toutes dans `data/processed/derived/`, en GeoTIFF sur la grille du MNT 30 m
(6000 × 6500, alignées sur la normal map et les UV). Nodata = -9999.

| Fichier | Contenu | Outil |
|---|---|---|
| `land.tif` | 1 = terre (altitude > `SEA_LEVEL`, défaut 1 m), 0 = mer ou nodata | `gdal_calc.py` |
| `slope.tif` | pente en degrés | `gdaldem slope` |
| `aspect.tif` | exposition en degrés, 0 = nord, sens horaire ; plat = nodata | `gdaldem aspect` |
| `northness.tif` | cos(aspect)·sin(pente) : +1 versant raide face au nord (ensoleillé dans l'hémisphère sud), 0 sur le plat | `derive_layers.py` |
| `eastness.tif` | sin(aspect)·sin(pente) : +1 face à l'est, -1 face à l'ouest (vents dominants) | `derive_layers.py` |
| `tpi_90.tif` | altitude - moyenne des 8 voisins (m) : > 0 crêtes, < 0 creux | `gdaldem TPI` |
| `tpi_300.tif`, `tpi_1500.tif` | idem sur des carrés de 630 m et 3 030 m | `derive_layers.py` |
| `coast_dist.tif` | distance à la mer la plus proche (m), 0 en mer | `gdal_proximity.py` |
| `lakes_raw.tif` | 1 = pixel dont les 8 voisins ont exactement la même altitude (plan d'eau aplani par Copernicus), dilaté d'un pixel | `derive_layers.py` |
| `lakes.tif` | `lakes_raw` sans les groupes de moins de 20 pixels (1,8 ha) ; ~190 km² de lacs | `gdal_sieve.py` |

Le nord de `aspect` est celui de la grille tmerc ; il s'écarte du vrai nord de
moins de 1,5° sur l'emprise. Les lacs et autres zones plates n'ont pas
d'exposition (`aspect` en nodata, `northness` et `eastness` à 0).

## 6. Splat map et albedo

Utilise les couches OSM de l'étape 8 si elles existent (sinon, MNT seul, avec un
avertissement) : lancer `download_osm.sh` et `import_osm.sh` avant.

```bash
python scripts/splat.py             # règles → output/kerguelen_splat_30.png (~30 s)
python scripts/splat_to_albedo.py   # palette → output/kerguelen_albedo_30.png (~12 s)
```

- **Splat map** : RGBA 8 bits, R = neige/glace, G = roche, B = éboulis/désert de froid,
  A = végétation. Les 4 canaux font 255 au total sur terre, 0 en mer. Chaque classe est un
  produit de `smoothstep` sur les couches dérivées (« ET »), combinés par `np.maximum`
  (« OU »). Les seuils sont des points de départ à calibrer (RGI pour la glace, INRAE
  pour la végétation).
- **Glace permanente** : les glaciers OSM (`osm_glaciers.tif`, étape 8) sont imposés
  dans le canal R, par-dessus les règles ; la règle de neige ne décrit plus que la neige
  saisonnière. Priorité : eau > glace > règles.
- **Lacs** : `splat.py` écrit aussi `output/kerguelen_water_30.png`, un masque d'eau
  8 bits tiré de l'union de `lakes.tif` et de l'eau douce OSM (`osm_lakes.tif`), adouci (flou de sigma ≈ 1,4 px puis `smoothstep` autour
  de 0,5) pour effacer les marches d'escalier des pixels. Sur terre, splat map + eau =
  255. L'albedo y fond `LAKE_COLOR`. Le masque peut aussi piloter la rugosité dans
  Blender (Non-Color) ou servir d'eau pour la simulation.
- **Calage** : les paramètres sont regroupés dans `PARAMS`, en tête de `splat.py`.
  `SNOW_LINE`, `SNOW_LINE_PER_KM` et `COAST_FRINGE` ont été ajustés à l'œil sur les
  images de `references/` (700 m / 3 m par km donne la fin de l'été ; 600 / 4 une saison
  plus enneigée). `VEG_LINE` et `VEG_LINE_PER_KM` sont calibrés sur MODIS (étape 7).
- **Albedo** : couleurs de `PALETTE` mélangées en linéaire, plus une légère variation de
  luminosité (`VARIATION`). Éboulis et végétation sont mesurés sur une image satellite :
  l'île est brun-kaki vue d'en haut, le vert franc y est rare. La mer est remplie avec la couleur de la végétation pour
  éviter un liseré sombre au trait de côte (le maillage ne la couvre pas).
- Blender : albedo en **sRGB** sur *Base Color*. Splat map en *Non-Color*, avec
  l'*Alpha mode* sur **Channel Packed** (sinon le canal végétation est pris pour de la
  transparence).

### Textures haute résolution (UDIM)

```bash
python scripts/hires_textures.py               # 7,5 m, 16 tuiles (~7 min, ~120 Mo)
python scripts/hires_textures.py --factor 3    # 10 m, 9 tuiles
```

Le MNT est à 30 m : une texture plus fine n'apporte pas d'information nouvelle, mais
des **frontières plus nettes**. Au lieu d'agrandir l'albedo 30 m, le script
sur-échantillonne en bilinéaire les couches d'entrée (altitude, pente, TPI, distance à
la côte, champs flous des lacs et des glaciers) et y applique les mêmes règles
(`splat.class_weights`, `splat.assemble`, `splat_to_albedo.shade`). Les bords des lacs,
la limite des neiges et le pied des parois deviennent des courbes lisses. Avec
`--factor 1`, il reproduit les sorties 30 m (à un arrondi près).

- **Tuiles** : l'image complète (6500 f × 6000 f px) dépasse la taille maximale d'une
  texture GPU (16 384 px). Elle est découpée en f × f tuiles de 6000 × 6500 px,
  `output/udim/kerguelen_{albedo,water,splat}_x{f}.<UDIM>.png`.
- **Numérotation UDIM** : tuile 1001 + a + 10 b, a = colonne (0 à l'ouest), b = rangée
  (0 au sud). Les maillages portent, en plus de `st` (0 à 1), les primvars `st_x3` et
  `st_x4` = `st` × f (`tif_to_usd.py --udim`), sur lesquelles chaque carré unité tombe
  sur sa tuile. Calculer `st` × f dans le shader (`UsdTransform2d`) serait plus léger,
  mais Storm 24.11 (usdview) ne compile pas `UsdTransform2d` combiné à une texture
  UDIM, et glTF / Godot n'ont que des jeux d'UV. Coût : +50 % sur les `.usdc`.
- **Limites** : la normal map reste à 30 m. Le filtrage ne traverse pas les bords de
  tuile, d'où une couture possible d'un texel, visible en vue lointaine dans usdview
  au facteur 4 (ligne fine sur la calotte Cook).

## 7. Référence de végétation : paysages MODIS

```bash
scripts/import_modis.sh
```

Ramène le jeu de Lemettais et al. (2025) sur la grille : `ogr2ogr` reprojette le
shapefile, `gdal_rasterize` le convertit en raster (`modis_landscapes.tif`, classes 1 à 5,
0 hors carte), `gdalwarp` reprojette l'ACP du NDVI (`modis_pca.tif`, 4 bandes). Pour des
classes, jamais de `-r bilinear` : on rasterise, ou on utilise `-r near` / `-r mode`.

Les 5 classes viennent d'un regroupement automatique et n'ont pas de nom. La bande 1 de
l'ACP (PC1) mesure la verdure moyenne : corrélation -0,71 avec l'altitude. Les glaciers
et les hautes terres (~800 km², altitude médiane 520 m) sont hors carte.

```bash
python scripts/calibrate_veg.py     # ~3 min, n'écrit rien
```

Cherche `VEG_LINE` et `VEG_LINE_PER_KM` (dans `PARAMS` de `splat.py`) qui maximisent la
corrélation de Spearman entre notre part de végétation et PC1, par blocs de 240 m
(échelle MODIS), sur les blocs presque entièrement terrestres. Résultat retenu :
200 m et 1,5 m/km (Spearman 0,725 → 0,758). La végétation couvre alors ~46 % du sol
hors lacs : le NDVI compte aussi la végétation rase et brune (Azorella, Acaena), d'où
sa couleur brun-olive dans l'albedo.
