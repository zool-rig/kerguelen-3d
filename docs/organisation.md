# Organisation du dépôt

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
├── docs/                        # documentation détaillée (index : docs/README.md)
├── godot/                       # projet Godot 4.7 (étape 10)
│   ├── main.tscn                # ciel, soleil, mer, terrain, caméra
│   ├── scripts/fly_camera.gd    # caméra libre
│   ├── scripts/hud.gd           # HUD (F3)
│   ├── scripts/place_labels.gd  # noms de lieux (Label3D + icône par famille)
│   ├── scripts/legend_bar.gd    # barre des familles (icône, œil)
│   ├── scripts/help_panel.gd    # aide des commandes (F1)
│   ├── scripts/key_names.gd     # nom lisible des touches d'une action (KeyNames)
│   ├── scripts/places_menu.gd   # menu des lieux (Tab) : recherche, filtres par famille
│   ├── scripts/marker.gd        # marqueur d'un lieu (PlaceMarker) : colonne + pointe animée
│   ├── scripts/utils.gd         # fold : minuscules sans accents pour la recherche
│   ├── shaders/                 # marker_beam, marker_pin (shaders du marqueur)
│   ├── assets/terrain/          # .glb exporté par export_gltf.py (non versionné)
│   └── assets/icons/            # icônes des familles, make_icons.py (non versionné)
├── references/                  # images satellite pour comparer à l'œil (non versionnées)
├── scenes/
│   └── kerguelen.blend          # scène Blender (générée par build_scene.py, non versionnée)
├── scripts/
│   ├── build_all.sh             # construit tout (venv, téléchargements, chaîne complète)
│   ├── check_env.sh             # vérifie GDAL, le venv, Blender, Godot, les données
│   ├── download_data.sh         # télécharge les tuiles Copernicus
│   ├── tif_to_usd.py            # conversion GeoTIFF métrique → maillage USD (grille ou --rtin)
│   ├── rtin.py                  # maillage adaptatif RTIN (erreurs, extraction)
│   ├── rtin_preview.py          # aperçu 2D du RTIN sur un extrait du MNT (matplotlib)
│   ├── build_lods.sh            # MNT, maillage et normal map par LOD, maillages RTIN, puis la racine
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
├── tests/                       # tests pytest (python -m pytest tests -q)
├── requirements.txt
├── CLAUDE.md                    # contexte du projet pour Claude Code
└── README.md
```

Versionnés dans git : `scripts/`, `godot/` (sans les assets générés), la documentation et `requirements.txt`.
Non versionnés (voir `.gitignore`) :

- `data/raw/` : données téléchargées, à ne pas modifier ;
- `data/processed/` et `output/` : régénérés par les scripts ;
- `references/` et `data/raw/TAAF/` : images de tiers, pour usage personnel ;
- `scenes/*.blend` : reconstruits par `scripts/build_scene.py`.
