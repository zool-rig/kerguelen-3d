# Étapes 1 à 4. Terrain : MNT, maillages USD, normal map

Toutes les commandes se lancent depuis la racine du dépôt.

## 1. Mosaïque des tuiles

```bash
mkdir -p data/processed
cd data/processed && gdalbuildvrt kerguelen.vrt ../raw/copernicus/*.tif && cd ../..
```

Le VRT stocke des chemins relatifs à son propre emplacement : il doit rester
dans `data/processed/`, sinon il faut le régénérer.

## 2. Reprojection en mètres

Projection transverse de Mercator locale centrée sur l'archipel
(lat. -49,35°, long. 69,5°), pixel de 120 m :

```bash
gdalwarp -overwrite \
  -t_srs "+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m" \
  -tr 120 120 -te -90000 -85000 90000 110000 \
  -r bilinear -dstnodata -9999 \
  data/processed/kerguelen.vrt data/processed/kerguelen_local_120.tif
```

Sans `-overwrite`, gdalwarp écrit dans le fichier existant et garde son
ancienne emprise. Toujours reprojeter depuis le `.vrt`, jamais depuis un `.tif`
déjà reprojeté (sinon on rééchantillonne deux fois).

## 3. Maillages USD et LOD

```bash
scripts/build_lods.sh            # LOD 30, 60, 120, 600 m (~1 min 30, 3,8 Go de RAM max)
scripts/build_lods.sh 60 600     # seulement certains LOD ; -f pour tout recalculer
RTIN="30:20:60 120:20" scripts/build_lods.sh   # maillages RTIN N:S[:C] (défaut 30:20:60 ; RTIN= : aucun)
```

Pour chaque résolution N, `build_lods.sh` reprojette le MNT depuis le `.vrt`
(`kerguelen_local_N.tif`), construit le maillage (`tif_to_usd.py` →
`output/terrain_lodN.usdc`) et sa normal map (étape 4). Pour chaque N:S[:C] de
`RTIN` (défaut `30:20:60`), il construit aussi le maillage adaptatif du MNT N m au
seuil S m, côte au pas de C m (`tif_to_usd.py --rtin S --rtin-coast C`, voir plus bas) :
`output/terrain_lodN_rtinS_cC.usdc`, variant `lodN_rtinS_cC` (sans C : côte au pixel
près, `lodN_rtinS`), et sa normal map (`dem_to_normalmap.py --mesh`, étape 4). Il écrit enfin la racine `output/kerguelen.usda`
(`assemble_usd.py`) :

```
/Kerguelen                 defaultPrim
  variantSet lod      = lod30 | lod60 | lod120 (défaut) | lod600 | lod30_rtin20_c60
  variantSet textures = tex30m (défaut) | tex10m | tex7m5    (selon les fichiers présents)
  Terrain                  payload @./terrain_<variant>.usdc@</Kerguelen/terrain> (variant lod)
    kerguelen:resolution   N
    kerguelen:rtinMaxError S (variants RTIN)
    kerguelen:rtinCoast    C (variants RTIN _cC)
    material:binding       → Looks/Terrain
  Looks/Terrain            Material UsdPreviewSurface (voir ci-dessous)
  Names                    référence @./kerguelen_names.usda@ (étape 8), si le fichier existe
```

| LOD | Grille | Sommets | `.usdc` |
|---|---|---|---|
| 30 m | 6000 × 6500 | 8,1 M | 392 Mo |
| 60 m | 3000 × 3250 | 2,1 M | 101 Mo |
| 120 m | 1500 × 1625 | 0,54 M | 26 Mo |
| 600 m | 300 × 325 | 27 k | 1,3 Mo |

- **variantSet** pour choisir une version (les sublayers, eux, s'empilent) ;
  **payload** pour ne lire un maillage que s'il est sélectionné et chargé
  (`Usd.Stage.Open(…, Usd.Stage.LoadNone)` n'en lit aucun).
- **Résolutions possibles** : la grille doit tomber juste sur l'emprise (180 × 195 km)
  et s'emboîter dans la grille 30 m, donc N divise 15 000 et est un multiple de 30 :
  30, 60, 120, 150, 300, 600, 750, 1 500. Avec 480 m (406,25 lignes), gdalwarp
  élargirait l'emprise et les UV ne s'aligneraient plus ; le script refuse.
- Un seul LOD est actif à la fois sur toute l'île : pas de fissure entre résolutions
  (le problème se posera avec le découpage en tuiles).

**Matériau** (`/Kerguelen/Looks/Terrain`, commun à tous les variants) :

| Nœud | Type | Rôle |
|---|---|---|
| `Surface` | `UsdPreviewSurface` | metallic 0 |
| `StReader` | `UsdPrimvarReader_float2` | primvar `st` |
| `Albedo` | `UsdUVTexture`, sRGB | → `diffuseColor` |
| `Water` | `UsdUVTexture`, raw | `r` → `roughness`, scale −0,85 / bias 0,9 : 0,9 (terre) → 0,05 (lac) |
| `Normal` | `UsdUVTexture`, raw | → `normal`, scale 2 / bias −1 ; défini dans le variant `lod` (pas au LOD 30) |
| `UdimSt` | `UsdPrimvarReader_float2` | primvar `st_x3` / `st_x4`, variants `tex10m` et `tex7m5` seulement |

UsdPreviewSurface n'a pas de *Map Range* : les remappages passent par les entrées
`scale` / `bias` de `UsdUVTexture` (sortie = texture × scale + bias). Chaque variant
n'ajoute que ce qui dépend de lui : la normal map pour `lod`, les fichiers albedo / eau
et le facteur UDIM pour `textures`. Les textures étant produites aux étapes 6 et
suivantes, relancer `python scripts/assemble_usd.py` après elles (et après
`hires_textures.py` pour les variants UDIM). Vérifié avec `usdchecker` et sur les
12 combinaisons de variants.

Un maillage seul, à la main :

```bash
python scripts/tif_to_usd.py data/processed/kerguelen_local_120.tif output/terrain_lod120.usdc
```

Options utiles :

| Option        | Défaut      | Effet                                                         |
|---------------|-------------|---------------------------------------------------------------|
| `--exag`      | `1`         | exagération verticale                                         |
| `--sea-level` | `1`         | altitude (m) du trait de côte ; les cellules sont découpées le long de cette ligne |
| `--step`      | `1`         | ne garder qu'un pixel sur N, pour un aperçu rapide            |
| `--rtin`      | —           | maillage adaptatif RTIN, erreur verticale visée en mètres (voir ci-dessous) |
| `--name`      | `Kerguelen` | nom du prim racine                                            |
| `--udim`      | `3 4`       | primvars `st_xF` = `st` × F pour les textures UDIM ; `--udim` seul : aucune |

Préférer `.usdc` (binaire) ; `.usda` seulement pour inspecter, avec `--step 8`.

Conventions du maillage : 1 unité = 1 m, axe vertical Y, X vers l'est,
-Z vers le nord. Les sommets sont au centre des pixels et les UV valent
`u = (i + 0.5) / cols`, `v = 1 - (j + 0.5) / rows` : u et v vont de 0 à 1
**bord à bord** sur l'emprise `-te`. Toute texture reprojetée avec les mêmes
`-t_srs` et `-te`, quelle que soit sa résolution, s'aligne donc sur le maillage.

Le maillage porte des **normales lissées par sommet** (`normals`, interpolation
`vertex`), calculées depuis le gradient du MNT comme dans `dem_to_normalmap.py`.
Pas besoin de *Shade Smooth* dans Blender : ce sont les normales qu'attend la normal map.

### Maillage adaptatif (RTIN)

`--rtin SEUIL` remplace la grille (un quad par cellule) par un maillage RTIN
(`scripts/rtin.py`, à la Martini de Mapbox) : des triangles rectangles isocèles,
coupés en deux tant que l'erreur verticale au milieu de leur hypoténuse dépasse
SEUIL mètres. Le MNT est complété jusqu'à 2^k + 1 de côté (2049 pour le 120 m), à
l'est et au sud, par de la mer non valide. Les sommets restent des centres de
pixels : points, UVs et normales sont calculés comme pour la grille, et la côte est
découpée de la même façon, le long des arêtes des triangles.

Le seuil seul ne suffit pas à la côte : un grand triangle dont les coins sont sur le
littoral (quelques mètres) enjambe la mer avec une erreur verticale sous le seuil, et
la recouvre (567 km² de mer couverts au seuil 20 m). `compute_errors(heights,
sea_level)` rend donc l'erreur infinie là où l'interpolation ferait passer la terre
en mer ou l'inverse : il en reste ~2 km², pour 27 % de triangles en plus.

```bash
python scripts/tif_to_usd.py data/processed/kerguelen_local_120.tif output/terrain_rtin20.usdc --rtin 20
python scripts/rtin_preview.py     # aperçu 2D sur un extrait (mont Ross) → output/rtin_preview.png
python -m pytest tests -q          # tests de rtin.py
```

Sur le MNT 120 m, `--rtin 20` donne 160 343 sommets (30 % de la grille) en 3 s et
0,6 Go, pour une surface de terre à 0,5 % de celle de la grille. Sur le MNT 30 m
(grille 8193²), 468 008 sommets en 13 s et 3,9 Go : moins de sommets que la grille
120 m, avec le détail du 30 m là où il compte.

`rtin.py` contient deux implémentations aux résultats identiques (vérifié par les
tests, au bit près) : `compute_errors_tree` / `extract_tree`, lisibles, sur des
`Vertex` / `Triangle` (58 s pour la passe 1 au 120 m) ; et `compute_errors` /
`extract`, compilées par numba, où les triangles sont numérotés comme un tas binaire
(racines 2 et 3, enfants `2·id` et `2·id + 1`, voir `decode`) : parcourir les numéros
à l'envers parcourt les niveaux du plus fin au plus grossier, sans liste de niveaux
(0,6 s au 120 m, 8 s au 30 m).

Gain en nombre de sommets (île entière, `--sea-level 1`, mesuré en décembre 2026).
Triangles : quads comptés pour deux, polygones de côte pour n − 2. Temps : tout
`tif_to_usd.py`, écriture de l'USD comprise.

| Maillage            | Sommets   | vs grille du même MNT | vs grille 120 m | Triangles  | Temps |
|---------------------|----------:|----------------------:|----------------:|-----------:|------:|
| grille 600 m        |    26 727 |                     — |           4,9 % |     49 524 |       |
| grille 120 m        |   541 938 |                     — |           100 % |  1 050 692 |   2 s |
| grille 60 m         | 2 081 764 |                     — |           384 % |  4 091 682 |       |
| grille 30 m         | 8 132 094 |                     — |         1 501 % | 16 109 140 |       |
| RTIN 120 m, 5 m     |   333 755 |                61,6 % |          61,6 % |    622 580 |   3 s |
| RTIN 120 m, 10 m    |   248 037 |                45,8 % |          45,8 % |    453 647 |   3 s |
| RTIN 120 m, 20 m    |   160 343 |                29,6 % |          29,6 % |    280 632 |   3 s |
| RTIN 120 m, 50 m    |    89 787 |                16,6 % |          16,6 % |    140 772 |   2 s |
| RTIN 120 m, 100 m   |    71 040 |                13,1 % |          13,1 % |    103 438 |   2 s |
| RTIN 30 m, 5 m      | 1 455 142 |                17,9 % |           269 % |  2 728 758 |  13 s |
| RTIN 30 m, 10 m     |   774 580 |                 9,5 % |           143 % |  1 373 772 |  12 s |
| RTIN 30 m, 20 m     |   468 008 |                 5,8 % |          86,4 % |    762 247 |  11 s |
| RTIN 30 m, 50 m     |   334 561 |                 4,1 % |          61,7 % |    495 701 |  12 s |
| RTIN 30 m, 100 m    |   309 133 |                 3,8 % |          57,0 % |    444 870 |  11 s |

Aux grands seuils, le nombre de sommets plafonne : c'est la **côte** qui domine, car
la règle terre / mer la garde à pleine résolution (environ 38 000 sommets de côte au
120 m et 172 000 au 30 m, quel que soit le seuil). Un lissage ou une simplification du
trait de côte réduirait encore ces maillages.

Points à connaître :

- le seuil n'est **pas une borne stricte** : l'erreur réelle atteint ~1,7 × SEUIL sur
  le MNT (mesuré par `rtin_preview.py`) ;
- à 120 m, le relief est accidenté : en dessous de ~10 m, on garde encore 40 à 80 %
  des triangles ;
- la **normal map** d'un RTIN est calculée sur ses propres triangles
  (`dem_to_normalmap.py --mesh`, étape 4) : celle d'une grille ne convient pas, les
  normales interpolées diffèrent sur les grands triangles ;
- variants `lodN_rtinS_cC` dans `kerguelen.usda` (`build_lods.sh`, variable `RTIN`),
  avec leur normal map ; dans Blender : `build_scene.py -- --lod 30_rtin20_c60`.

### Pas de la côte (`--rtin-coast`)

La règle terre / mer garde la côte au pixel près : au 30 m, plus de 200 000 sommets
pour le seul littoral. `--rtin-coast C` (paramètre `coast_px` de `compute_errors`) ne
force la coupe que des triangles plus grands que C mètres : la côte est décrite avec
un pas de ~C, et les erreurs terre / mer restent dans une bande de cette largeur le
long du littoral. Au 30 m, seuil 20 m (erreurs comptées pixel par pixel contre le MNT
30 m ; les grilles sont données pour comparer) :

| Maillage                     | Sommets   | Mer couverte | Terre perdue |
|------------------------------|----------:|-------------:|-------------:|
| RTIN, côte 30 m (au pixel)   |   468 008 |      1,5 km² |      0,1 km² |
| **RTIN, côte 60 m** (défaut) | **324 010** |     45 km² |      3,5 km² |
| RTIN, côte 120 m             |   261 606 |       123 km² |      7,4 km² |
| RTIN, côte 240 m             |   241 515 |       237 km² |       12 km² |
| RTIN, côte 480 m             |   237 339 |       340 km² |       18 km² |
| grille 60 m                  | 2 081 764 |       103 km² |      2,4 km² |
| grille 120 m                 |   541 938 |       246 km² |      3,6 km² |

À 60 m, la côte est plus fidèle que celle de la grille 60 m, pour 6 fois moins de
sommets que la grille 120 m. Au-delà de 120 m, le gain en sommets devient négligeable.

## 4. Normal map

Détail du relief à 30 m, appliqué à un maillage plus grossier (bake haute → basse
résolution fait en numpy). `build_lods.sh` en fait une par LOD, sauf au LOD 30 où le
maillage porte déjà tout le relief du MNT. À la main : d'abord le MNT à 30 m, même
projection, même emprise :

```bash
gdalwarp -overwrite \
  -t_srs "+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m" \
  -tr 30 30 -te -90000 -85000 90000 110000 \
  -r bilinear -dstnodata -9999 -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES \
  data/processed/kerguelen.vrt data/processed/kerguelen_local_30.tif

python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_120.tif \
  output/kerguelen_normal_30_lod120.png
```

- Espace **tangent**, convention **OpenGL** (vert = +v = nord) : Blender et Godot.
  Dans Maya, régler le bump 2D sur *Tangent Space Normals*.
- Le repère tangent est celui du maillage (T = est, B = nord, N = normale du
  maillage interpolée) : la map ne contient que le détail que le maillage n'a pas.
  Elle n'est donc valable que pour le maillage du même MNT (`lodN` ↔
  `kerguelen_local_N.tif`), avec le même `--exag` (option du script, défaut 1).
  Au LOD 600, elle porte presque tout le relief.
- Mer et nodata : normale plate (0,5 ; 0,5 ; 1).
- Maillage quelconque (RTIN) : `--mesh terrain.usdc`. La normale du maillage n'est
  plus la grille du MNT grossier interpolée en bilinéaire, mais celle des sommets du
  maillage USD, interpolée en barycentrique sur ses triangles (rastérisation numba ;
  polygones de côte en éventail), comme au rendu. Vérifié : sur le maillage grille du
  LOD 120, `--mesh` redonne la normal map bilinéaire à 0,16° près (médiane ; écarts dus
  à la découpe des quads en triangles). Sur `lod30_rtin20_c60`, des rendus Storm
  (`usdrecord`, vues de 10 × 10 km, lumière rasante du nord-ouest) s'écartent de la
  grille 30 m de (luminance moyenne, échelle 0–1) :

  | Zone                             | sans normal map | avec normal map |
  |----------------------------------|----------------:|----------------:|
  | mont Ross (intérieur, glaciers)  |          0,0149 |          0,0016 |
  | Port-aux-Français (côte)         |          0,0018 |          0,0008 |

  Le détail perdu sur les grands triangles revient ; le contour de la côte au pas de
  60 m reste pratiquement celui de la grille 30 m.

```bash
python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_30.tif \
  output/kerguelen_normal_30_lod30_rtin20_c60.png --mesh output/terrain_lod30_rtin20_c60.usdc
```
- Dans Blender, charger l'image en *Non-Color*. Environ 25 s et 3 Go de RAM.
