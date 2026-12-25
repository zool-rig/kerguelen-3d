# 3. Maillage adaptatif (RTIN) : simplifier sans perdre le relief

![Le mont Ross en 3D, maillage RTIN en fil de fer](img/rtin/rtin_ross.jpg)

*La même vue que sur [02-maillage.md](02-maillage.md), avec le maillage RTIN
`lod30_rtin20_c60` : grands triangles sur les pentes régulières, petits sur les crêtes
et le long de la côte. Sur l'île entière, 324 000 sommets, contre 542 000 pour la
grille 120 m.*

Une grille régulière dépense autant de sommets sur une plaine que sur une crête. Un
maillage **adaptatif** met des grands triangles là où le relief est simple et des petits
là où il est compliqué. Le RTIN (*Right-Triangulated Irregular Network*) est l'une des
façons les plus simples d'en construire un. `scripts/rtin.py` suit la méthode de
[Martini](https://github.com/mapbox/martini) (Mapbox), elle-même tirée d'un article
d'Evans, Kirkpatrick et Townsend (2001).

![Grille 120 m contre RTIN sur le même carré de 10 km](img/rtin/rtin_adaptatif.jpg)

*Le même carré de 10 km. À gauche, la grille 120 m : partout la même densité. À
droite, le RTIN du MNT 30 m : moins de sommets au total, mais quatre fois plus fins
sur les falaises et la côte.*

## Couper des triangles en deux

![Un triangle coupé au milieu de son hypoténuse, puis les niveaux d'une grille 5 × 5](img/rtin/rtin_decoupe.png)

Tous les triangles sont **rectangles isocèles**. On note *c* l'angle droit et *ab*
l'hypoténuse. Couper le triangle au milieu *m* de l'hypoténuse donne deux triangles
rectangles isocèles deux fois plus petits, (*c*, *a*, *m*) et (*b*, *c*, *m*), dont *m*
est l'angle droit. On recommence jusqu'à ce que le milieu de l'hypoténuse ne tombe
plus sur un pixel.

Pour que tous les milieux tombent sur des pixels, la grille doit faire **2^k + 1**
pixels de côté. On part de deux triangles qui couvrent le carré (coupé par la diagonale
nord-ouest – sud-est), et l'arbre a 2k + 1 niveaux. En bas de la figure, une grille
5 × 5 (k = 2) : niveaux 0 à 4, de 2 à 32 triangles. Le MNT 120 m (1500 × 1625) est
complété jusqu'à 2049 × 2049, le MNT 30 m jusqu'à 8193 × 8193, avec de la mer non
valide à l'est et au sud.

Les sommets du maillage restent des centres de pixels : positions, UV et normales se
calculent comme pour la grille ([02-maillage.md](02-maillage.md)).

## L'erreur d'un triangle

![L'erreur au milieu de l'hypoténuse : écart entre le relief et l'arête](img/rtin/rtin_erreur.png)

Garder un triangle sans le couper revient à remplacer le relief par un plan. On mesure
l'écart **au milieu de l'hypoténuse** : `erreur(m) = |h(m) − (h(a) + h(b)) / 2|`,
l'écart vertical entre le vrai relief en *m* et l'arête *ab*. Si cette erreur dépasse
le seuil (en mètres), on coupe.

Cette erreur est **rangée dans le sommet *m***, pas dans le triangle. Un milieu
d'hypoténuse est partagé par deux triangles (un losange), ou par un seul au bord de la
grille. Si chaque triangle décidait seul, l'un pourrait être coupé et pas l'autre :
*m* existerait d'un côté de l'arête et pas de l'autre, et une fente s'ouvrirait dans le
maillage (une jonction en T).

![Fissure quand un seul des deux triangles est coupé, pas de fissure avec l'erreur partagée](img/rtin/rtin_fissure.png)

Avec l'erreur rangée en *m*, les deux triangles du losange lisent la même valeur et
sont toujours coupés ensemble.

## Passe 1 : faire remonter les erreurs

Il reste un piège : l'erreur d'un grand triangle ne regarde qu'un seul point, son
milieu. Un pic étroit au milieu d'un plateau peut passer entre les milieux des
grands triangles. On ne les couperait jamais, et le pic disparaîtrait.

![Pic étroit : avec les erreurs locales, deux triangles ; avec la passe 1, le pic est maillé](img/rtin/rtin_passes.png)

*Un pic étroit (croix rouge) sur un plateau incliné. En haut, l'erreur rangée dans
chaque sommet (taille et couleur des points). En bas, le maillage obtenu au seuil
de 5 m. À gauche, avec les seules erreurs locales, il reste deux triangles. À droite,
après la passe 1, les ancêtres du pic héritent de son erreur.*

La **passe 1** (`compute_errors`) parcourt donc tous les triangles **niveau par niveau,
du plus fin au plus grossier**. Pour chacun, l'erreur rangée en *m* devient le maximum
de trois valeurs :

1. son erreur propre, |h(m) − moyenne de a et b| ;
2. l'erreur déjà rangée en *m* (l'autre triangle du losange est peut-être déjà passé) ;
3. les erreurs des milieux de ses deux enfants (le pic caché).

L'ordre par niveaux compte : un parcours récursif en profondeur (enfants puis parent)
lirait parfois l'erreur d'un sommet avant que l'autre triangle du losange y ait écrit
la sienne, et des fissures réapparaîtraient.

## Passe 2 : descendre avec un seuil

La **passe 2** (`extract`) part des deux triangles racines et descend : si l'erreur
rangée au milieu dépasse le seuil, on coupe et on descend dans les deux enfants, sinon
on garde le triangle. La passe 1 ne dépend pas du seuil : on la fait une fois, puis on
peut extraire autant de maillages que de seuils, chacun en une fraction de seconde.

![RTIN autour du mont Ross aux seuils 5, 10, 20 et 50 m](img/rtin/rtin_seuils.jpg)

*Un carré de 7,7 km autour du mont Ross (MNT 30 m, côte au pas de 60 m). « Erreur
réelle » : l'écart maximal entre le maillage et le MNT, mesuré sur tous les pixels.*

Le seuil **n'est pas une borne stricte**. Chaque erreur est mesurée par rapport à
l'arête du triangle qui contient le milieu, pas par rapport au grand triangle
finalement gardé ; les écarts s'additionnent d'un niveau à l'autre. L'erreur réelle
atteint 1,2 à 1,7 fois le seuil sur le MNT.

## La côte

Le seuil ne regarde que l'altitude. Le long d'une côte basse, un grand triangle dont
les trois coins sont à quelques mètres au-dessus de la mer a une erreur très faible :
on le garde, et il recouvre une baie entière. Sur le MNT 120 m au seuil de 20 m, le
maillage recouvrait ainsi 567 km² de mer.

![Mer recouverte : sans règle, avec la règle au pixel, avec la côte à 60 m](img/rtin/rtin_mer.jpg)

*Côte de la péninsule Courbet, MNT 30 m, seuil 20 m. En rouge, la mer que le maillage
recouvre ; en orange, la terre qu'il perd.*

D'où la **règle terre / mer** : `compute_errors(heights, sea_level)` rend l'erreur
infinie quand le relief et le plan du triangle ne sont pas du même côté du niveau de
la mer, ce qui force la coupe (au centre de la figure). Elle coûte des triangles le long
du littoral : à pleine résolution, la côte compte 172 000 sommets au 30 m, quel que soit
le seuil.

**Le pas de la côte** (`--rtin-coast C`, paramètre `coast_px`) assouplit la règle :
elle ne force plus que la coupe des triangles plus grands que C mètres (à droite). La
côte est alors décrite avec un pas de ~C, et les erreurs terre / mer restent dans une
bande de cette largeur. Le défaut est de 60 m : la côte y est plus fidèle que celle de
la grille 60 m. Comme pour la grille, les triangles du littoral sont ensuite découpés
au niveau de la mer ([02-maillage.md](02-maillage.md)).

## Ce que ça rapporte

![Sommets selon le seuil, et selon le pas de la côte](img/rtin/rtin_gains.png)

Au-delà de 20 m, le nombre de sommets plafonne : c'est la côte qui domine. Le pas de
la côte la fait passer de 468 000 à 324 000 sommets au 30 m, mais au-delà de 120 m on
ne gagne presque plus rien, alors que la mer couverte continue d'augmenter.

Mesures sur l'île entière (`--sea-level 1`, décembre 2026). Triangles : quads comptés
pour deux, polygones de côte pour n − 2. Temps : tout `tif_to_usd.py`, écriture de
l'USD comprise.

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

Pas de la côte, au 30 m et au seuil de 20 m (erreurs comptées pixel par pixel contre
le MNT 30 m ; les grilles sont données pour comparer) :

| Maillage                     | Sommets   | Mer couverte | Terre perdue |
|------------------------------|----------:|-------------:|-------------:|
| RTIN, côte 30 m (au pixel)   |   468 008 |      1,5 km² |      0,1 km² |
| **RTIN, côte 60 m** (défaut) | **324 010** |     45 km² |      3,5 km² |
| RTIN, côte 120 m             |   261 606 |       123 km² |      7,4 km² |
| RTIN, côte 240 m             |   241 515 |       237 km² |       12 km² |
| RTIN, côte 480 m             |   237 339 |       340 km² |       18 km² |
| grille 60 m                  | 2 081 764 |       103 km² |      2,4 km² |
| grille 120 m                 |   541 938 |       246 km² |      3,6 km² |

Un maillage RTIN a besoin de **sa propre normal map**, calculée sur ses triangles :
celle de la grille ne convient pas, car les normales interpolées diffèrent sur les
grands triangles ([04-normal-map.md](04-normal-map.md)).

## Deux implémentations

`rtin.py` contient deux versions aux résultats identiques, au bit près (vérifié par les
tests) :

- `compute_errors_tree` / `extract_tree` : la version **lisible**, sur des `Vertex` et
  des `Triangle` (tuples nommés), avec une liste de triangles par niveau. C'est la
  référence, mais il faut 58 s pour la passe 1 au 120 m ;
- `compute_errors` / `extract` : la version **compilée par numba**. Les triangles y
  sont numérotés comme un **tas binaire** : racines 2 et 3, enfants de `id` en `2·id`
  et `2·id + 1` (les numéros de la figure du haut). Les bits qui suivent le 1 de tête
  donnent le chemin depuis la racine (`decode`), et parcourir les numéros du plus grand
  au plus petit parcourt les niveaux du plus fin au plus grossier, sans aucune liste.
  Passe 1 en 0,6 s au 120 m et 8 s au 30 m.

## Commandes

```bash
python scripts/tif_to_usd.py data/processed/kerguelen_local_30.tif \
    output/terrain_lod30_rtin20_c60.usdc --rtin 20 --rtin-coast 60     # ~13 s, 3,9 Go
RTIN="30:20:60 120:20" scripts/build_lods.sh   # maillages RTIN N:S[:C] (défaut 30:20:60 ; RTIN= : aucun)
python scripts/rtin_preview.py                 # aperçu 2D sur un extrait → output/rtin_preview.png
python -m pytest tests -q                      # tests de rtin.py
```

Pour chaque `N:S[:C]` de la variable `RTIN`, `build_lods.sh` construit le maillage du
MNT N m au seuil S m, côte au pas de C m : `output/terrain_lodN_rtinS_cC.usdc`, variant
`lodN_rtinS_cC` de `kerguelen.usda` (sans C : côte au pixel près, `lodN_rtinS`), avec
sa normal map (`dem_to_normalmap.py --mesh`). Dans Blender :
`build_scene.py -- --lod 30_rtin20_c60`.

Le jeu Godot s'en sert aussi : `make_tiles.py` simplifie par le même RTIN chacune des
321 tuiles de son quadtree (257 × 257 sommets), au seuil 0,1 × le pas de la tuile
([Le maillage de chaque tuile](09-godot.md#le-maillage-de-chaque-tuile-rtin)).

Les figures de cette page : `python scripts/doc_figures.py rtin_decoupe rtin_erreur
rtin_fissure rtin_passes rtin_seuils rtin_mer rtin_adaptatif rtin_gains` et
`blender -b --python scripts/doc_renders.py -- rtin_ross`.

---

[← 2. Le maillage](02-maillage.md) · [Sommaire](README.md) · [4. La normal map →](04-normal-map.md)
