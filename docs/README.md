# Documentation

![Schéma du pipeline : des sources de données aux logiciels, avec la page de chaque bloc](img/index/pipeline.png)

Les pages sont numérotées dans l'ordre de lecture : chacune s'appuie sur les
précédentes, et chacune commence par le résultat en image. Le numéro de chaque bloc du
schéma est celui de sa page.

| Page | Question | Contenu |
|---|---|---|
| [01-mnt.md](01-mnt.md) | D'où vient le relief ? | Copernicus, projection locale, emprise et grilles, défauts du MNT |
| [02-maillage.md](02-maillage.md) | Comment le MNT devient un maillage ? | sommets et UV, découpe de la côte, LOD |
| [03-rtin.md](03-rtin.md) | Comment simplifier sans perdre le relief ? | triangles coupés en deux, erreur, passes 1 et 2, côte, gains |
| [04-normal-map.md](04-normal-map.md) | Comment remettre le détail perdu ? | principe, espace tangent, une map par maillage, RTIN (`--mesh`) |
| [05-textures.md](05-textures.md) | Comment colorer l'île ? | couches dérivées, règles, splat map, albedo, calage (neige, MODIS), UDIM |
| [06-osm.md](06-osm.md) | Où sont les noms, glaciers et lacs ? | récupération (Overpass, GeoPackage), toponymes et familles, altitude des sommets, glaciers, lacs, noms dans l'USD |
| [07-usd.md](07-usd.md) | Comment tout est rangé dans l'USD ? | racine, variants et payloads, matériau UsdPreviewSurface, UDIM, conventions |
| [08-blender.md](08-blender.md) | Comment s'en servir dans Blender ? | scène reconstruite par script, ce que l'import USD traduit, noms et Outliner, variants |
| [09-godot.md](09-godot.md) | Comment se balader dans Godot ? | export glTF, scène, mer et nuages, commandes, noms de lieux, menu et vol, repères d'implémentation |

Annexes :

| Page | Contenu |
|---|---|
| [installation.md](installation.md) | GDAL, environnement Python, téléchargement des données, dépannage, `build_all.sh` |
| [organisation.md](organisation.md) | arborescence du dépôt, fichiers versionnés ou non, scripts des figures |
| [sources.md](sources.md) | sources et licences des données |

## Construction automatique

```bash
scripts/build_all.sh [-f] [usd|udim|blender|godot|all]     # défaut : usd
```

| Cible | Ce qui est construit | Pages |
|---|---|---|
| `usd` | venv, téléchargements, MNT, maillages, normal maps, textures 30 m, noms, `output/kerguelen.usda` | 01 à 07 |
| `udim` | + textures UDIM 10 m et 7,5 m (~10 min) | 05 |
| `blender` | + `scenes/kerguelen.blend` | 08 |
| `godot` | + terrain glTF, texture de la mer et icônes pour `godot/` | 09 |
| `all` | tout | |

Chaque bloc du schéma déclare ses sorties et ses entrées (données et scripts). Il n'est
relancé que si une sortie manque ou si une entrée est plus récente qu'une sortie
(comparaison des dates, comme `make`). Changer `PARAMS` dans `splat.py` relance donc la
splat map, l'albedo et la racine USD, et rien d'autre. `-f` force tout à se recalculer,
sans retélécharger. `build_lods.sh` (maillages et normal maps) garde sa propre logique,
fondée sur l'existence des fichiers ; `-f` lui est transmis.

Deux scripts restent hors de la chaîne, parce qu'ils n'écrivent rien que les autres
lisent : `calibrate_veg.py` (calage de la végétation sur MODIS, valeurs à reporter à la
main dans `PARAMS`, [05-textures.md](05-textures.md)) et `compare_osm.py` (comparaisons
avec OSM, [06-osm.md](06-osm.md)).

## Les figures

Les images de la documentation se régénèrent toutes par script. La liste complète est
dans [organisation.md](organisation.md#figures-de-la-documentation).
