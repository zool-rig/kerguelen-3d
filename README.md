# Kerguelen : MNT → maillage USD

Construction d'un maillage 3D (USD) des îles Kerguelen à partir des tuiles
Copernicus DEM GLO-30 (pixel d'environ 30 m), avec normal map et texture procédurale
(neige, roche, éboulis, végétation, lacs) calée sur des données réelles.

Le dépôt ne contient que le code et la documentation : les données brutes se
téléchargent (voir « Installation »), tout le reste se régénère avec les scripts.

## Organisation

```
kerguelen/
├── data/
│   ├── raw/
│   │   ├── copernicus/          # tuiles Copernicus DEM d'origine (WGS 84, degrés)
│   │   │   └── Copernicus_DSM_COG_10_S{49,50}_00_E0{68,69,70}_00_DEM.tif
│   │   ├── inrae/               # rapport de classification de la végétation (PDF)
│   │   ├── modis_landscapes/    # 5 paysages radiométriques MODIS (shapefile + ACP NDVI)
│   │   ├── osm/                 # extrait OpenStreetMap (download_osm.sh)
│   │   └── TAAF/                # exports PNG du serveur cartographique des TAAF (référence visuelle)
│   └── processed/
│       ├── kerguelen.vrt        # mosaïque virtuelle des 5 tuiles (pointe vers ../raw/copernicus/)
│       ├── kerguelen_local_120.tif  # MNT reprojeté en mètres, pixel de 120 m (maillage)
│       ├── kerguelen_local_30.tif   # même emprise, pixel de 30 m (normal map, texture)
│       ├── derived/                 # couches dérivées du MNT 30 m (pente, exposition, TPI…)
│       └── osm/                     # OSM reprojeté (GeoPackage), toponymes (names.csv)
├── output/
│   ├── kerguelen.usda           # USD racine : variantSets lod et textures (assemble_usd.py)
│   ├── kerguelen_names.usda     # toponymes OSM, référencés en /Kerguelen/Names (names_to_usd.py)
│   ├── terrain_lod{30,60,120,600}.usdc       # maillages, chargés en payload
│   ├── kerguelen_normal_30_lod{60,120,600}.png  # normal map 16 bits par maillage
│   ├── kerguelen_splat_30.png   # splat map RGBA : neige, roche, éboulis, végétation
│   ├── kerguelen_water_30.png   # masque d'eau des lacs, bords adoucis
│   ├── kerguelen_albedo_30.png  # couleur de base sRGB, 6000 × 6500
│   └── udim/                    # albedo, eau, splat à 7,5 m en tuiles UDIM (hires_textures.py)
├── godot/                       # projet Godot 4.7 (étape 10)
│   ├── main.tscn                # ciel, soleil, mer, terrain, caméra
│   ├── scripts/fly_camera.gd    # caméra libre
│   ├── scripts/hud.gd           # HUD (F3)
│   ├── scripts/place_labels.gd  # noms de lieux (Label3D + icône par famille)
│   ├── scripts/legend_bar.gd    # barre des familles (icône, œil, touche)
│   ├── assets/terrain/          # .glb exporté par export_gltf.py (non versionné)
│   └── assets/icons/            # icônes des familles, make_icons.py (non versionné)
├── references/                  # images satellite pour comparer à l'œil (non versionnées)
├── scenes/
│   └── kerguelen.blend          # scène Blender (générée par build_scene.py, non versionnée)
├── scripts/
│   ├── download_data.sh         # télécharge les tuiles Copernicus
│   ├── tif_to_usd.py            # conversion GeoTIFF métrique → maillage USD
│   ├── build_lods.sh            # MNT, maillage et normal map par LOD, puis la racine
│   ├── assemble_usd.py          # USD racine : variantSets, payloads, matériau, noms
│   ├── export_gltf.py           # USD → glTF pour Godot (dans Blender)
│   ├── make_icons.py            # icônes des familles de toponymes (QPainter) pour Godot
│   ├── names_to_usd.py          # toponymes OSM → prims USD posés sur le relief
│   ├── dem_to_normalmap.py      # normal map du MNT 30 m pour le maillage 120 m
│   ├── derive_layers.sh         # couches dérivées (GDAL), appelle derive_layers.py
│   ├── derive_layers.py         # northness / eastness, TPI multi-échelle
│   ├── splat.py                 # règles → splat map (4 classes)
│   ├── splat_to_albedo.py       # splat map + palette → albedo
│   ├── hires_textures.py        # mêmes règles sur couches sur-échantillonnées → UDIM 7,5 m
│   ├── import_modis.sh          # paysages MODIS → grille de travail
│   ├── calibrate_veg.py         # calibre la limite de végétation sur la verdure MODIS
│   ├── build_scene.py           # reconstruit la scène Blender (bpy)
│   ├── download_osm.sh          # extrait OSM via Overpass (requête : osm/kerguelen.overpassql)
│   ├── import_osm.sh            # OSM → GeoPackage, toponymes, rasters glaciers / lacs
│   └── compare_osm.py           # compare neige, lacs et sommets à OSM
├── requirements.txt
├── CLAUDE.md                    # contexte du projet pour Claude Code
└── README.md
```

Versionnés dans git : `scripts/`, la documentation et `requirements.txt`.
Non versionnés (voir `.gitignore`) :

- `data/raw/` : données téléchargées, à ne pas modifier ;
- `data/processed/` et `output/` : régénérés par les commandes ci-dessous ;
- `references/` et `data/raw/TAAF/` : images de tiers, pour usage personnel ;
- `scenes/*.blend` : reconstruits par `scripts/build_scene.py`.

## Installation

```bash
uv venv && uv pip install -r requirements.txt      # ou : python -m venv .venv && pip install -r requirements.txt
source .venv/bin/activate
scripts/download_data.sh                           # tuiles Copernicus (~42 Mo)
scripts/download_osm.sh                            # extrait OpenStreetMap (~50 Mo, ~40 s)
```

Il faut aussi les outils en ligne de commande GDAL ≥ 3.8 (`gdalbuildvrt`, `gdalwarp`,
`gdaldem`, `gdal_calc.py`, `gdal_proximity.py`, `gdal_sieve.py`, `gdal_rasterize`,
`ogr2ogr`).

Les deux jeux de Recherche Data Gouv bloquent les téléchargements automatiques : les
récupérer à la main dans un navigateur.

- `data/raw/modis_landscapes/` : tous les fichiers de https://doi.org/10.57745/2E1IKK
  (nécessaire pour l'étape 7) ;
- `data/raw/inrae/` : le PDF de https://doi.org/10.57745/BIZOOT (documentation des
  classes de végétation, pas utilisé par les scripts).

## Chaîne de traitement

Toutes les commandes se lancent depuis la racine du dépôt.

### 1. Mosaïque des tuiles

```bash
cd data/processed
gdalbuildvrt kerguelen.vrt ../raw/copernicus/*.tif
cd ../..
```

Le VRT stocke des chemins relatifs à son propre emplacement : il doit rester
dans `data/processed/`, sinon il faut le régénérer.

### 2. Reprojection en mètres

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

### 3. Maillages USD et LOD

```bash
scripts/build_lods.sh            # LOD 30, 60, 120, 600 m (~1 min 30, 3,8 Go de RAM max)
scripts/build_lods.sh 60 600     # seulement certains LOD ; -f pour tout recalculer
```

Pour chaque résolution N, `build_lods.sh` reprojette le MNT depuis le `.vrt`
(`kerguelen_local_N.tif`), construit le maillage (`tif_to_usd.py` →
`output/terrain_lodN.usdc`) et sa normal map (étape 4), puis écrit la racine
`output/kerguelen.usda` (`assemble_usd.py`) :

```
/Kerguelen                 defaultPrim
  variantSet lod      = lod30 | lod60 | lod120 (défaut) | lod600
  variantSet textures = tex30m (défaut) | tex10m | tex7m5    (selon les fichiers présents)
  Terrain                  payload @./terrain_lodN.usdc@</Kerguelen/terrain> (variant lod)
    kerguelen:resolution   N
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

### 4. Normal map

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
- Dans Blender, charger l'image en *Non-Color*. Environ 25 s et 3 Go de RAM.

### 5. Couches dérivées (entrées de la texture procédurale)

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

### 6. Splat map et albedo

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

#### Textures haute résolution (UDIM)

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

### 7. Référence de végétation : paysages MODIS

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

### 8. OpenStreetMap : toponymes, glaciers, lacs

```bash
scripts/download_osm.sh        # une fois (serveur Overpass partagé : ne pas lancer en boucle)
scripts/import_osm.sh          # ~3 s
python scripts/compare_osm.py  # n'écrit rien
```

La requête Overpass (`scripts/osm/kerguelen.overpassql`, commentée) prend tout ce qui
porte un nom dans la boîte de l'archipel, plus tous les glaciers et plans d'eau. Elle
ramène aussi les membres de grandes relations (limites de la France…) : l'import filtre
sur l'emprise de la grille.

`import_osm.sh` convertit l'extrait en GeoPackage reprojeté (le pilote OSM de GDAL lit
en flux : on convertit une fois, puis on interroge le GeoPackage en SQL, avec
`hstore_get_value(other_tags, …)` pour les tags sans colonne), puis écrit :

| Fichier | Contenu |
|---|---|
| `data/processed/osm/names.csv` | ~1 200 toponymes : nom, type (`peak`, `lake`, `bay`, `island`, `river`…), x, y (tmerc), surface. Un point par objet : `ST_PointOnSurface` pour les polygones, milieu pour les rivières |
| `data/processed/osm/spot_heights.csv` | cotes d'altitude (sommets dont le « nom » est un nombre) |
| `data/processed/derived/osm_glaciers.tif` | 1 = glacier (`natural=glacier`), grille 30 m |
| `data/processed/derived/osm_lakes.tif` | 1 = eau douce (`natural=water` sauf baies, fjords, chenaux…), grille 30 m |

Résultats de `compare_osm.py` (OSM du 5 décembre 2026) :

- **Position** : les 222 sommets nommés tombent tous sur une crête du MNT (TPI 300 m > 0,
  médiane +67 m) ; les 2 cotes d'altitude sont à ~20 m du MNT.
- **Glaciers** : 470 km² dans OSM contre 548 km² pour la règle de neige seule ; IoU 0,49,
  précision 61 %, rappel 72 % (avant que le fellfield s'efface sous la neige, la règle
  donnait 321 km², IoU 0,46, rappel 53 %). Les glaciers OSM descendent bas (p5 327 m, médiane 737 m) :
  la limite des neiges manque les langues glaciaires. D'où les glaciers OSM imposés comme
  glace permanente dans la splat map (étape 6).
- **Lacs** : 288 km² d'eau douce dans OSM contre 192 km² détectés dans le MNT ; IoU 0,64,
  précision 98 %, rappel 65 %. Nos lacs sont réels, mais il en manque (mares, lacs
  non aplanis dans le MNT). Le masque d'eau de l'étape 6 prend donc l'union des deux
  (2,7 % → 3,6 % de la terre).

#### Toponymes dans l'USD

```bash
python scripts/names_to_usd.py   # → output/kerguelen_names.usda (~1 s)
python scripts/assemble_usd.py   # ajoute la référence /Kerguelen/Names à la racine
```

Un `Xform` par lieu, rangé par famille sous `/Kerguelen/Names` :

| Famille | Types OSM | Lieux |
|---|---|---|
| `Peaks` | peak, volcano | 222 |
| `Lakes` | lake, pond, lagoon, reservoir, water | 222 |
| `Places` | locality, hamlet, village, town, isolated_dwelling | 214 |
| `Rivers` | river, stream, spring | 195 |
| `Sea` | bay, fjord, channel, strait, detroit, anse | 142 |
| `Islands` | island, islet, archipelago | 84 |
| `Coast` | cape, peninsula, isthmus, beach, shingle | 62 |
| `Relief` | saddle, ridge, valley, cliff, bare_rock, cave_entrance | 39 |
| `Glaciers` | glacier | 29 |
| `Land` | grassland, wetland | 16 |

- **Position** : `xformOp:translate` = (x, altitude, −y), mêmes axes que le terrain.
  L'altitude est lue dans le MNT 30 m (bilinéaire, 0 sur la mer) ; pour un sommet, c'est
  le maximum dans un rayon de 200 m, car le nœud OSM tombe rarement pile sur le point haut
  (Mont Ross : ~280 m d'écart). Le MNT plafonne à 1 664 m (Mont Ross, ~1 850 m en
  réalité : le radar sous-estime le sommet). Exagération ×1.
- **Nom** : le prim porte un nom ASCII (`Anse_de_l_Antarctique`, suffixe `_2` en cas de
  doublon dans une famille) ; le vrai nom est dans `displayName` (usdview, Maya) et dans
  l'attribut `kerguelen:name`.
- **Attributs** `kerguelen:` : `name`, `kind` (type OSM), `elevation` (m), `areaKm2`
  (0 pour un point ou une rivière), `osm` (identifiant).
- Dans Blender, chaque lieu devient un Empty (attributs en propriétés personnalisées).

### 9. Scène Blender

```bash
blender -b --python scripts/build_scene.py                       # écrit scenes/kerguelen.blend (~4 s)
blender -b --python scripts/build_scene.py -- --lod 60           # maillage 60 m (défaut 120)
blender -b --python scripts/build_scene.py -- --textures tex10m  # albedo et eau en UDIM 10 m
blender -b --python scripts/build_scene.py -- --names Peaks,Lakes # noms visibles (défaut Peaks,Places ; all, none)
blender --python scripts/build_scene.py                          # ouvre la scène sans l'écrire
```

`--udim 3` / `--udim 4` sont des raccourcis pour `--textures tex10m` / `tex7m5`.

Part d'une scène vide et importe `kerguelen.usda` avec les variants demandés : maillage
(normales du fichier importées comme normales personnalisées) et matériau
UsdPreviewSurface. L'import de Blender 5.3 traduit tout le matériau : UDIM,
jeux d'UV `st_xF` → *UV Map*, scale / bias → *Multiply Add*, normal map → *Normal Map*
(sur `st`, l'UV active, qui sert aussi aux tangentes).
Le script n'ajoute que ce que l'USD ne décrit pas : filtrage bicubique des textures
(*Cubic*, moins de marches vues de près ; l'import les laisse en *Linear*), un soleil
rasant venant du nord-ouest, un World bleu-gris faible, un clipping de 1 m à 500 km et
une vue cadrée sur l'île (shading laissé en *Solid* : *Material Preview* charge toutes
les textures à l'ouverture). Réécrit `scenes/kerguelen.blend` : faire les réglages durables
dans le script plutôt que dans le `.blend`.

**Toponymes** : chaque lieu de `/Kerguelen/Names` devient un Empty qui porte son vrai nom
(`kerguelen:name`, accents compris ; doublon → `.001`), précédé d'une icône par famille
(⛰ sommets, ❄ glaciers, 🏞 relief, 🏝 îles, 🏖 côte, ⚓ mer, 💧 lacs, 〰 rivières, 🏠 lieux
habités, 🌿 milieux ; monochromes, Blender embarquant Noto Emoji), et l'affiche dans le viewport
(*Object › Viewport Display › Name*). Les Empties de famille de l'USD, tous à l'origine,
sont remplacés par des collections (`Names › Peaks`, `Lakes`…) : c'est le « contrôleur »
de visibilité. Dans l'Outliner, l'œil d'une collection montre ou cache une famille,
Ctrl + clic l'isole, l'œil de `Names` coupe toutes les étiquettes. Visibles à l'ouverture :
`--names` (défaut `Peaks,Places`). Les lignes de relation sont masquées (*Overlays*).

L'import USD de Blender ne permet pas de choisir un variant : le script importe un
calque temporaire qui sous-calque `kerguelen.usda` et ne change que la sélection
(`over "Kerguelen" (variants = {string lod = "lod60" …})`). Au LOD 30, l'import prend
~10 s et 3,7 Go de RAM, sans normal map.

### 10. Projet Godot

```bash
blender -b --python scripts/export_gltf.py               # → godot/assets/terrain/kerguelen_lod120.glb (81 Mo, ~15 s)
blender -b --python scripts/export_gltf.py -- --lod 600  # maillage léger pour tester
godot --path godot                                       # lance la scène (godot -e --path godot : éditeur)
```

Godot (4.7) n'importe pas l'USD : `export_gltf.py` fait lire `kerguelen.usda` par
Blender (même import que `build_scene.py`, variant `tex30m`) puis écrit un `.glb` :

- **maillage** du LOD avec ses normales et le seul jeu d'UV `st` (glTF ne connaît pas
  l'UDIM : `st_x3` / `st_x4` sont retirées) ;
- **matériau** : albedo, normal map, et rugosité en texture *metallicRoughness*
  (G = rugosité, calculée depuis le masque d'eau : glTF n'a pas de *Multiply Add*) ;
- **toponymes** : un nœud par lieu (`Names/Peaks/Mont_Ross`), attributs `kerguelen:*` en
  *extras* glTF, que Godot range dans les métadonnées du nœud :
  `node.get_meta("extras")["kerguelen:name"]` ;
- **repère** : la rotation Y-up → Z-up de l'import est figée dans les données ; dans Godot,
  X est, Y haut, −Z nord, 1 unité = 1 m, comme l'USD. Les coordonnées vont jusqu'à
  ~100 km : en float32, la précision reste sous le centimètre.

Le `.glb` et le cache `godot/.godot/` ne sont pas versionnés. La scène `godot/main.tscn` :
ciel procédural, soleil rasant du nord-ouest (comme dans Blender), brouillard léger
(perspective aérienne), mer (plan à 0,5 m, sous le trait de côte à 1 m), caméra à 40 km
d'altitude au sud de l'île, `far` = 1 000 km (l'horizon est à ~700 km vu de 40 km).

#### Caméra libre (`godot/scripts/fly_camera.gd`)

Commandes : souris pour regarder, Z Q S D pour avancer et se décaler (touches physiques
W A S D : la même position sur AZERTY et QWERTY), Espace / Maj pour monter et descendre,
molette pour la vitesse (5 m/s à 50 km/s), Échap pour rendre la souris, clic pour la
reprendre. Altitude bornée entre 2 m et 100 km, tangage à ±89°.

Repères qui ont servi à l'écrire :

- **Souris** : `Input.mouse_mode = Input.MOUSE_MODE_CAPTURED` dans `_ready()`. Dans
  `_unhandled_input`, un `InputEventMouseMotion` donne `event.relative` (pixels) : lacet
  sur `rotation.y`, tangage sur `rotation.x` borné à ±89° (`clampf`). L'ordre d'Euler par
  défaut de Godot est YXZ : les deux angles restent indépendants, sans roulis.
- **Clavier** : `Input.is_physical_key_pressed(KEY_W)` lit la *position* de la touche :
  W, A, S, D sur un clavier QWERTY donnent Z, Q, S, D sur AZERTY. Construire une direction
  locale (x, y, z), puis la passer dans le repère de la caméra : `global_basis * dir`.
- **Vitesse** : l'île fait 180 km, une vitesse fixe ne va pas. Molette pour la multiplier
  (`InputEventMouseButton`, `MOUSE_BUTTON_WHEEL_UP` / `DOWN`), Maj pour accélérer, ou
  une vitesse proportionnelle à l'altitude (`max(20.0, position.y)`).
- **Échap** pour rendre la souris (`MOUSE_MODE_VISIBLE`), clic pour la reprendre.

#### HUD (`godot/scripts/hud.gd`)

Affiché par défaut, F3 pour le masquer (action `toggle_hud`). Rafraîchi toutes les 0,2 s :
FPS, vitesse (m/s, km/h) et multiplicateur, altitude, position est / nord en km dans la
projection locale, latitude / longitude, lieu le plus proche et sa distance.

- **Lat / lon** : inverse de la Transverse Mercator sphérique, avec les rayons de courbure
  de l'ellipsoïde à −49,35° (M = 6 372 236,8 m, N = 6 390 461,7 m) :
  `D = φ0 + y/M`, `lat = asin(sin D / cosh(x/N))`, `lon = λ0 + atan2(sinh(x/N), cos D)`.
  Écart inférieur à 15 m avec GDAL sur toute l'emprise.
- **Lieu le plus proche** : les toponymes sont collectés une fois dans `_ready()` (nœuds
  portant `kerguelen:name` dans `get_meta("extras")`), en (x, −z) comme la caméra ; recherche
  linéaire à la distance horizontale.

#### Noms de lieux (`godot/scripts/place_labels.gd`)

```bash
.venv/bin/python scripts/make_icons.py   # → godot/assets/icons/<Famille>.png (PySide6, ~1 s)
```

`make_icons.py` dessine au `QPainter` une pastille par famille (disque de la couleur de la
famille, pictogramme blanc) ; les couleurs sont dans `COLORS`, et le script les affiche en
GDScript (`FAMILY_COLORS`). À lancer avant d'ouvrir le projet Godot.

`place_labels.gd` parcourt les nœuds du `.glb` qui portent `kerguelen:name` dans leurs
extras et ajoute, sur un ancrage remonté de 30 m (les lieux sont posés sur le MNT 30 m, le
maillage est en 120 m), un `Sprite3D` (icône) et un `Label3D` (nom, blanc à contour sombre)
juste au-dessus. Les deux sont en `billboard` et `fixed_size` (taille constante à l'écran) ;
le décalage du texte se déduit des `pixel_size` et de la taille de l'icône. La famille vient
de `kerguelen:kind` (`FAMILY_OF_KIND`, copie de `FAMILIES` de `names_to_usd.py`), la
distance d'affichage de `LABEL_DISTANCE_BY_FAMILY` (de 60 km pour les îles à 6 km pour les
rivières ; distance 3D, l'altitude de la caméra compte), avec un fondu sur 30 % de la
distance (`visibility_range_end_margin`, en mètres).

Distance des sommets selon l'altitude (`peak_distance`) : interpolation de 5 km à 200 m
jusqu'à 60 km à 1 400 m, avec une puissance 1,5 pour écraser les sommets moyens (17 des
222 sommets visibles à 40 km ou plus).

Affichage par famille : chaque famille a son `Node3D` sous `Locations` ; F2 cache tout
(nœud parent, l'état des familles est conservé), la rangée des chiffres une famille
(touches physiques, `&` à `à` sur AZERTY) :

| `&` | `é` | `"` | `'` | `(` | `-` | `è` | `_` | `ç` | `à` |
|---|---|---|---|---|---|---|---|---|---|
| Peaks | Islands | Glaciers | Sea | Places | Coast | Lakes | Relief | Rivers | Land |

`legend_bar.gd` affiche en haut à droite une case par famille (icône, œil ouvert/fermé,
touche lue dans l'`InputMap` et traduite selon la disposition du clavier avec
`DisplayServer.keyboard_get_label_from_physical`), estompée quand F2 cache tout. Elle
écoute les signaux `family_visibility_changed` et `all_visibility_changed` de
`PlaceLabels` et se masque avec le HUD (F3). `make_icons.py` génère aussi
`eye_open.png` et `eye_closed.png`.

## Source des données

Copernicus DEM GLO-30, © DLR e.V. 2010-2014 et © Airbus Defence and Space GmbH
2014-2018, fourni dans le cadre du programme Copernicus.

Classification de la végétation des îles Kerguelen, version 6.0 : Fourcy D., Lebouvier M.,
Chapuis J.-L. (2023), INRAE / Recherche Data Gouv, doi:10.57745/BIZOOT, licence
Etalab 2.0. Rapport PDF (typologie de 53 classes), dans `data/raw/inrae/`.

Five Radiometric Landscapes of Kerguelen Islands : Lemettais L., Masson E., Fourcy D.
et al. (2025), Recherche Data Gouv, doi:10.57745/2E1IKK, accès ouvert (licence exacte à
vérifier sur la page du jeu). MODIS MOD13Q1 NDVI 250 m, 2003-2022.

OpenStreetMap : © contributeurs OpenStreetMap, données sous licence ODbL
(https://www.openstreetmap.org/copyright). Toponymes, glaciers et plans d'eau.

Images de référence dans `references/` (NASA, Google Maps) et exports du serveur
cartographique des TAAF dans `data/raw/TAAF/` (© contributeurs OpenStreetMap, SRTM,
TAAF ; style OpenTopoMap CC BY-SA) : utilisés seulement pour comparer à l'œil, ni
versionnés ni redistribués.
