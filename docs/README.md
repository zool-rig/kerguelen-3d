# Documentation

Le détail de chaque étape de la chaîne de traitement. Les étapes sont numérotées dans
l'ordre où elles se lancent ; les renvois « étape N » d'un fichier à l'autre suivent
cette numérotation.

| Étapes | Fichier | Contenu |
|---|---|---|
| | [installation.md](installation.md) | GDAL, environnement Python, téléchargement des données, dépannage, `build_all.sh` |
| | [organisation.md](organisation.md) | arborescence du dépôt, fichiers versionnés ou non |
| 1 – 4 | [terrain.md](terrain.md) | mosaïque, reprojection, maillages USD et LOD, matériau, normal map |
| 5 – 7 | [textures.md](textures.md) | couches dérivées, splat map, albedo, UDIM, calibrage sur MODIS |
| 8 | [osm.md](osm.md) | OpenStreetMap : toponymes, glaciers, lacs, noms dans l'USD |
| 9 | [blender.md](blender.md) | scène Blender reconstruite par script |
| 10 | [godot.md](godot.md) | export glTF, projet Godot, caméra, HUD, noms de lieux |
| | [sources.md](sources.md) | sources et licences des données |

## Construction automatique

`scripts/build_all.sh [-f] [usd|udim|blender|godot|all]` enchaîne les étapes 1 à 10 sauf
le calibrage MODIS (étape 7, qui n'écrit rien) et `compare_osm.py`. Chaque étape déclare
ses sorties et ses entrées (données et scripts) ; elle est relancée si une sortie manque
ou si une entrée est plus récente (comparaison des dates, comme `make`). Changer `PARAMS`
dans `splat.py` relance donc la splat map, l'albedo et la racine USD seulement.
`build_lods.sh` garde sa propre logique (existence des fichiers) ; `-f` est transmis.
