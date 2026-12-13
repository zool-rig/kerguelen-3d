# Documentation

Les pages sont numérotées dans l'ordre de lecture : chacune s'appuie sur les
précédentes. L'ordre dans lequel les scripts se lancent est un autre sujet (voir
« Construction automatique » plus bas).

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
| [09-godot.md](09-godot.md) | Comment se balader dans Godot ? | export glTF, scène, commandes, noms de lieux, menu et vol, repères d'implémentation |

Annexes :

| Page | Contenu |
|---|---|
| [installation.md](installation.md) | GDAL, environnement Python, téléchargement des données, dépannage, `build_all.sh` |
| [organisation.md](organisation.md) | arborescence du dépôt, fichiers versionnés ou non |
| [sources.md](sources.md) | sources et licences des données |

## Construction automatique

`scripts/build_all.sh [-f] [usd|udim|blender|godot|all]` enchaîne les étapes 1 à 10 sauf
le calibrage MODIS (étape 7, qui n'écrit rien) et `compare_osm.py`. Chaque étape déclare
ses sorties et ses entrées (données et scripts) ; elle est relancée si une sortie manque
ou si une entrée est plus récente (comparaison des dates, comme `make`). Changer `PARAMS`
dans `splat.py` relance donc la splat map, l'albedo et la racine USD seulement.
`build_lods.sh` garde sa propre logique (existence des fichiers) ; `-f` est transmis.
