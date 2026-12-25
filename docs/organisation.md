# Organisation du dépôt

Seuls le code et la documentation sont versionnés. Les données se téléchargent, les
sorties se régénèrent (`scripts/build_all.sh`, voir [l'index](README.md#construction-automatique)).

```
kerguelen-3d/
├── data/                                  # non versionné
│   ├── raw/                               # téléchargé, à ne pas modifier
│   │   ├── copernicus/                    # tuiles Copernicus DEM (WGS 84, degrés), download_data.sh
│   │   ├── osm/                           # extrait OpenStreetMap, download_osm.sh
│   │   ├── modis_landscapes/              # paysages MODIS (à la main), calage de la végétation
│   │   ├── inrae/                         # rapport de classification de la végétation (PDF, à la main)
│   │   ├── faune/                         # données faune, pour la simulation (en pause)
│   │   └── TAAF/                          # exports du serveur cartographique des TAAF (référence visuelle)
│   └── processed/                         # régénéré
│       ├── kerguelen.vrt                  # mosaïque virtuelle des tuiles            → 01
│       ├── kerguelen_local_{30,60,120,600}.tif  # MNT reprojetés, grilles de travail → 01
│       ├── derived/                       # pente, exposition, TPI, côte, lacs, rasters OSM, MODIS → 05, 06
│       └── osm/                           # GeoPackage OSM reprojeté, names.csv      → 06
├── output/                                # non versionné, régénéré
│   ├── kerguelen.usda                     # racine USD : variants lod et textures    → 07
│   ├── kerguelen_names.usda               # toponymes, référencés en /Kerguelen/Names → 06, 07
│   ├── terrain_lod{30,60,120,600}.usdc    # maillages en grille, chargés en payload → 02
│   ├── terrain_lod30_rtin20_c60.usdc      # maillage adaptatif RTIN                  → 03
│   ├── kerguelen_normal_30_<variant>.png  # normal map 16 bits par maillage (sauf LOD 30) → 04
│   ├── kerguelen_{splat,water,albedo}_30.png  # splat map, masque d'eau, albedo     → 05
│   ├── udim/                              # mêmes textures en tuiles UDIM, 10 m et 7,5 m → 05
│   ├── doc_renders/                       # rendus et captures bruts pour la doc (voir plus bas)
│   ├── web_project/                       # copie allégée de godot/ pour l'export web (build_web.sh) → 09
│   ├── web/                               # version web exportée (GitHub Pages)      → 09
│   └── release/                           # archives de la release GitHub (build_release.sh)
├── docs/                                  # documentation (index : docs/README.md)
│   ├── 01-mnt.md … 09-godot.md            # pages, dans l'ordre de lecture
│   ├── glossaire.md, installation.md, organisation.md, sources.md
│   └── img/<page>/                        # figures, régénérées par script (voir plus bas)
├── godot/                                 # projet Godot 4.7                         → 09
│   ├── project.godot                      # réglages, InputMap (touches)
│   ├── main.tscn                          # ciel, soleil, mer, nuages, terrain, caméra, interface
│   ├── export_presets.cfg                 # preset d'export Web (build_web.sh)
│   ├── scripts/fly_camera.gd              # caméra libre, vol vers un lieu (FlyCamera)
│   ├── scripts/camera_utils.gd            # fonctions communes aux caméras (CameraUtils)
│   ├── scripts/terrain_tiles.gd           # terrain par tuiles : sélection, chargement (TerrainTiles)
│   ├── scripts/terrain.gd                 # altitude du sol en tout point (Terrain)
│   ├── scripts/mini_map.gd                # minimap (MiniMap)
│   ├── scripts/hud.gd                     # HUD (F3)
│   ├── scripts/place_labels.gd            # noms de lieux : Label3D + icône (PlaceLabels)
│   ├── scripts/legend_bar.gd              # barre des familles (icône, œil)
│   ├── scripts/help_panel.gd              # aide des commandes (F1)
│   ├── scripts/key_names.gd               # nom lisible des touches d'une action (KeyNames)
│   ├── scripts/places_menu.gd             # menu des lieux (Tab) : recherche, filtres
│   ├── scripts/marker.gd                  # marqueur d'un lieu (PlaceMarker)
│   ├── scripts/utils.gd                   # fold : minuscules sans accents
│   ├── scripts/clouds.gd                  # réglages de la couche de nuages
│   ├── shaders/                           # terrain_tile, sea, clouds, cloud_shadows, marker_beam, marker_pin
│   ├── assets/tiles/                      # quadtree de tuiles du terrain (make_tiles.py) ; non versionné
│   ├── assets/terrain/                    # toponymes (names_to_json.py), distance en mer (sea_to_godot.py), altitudes (dem_to_collision_grid.py), minimap (minimap_texture.py) ; non versionné
│   └── assets/icons/                      # icônes des familles, make_icons.py (non versionné)
├── references/                            # images satellite pour comparer à l'œil (non versionné)
├── scenes/kerguelen.blend                 # scène Blender, build_scene.py (non versionné)
├── scripts/                               # voir le tableau ci-dessous
├── tests/                                 # pytest : python -m pytest tests -q (rtin.py)
├── requirements.txt
├── LICENSE                                # MIT (code) ; données : voir docs/sources.md
└── README.md
```

## Scripts

| Script | Rôle | Page |
|---|---|---|
| `build_all.sh` | construit tout, ne refait que ce qui a changé | [index](README.md#construction-automatique) |
| `check_env.sh` | diagnostic : GDAL, venv, Blender, Godot, données | [installation](installation.md) |
| `download_data.sh` | tuiles Copernicus | [01](01-mnt.md) |
| `build_lods.sh` | MNT, maillages et normal maps par LOD, RTIN, puis la racine USD | [02](02-maillage.md) |
| `tif_to_usd.py` | GeoTIFF métrique → maillage USD (grille ou `--rtin`) | [02](02-maillage.md), [03](03-rtin.md) |
| `rtin.py` | maillage adaptatif RTIN (erreurs, extraction) | [03](03-rtin.md) |
| `rtin_preview.py` | aperçu 2D du RTIN sur un extrait du MNT | [03](03-rtin.md) |
| `dem_to_normalmap.py` | normal map du MNT 30 m pour un maillage (`--mesh` pour un RTIN) | [04](04-normal-map.md) |
| `derive_layers.sh`, `derive_layers.py` | couches dérivées : pente, exposition, TPI, côte, distance en mer, lacs | [05](05-textures.md) |
| `splat.py` | règles → splat map et masque d'eau (`PARAMS`) | [05](05-textures.md) |
| `splat_to_albedo.py` | splat map + palette → albedo | [05](05-textures.md) |
| `hires_textures.py` | mêmes règles sur couches sur-échantillonnées → UDIM | [05](05-textures.md) |
| `import_modis.sh`, `calibrate_veg.py` | paysages MODIS, calage de la limite de végétation | [05](05-textures.md) |
| `download_osm.sh`, `osm/kerguelen.overpassql` | extrait OSM via Overpass | [06](06-osm.md) |
| `import_osm.sh` | OSM → GeoPackage, toponymes, rasters glaciers et lacs | [06](06-osm.md) |
| `compare_osm.py` | compare neige, lacs et sommets à OSM | [06](06-osm.md) |
| `names_to_usd.py` | toponymes → prims USD posés sur le relief | [06](06-osm.md) |
| `assemble_usd.py` | racine USD : variantSets, payloads, matériau, noms | [07](07-usd.md) |
| `build_scene.py` (bpy) | reconstruit la scène Blender | [08](08-blender.md) |
| `export_gltf.py` (bpy) | USD → glTF (le jeu ne s'en sert plus) | [09](09-godot.md) |
| `names_to_json.py` | toponymes de l'USD → JSON pour Godot | [09](09-godot.md) |
| `make_icons.py` (PySide6) | icônes des familles de toponymes pour Godot | [09](09-godot.md) |
| `sea_to_godot.py` | distance en mer → texture de la mer pour Godot | [09](09-godot.md) |
| `make_tiles.py` | MNT 30 m + albedo 7,5 m → quadtree de tuiles et masque de côte pour Godot | [09](09-godot.md) |
| `minimap_texture.py` | MNT, glaciers, lacs, distance en mer → carte de la minimap | [09](09-godot.md) |
| `dem_to_collision_grid.py` | MNT 30 m → grille d'altitudes pour Godot (int16, décimètres) | [09](09-godot.md) |
| `build_web.sh` | export web du projet Godot (copie allégée, sans threads) | [09](09-godot.md) |
| `web_preview.py` | image d'aperçu des liens (Open Graph) pour la version web et le dépôt | [09](09-godot.md) |
| `build_release.sh` | archives de la release : USD, Blender, jeu Linux et Windows | ci-dessous |

## Figures de la documentation

Toutes les images de `docs/img/` se régénèrent. Les rendus et captures bruts passent par
`output/doc_renders/` (non versionné), puis `doc_figures.py` les recadre, les assemble
et les compresse (JPG qualité 85 pour les images, PNG 256 couleurs pour les schémas,
WebP pour l'animation du README).

| Script | Produit | Lancement |
|---|---|---|
| `doc_figures.py` (matplotlib) | toutes les figures finales : cartes, schémas, assemblages | `python scripts/doc_figures.py [noms…]` (`--list` pour la liste) |
| `doc_renders.py` (bpy) | rendus Cycles des pages maillage, RTIN, normal map | `blender -b --python scripts/doc_renders.py [-- noms…]` |
| `doc_screens.py` (bpy) | captures de l'interface Blender | `blender --factory-startup --python scripts/doc_screens.py` |
| `doc_godot.gd` (SceneTree) | captures du projet Godot | `godot --path godot -s "$PWD/scripts/doc_godot.gd"` |
| `doc_godot_video.gd` (SceneTree) | images du vol animé du README | voir son en-tête ou [09-godot.md](09-godot.md#les-images-de-cette-page) (`--write-movie`) |
| `storm_render` (dans `doc_figures.py`) | rendus Storm de la racine USD | via `usdrecord` d'OpenUSD (`USD_ROOT`, défaut `~/usd_root`) |

`doc_screens.py` et `doc_godot.gd` ouvrent une vraie fenêtre (il faut un écran), qui se
ferme seule. Chaque page indique à sa fin la commande qui refait ses figures.

## Release

`scripts/build_release.sh [VERSION]` (après `build_all.sh all`) écrit dans
`output/release/` quatre archives, chacune avec `LICENSE` et `ATTRIBUTION.txt` (sources
des données et licences, dont l'ODbL des toponymes) :

- `kerguelen-usd-VERSION.zip` : `kerguelen.usda` et tout ce qu'il référence (le script
  vérifie chaque chemin `@./…@`) ;
- `kerguelen-blender-VERSION.zip` : la scène, textures empaquetées dans le `.blend` ;
- `kerguelen-godot-{linux,windows}-VERSION.zip` : exports du projet Godot (presets
  `Linux` et `Windows` de `godot/export_presets.cfg`, sans les `.glb`).

Publication : `gh release create VERSION output/release/*.zip --notes-file …`.

## Versionné ou non

Versionnés : `scripts/`, `tests/`, `godot/` (sans les assets générés), `docs/` (figures
comprises), `requirements.txt`, `README.md`, `LICENSE`.

Non versionnés (voir `.gitignore`) :

- `data/raw/` : données téléchargées, à ne pas modifier ;
- `data/processed/` et `output/` : régénérés par les scripts ;
- `references/` et `data/raw/TAAF/` : images de tiers, pour usage personnel ;
- `scenes/*.blend` : reconstruits par `build_scene.py` ;
- `godot/.godot/`, `godot/assets/tiles/`, `godot/assets/terrain/`, `godot/assets/icons/` :
  cache d'import et assets générés.
