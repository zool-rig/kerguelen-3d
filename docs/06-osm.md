# 6. OpenStreetMap : noms, glaciers et lacs

![Les noms de lieux OSM sur le relief, au nord-ouest du mont Ross](img/osm/osm_noms.jpg)

*Un carré de 20 km entre le fjord Larose et le mont Ross : sommets, cols, lacs, baies,
tels qu'OpenStreetMap les nomme (les rivières sont omises pour la lisibilité).*

Le MNT donne la forme du relief, pas les noms. **OpenStreetMap** (OSM) apporte trois
choses que rien d'autre ne fournit aux Kerguelen à cette précision :

- **~1 200 toponymes** (sommets, lacs, baies, îles, cabanes…), qui finissent dans l'USD
  ([07-usd.md](07-usd.md)), dans Blender ([08-blender.md](08-blender.md)) et dans Godot
  ([09-godot.md](09-godot.md)) ;
- les **glaciers** (470 km²), imposés comme glace permanente dans la texture ;
- l'**eau douce** (288 km²), ajoutée aux lacs détectés dans le MNT.

Les données OSM sont sous licence ODbL (© contributeurs OpenStreetMap).

## Récupérer les données

`download_osm.sh` interroge l'API **Overpass** (le service de requêtes d'OSM) avec
`scripts/osm/kerguelen.overpassql` (commentée) : tout ce qui porte un nom dans la boîte
de l'archipel, plus tous les glaciers et plans d'eau. Le serveur est partagé : on lance
le téléchargement une fois, pas en boucle.

La requête ramène aussi les membres de grandes relations (les limites de la France,
par exemple) : l'import filtre sur l'emprise de la grille. Elle doit se terminer par
`(._; >;); out body;` (résultat trié par identifiant) : `out skel qt` casse le pilote
OSM de GDAL.

`import_osm.sh` convertit l'extrait en **GeoPackage** reprojeté dans la projection
locale ([01-mnt.md](01-mnt.md)). Le pilote OSM de GDAL lit le fichier en flux et se
prête mal aux requêtes répétées : on convertit une fois, puis on interroge le
GeoPackage en SQL. Les tags sans colonne dédiée sont dans `other_tags`, lus avec
`hstore_get_value(other_tags, …)`. Le script écrit :

| Fichier | Contenu |
|---|---|
| `data/processed/osm/names.csv` | ~1 200 toponymes : nom, type OSM (`peak`, `lake`, `bay`, `island`, `river`…), x, y (projection locale), surface. Un point par objet : `ST_PointOnSurface` pour un polygone (un point garanti à l'intérieur, contrairement au centroïde), milieu pour une rivière |
| `data/processed/osm/spot_heights.csv` | cotes d'altitude (sommets dont le « nom » est un nombre) |
| `data/processed/derived/osm_glaciers.tif` | 1 = glacier (`natural=glacier`), grille 30 m |
| `data/processed/derived/osm_lakes.tif` | 1 = eau douce (`natural=water`, sauf baies, fjords, chenaux…), grille 30 m |

Les deux rasters sont produits par `gdal_rasterize` après `ogr2ogr -t_srs` :
`gdal_rasterize` ne reprojette pas.

## Les toponymes

![Les toponymes OSM, une carte par famille](img/osm/osm_familles.jpg)

Les types OSM sont regroupés en dix **familles** (`FAMILIES` dans `names_to_usd.py`),
qui servent partout ensuite : prims USD, collections Blender, filtres et icônes dans
Godot.

| Famille | Types OSM | Lieux |
|---|---|---|
| `Peaks` | peak, volcano | 220 |
| `Lakes` | lake, pond, lagoon, reservoir, water | 222 |
| `Places` | locality, hamlet, village, town, isolated_dwelling | 214 |
| `Rivers` | river, stream, spring | 195 |
| `Sea` | bay, fjord, channel, strait, detroit, anse | 142 |
| `Islands` | island, islet, archipelago | 84 |
| `Coast` | cape, peninsula, isthmus, beach, shingle, arch, stack | 64 |
| `Relief` | saddle, ridge, valley, cliff, bare_rock, cave_entrance | 39 |
| `Glaciers` | glacier | 29 |
| `Land` | grassland, wetland | 16 |

**Leur altitude** vient du MNT 30 m (interpolation bilinéaire, 0 sur la mer). Aux
Kerguelen, les sommets OSM n'ont pas de tag `ele`. Pour un sommet, on prend le
**maximum du MNT dans un rayon de 300 m** (`PEAK_RADIUS`), car le nœud OSM tombe
rarement pile sur le point haut du MNT. La recherche est limitée à la **cellule de
Voronoï** du sommet : les pixels plus proches de son nœud que de tout autre sommet OSM.
Sans cette limite, une petite butte prendrait le point haut d'un voisin plus haut. La
position, elle, reste celle d'OSM : seule l'altitude vient du MNT.

![Le nœud OSM du mont Ross et le sommet du MNT ; trois buttes voisines et leurs cellules de Voronoï](img/osm/osm_sommet.jpg)

*À gauche, le mont Ross : le point le plus haut du MNT (1 664 m) est à 278 m du nœud
OSM, d'où le rayon de 300 m (avec 200 m, le sommet était posé à 1 650 m). Le vrai mont
Ross culmine à ~1 850 m : le radar sous-estime les pics étroits ([01-mnt.md](01-mnt.md)).
À droite, trois buttes côtières à 300–450 m l'une de l'autre : chacune garde son propre
maximum. Sans les cellules, Mont de la Station serait posé à 67 m, sur le flanc de Mont
Magnétique-Nord, au lieu de 31 m.*

**Deux corrections du type OSM** (`KIND_FIX`) : l'Arche des Kerguelen et le Doigt de
Saint Anne, deux rochers côtiers, sont tagués `natural=peak`. Le MNT 30 m ne voit pas un
rocher de cette taille : la recherche prenait la falaise voisine (+97 m et +61 m). Aucune
règle géométrique ne les distingue d'un nœud décalé comme celui du mont Ross (dont le nœud
est lui aussi séparé du sommet par un petit col). Ils passent donc en `Coast` (types
`arch` et `stack`), à l'altitude du MNT au nœud (14 et 23 m).

Sur les 220 sommets, le gain médian sur l'altitude bilinéaire au nœud est de 2,5 m
(au plus 75 m, la Roche Claire, probablement un nœud posé sur un épaulement).
Passer de 200 m à 300 m avec les cellules a changé 27 sommets : 25 gagnent de 0,4 à 32 m
(le mont Ross 14 m), et les 2 buttes qui prenaient le point haut d'un voisin
redescendent (Mont de la Station 49 → 31 m, Petit Petit Pois 40 → 24 m).

Les positions OSM sont-elles fiables ? `compare_osm.py` le vérifie : les 222 sommets
nommés d'OSM tombent tous sur une crête du MNT (TPI 300 m positif, médiane +67 m), et les
2 cotes d'altitude sont à ~20 m du MNT.

## Les glaciers

Les glaciers d'OSM et la règle de neige de la texture ne se recouvrent qu'à moitié
(IoU 0,49) : les langues glaciaires descendent bien plus bas que la limite des neiges.
D'où le choix d'imposer les glaciers OSM comme glace permanente et de réserver la règle
à la neige de saison. Le détail, avec la carte de comparaison, est dans
[05-textures.md](05-textures.md#la-neige-et-les-glaciers).

## Les lacs

![Lacs du MNT contre eau douce OSM sur un carré de 12 km](img/osm/osm_lacs.jpg)

*Le carré de 12 km le plus riche en lacs, au centre de l'île. Les lacs du MNT (8 voisins
à la même altitude, [01-mnt.md](01-mnt.md)) sont presque tous dans OSM ; OSM en ajoute
de petits, et un liseré sur les rives.*

Sur toute l'île, OSM compte 288 km² d'eau douce, contre 192 km² détectés dans le MNT ;
IoU 0,64, précision 98 % (presque tous nos lacs sont réels), rappel 65 % (il nous en
manque un tiers : des mares, et des lacs que Copernicus n'a pas aplanis). Le masque
d'eau de la texture prend donc l'**union** des deux : l'eau passe de 2,7 % à 3,6 % de
la terre.

## Les noms dans l'USD

`names_to_usd.py` écrit `output/kerguelen_names.usda` : un `Xform` par lieu, rangé par
famille sous `/Kerguelen/Names/<Famille>/<Nom>`. `assemble_usd.py` le référence dans la
racine ([07-usd.md](07-usd.md)).

- **Position** : `xformOp:translate` = (x, altitude, −y), dans les mêmes axes que le
  terrain, exagération ×1.
- **Nom** : le prim porte un nom ASCII (`Anse_de_l_Antarctique`, suffixe `_2` en cas de
  doublon dans une famille) ; le vrai nom, accents compris, est dans `displayName`
  (usdview, Maya) et dans l'attribut `kerguelen:name`.
- **Attributs** `kerguelen:` : `name`, `kind` (type OSM), `elevation` (m), `areaKm2`
  (0 pour un point ou une rivière), `osm` (identifiant, par exemple `node/3670799213`).

## Commandes

```bash
scripts/download_osm.sh          # une fois (~50 Mo, ~40 s ; serveur partagé)
scripts/import_osm.sh            # GeoPackage, names.csv, rasters glaciers et lacs (~3 s)
python scripts/compare_osm.py    # comparaisons ci-dessus, n'écrit rien
python scripts/names_to_usd.py   # → output/kerguelen_names.usda (~1 s)
python scripts/assemble_usd.py   # référence /Kerguelen/Names dans la racine
```

Si `download_osm.sh` échoue avec une erreur 502, 504 ou 429, c'est le serveur Overpass
qui est saturé : voir [installation.md](installation.md).

Les figures de cette page : `python scripts/doc_figures.py osm_noms osm_familles
osm_sommet osm_lacs`.

---

[← 5. La texture](05-textures.md) · [Sommaire](README.md) · [7. L'USD →](07-usd.md)
