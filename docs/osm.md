# 8. OpenStreetMap : toponymes, glaciers, lacs

Toutes les commandes se lancent depuis la racine du dépôt.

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

## Toponymes dans l'USD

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
