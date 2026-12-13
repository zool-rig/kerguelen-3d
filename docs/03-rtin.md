# 3. Maillage adaptatif (RTIN)

*Page en cours de réécriture : contenu repris de l'ancienne page terrain.*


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

## Pas de la côte (`--rtin-coast`)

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

