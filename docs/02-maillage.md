# 2. Du MNT au maillage : la grille et les LOD

![Le mont Ross en 3D, maillage 120 m en fil de fer sur la texture](img/maillage/maillage_ross_lod120.jpg)

*Le mont Ross vu du sud, maillage 120 m (fil de fer) avec la texture et la normal map.
Rendu Blender (`scripts/doc_renders.py`).*

Le MNT ([01-mnt.md](01-mnt.md)) est une image d'altitudes. Pour en faire un objet 3D,
`tif_to_usd.py` pose **un sommet sur chaque pixel** et relie les sommets voisins par
des quads. Cette page décrit cette conversion, la découpe du trait de côte, et les
différentes résolutions (LOD) produites. Les pages suivantes allègent ce maillage
([03-rtin.md](03-rtin.md)) et lui rendent le détail perdu ([04-normal-map.md](04-normal-map.md)).

## Un sommet par pixel, un quad par cellule

![Schéma : pixels, sommets au centre, quads, UV de bord à bord](img/maillage/maillage_grille.png)

Chaque pixel du MNT donne un sommet, placé **au centre du pixel** :

```
x = origin_x + (i + 0,5) × res        (vers l'est)
y = origin_y − (j + 0,5) × res        (vers le nord ; la ligne 0 est au nord)
altitude = valeur du pixel × --exag
```

Quatre pixels voisins forment une **cellule**, qui devient un quad. En USD, le
point est écrit `(x, altitude, −y)` : axe vertical Y, X vers l'est, **−Z vers le nord**,
1 unité = 1 m.

Les **UV** (`primvars:st`) suivent la même logique : `u = (i + 0,5) / cols`,
`v = 1 − (j + 0,5) / rows`. Elles vont donc de 0 à 1 **de bord à bord de l'emprise**,
pas d'un centre de pixel à l'autre. C'est ce qui permet de plaquer n'importe quelle
texture produite sur la même emprise, quelle que soit sa résolution : un pixel de
texture de 7,5 m tombe au même endroit qu'un pixel de 30 m.

Chaque sommet porte aussi une **normale** (`normals`, interpolation `vertex`), calculée
depuis la pente du MNT (différences centrées) plutôt que depuis les faces : le relief
paraît lisse sans *Shade Smooth*, et c'est sur ces normales que s'appuie la normal map.

## Le trait de côte

![Schéma : côte en marches d'escalier, puis cellules découpées](img/maillage/maillage_cote.png)

La mer vaut 0 dans le MNT ; on ne garde que la terre, au-dessus de `--sea-level`
(1 m par défaut). Si l'on garde seulement les cellules dont les quatre coins sont à
terre (à gauche), la côte avance par **marches d'escalier** d'un pixel et recule
jusqu'à une cellule en deçà du vrai littoral.

`tif_to_usd.py` découpe donc les cellules du littoral (1 à 3 coins à terre) le long de
la ligne `altitude = 1 m`, à la manière des *marching squares* (à droite) :

1. sur chaque arête dont un bout est à terre et l'autre en mer, un **sommet de côte**
   est placé là où l'altitude, interpolée linéairement, vaut 1 m ;
2. la cellule est coupée par le demi-plan « terre » (algorithme de
   Sutherland-Hodgman) : on parcourt ses coins dans l'ordre, on garde ceux qui sont à
   terre et on insère un sommet de côte à chaque changement terre / mer. Il reste un
   polygone de 3 à 6 sommets ;
3. un sommet de côte est **partagé** par les deux cellules qui ont l'arête en commun
   (dictionnaire arête → sommet), donc pas de fente le long du littoral.

Le même découpage s'applique aux triangles du maillage adaptatif ([03-rtin.md](03-rtin.md)).

## Plusieurs résolutions (LOD)

![Fil de fer des LOD 600, 120, 60 et 30 m sur une côte](img/maillage/maillage_lods.jpg)

*Le même carré de 2,4 km sur la côte sud, sous le mont Ross. À 600 m, la côte
coupe les cellules en biais, à des centaines de mètres du vrai littoral ; à 30 m, elle
le suit au pixel près.*

`build_lods.sh` reprojette le MNT à plusieurs résolutions (toujours depuis le `.vrt`,
sur la même emprise) et en fait autant de maillages :

| LOD | Grille | Sommets | `.usdc` | Usage |
|---|---|---|---|---|
| 30 m | 6000 × 6500 | 8,1 M | 392 Mo | tout le détail du MNT, lourd |
| 60 m | 3000 × 3250 | 2,1 M | 101 Mo | |
| 120 m | 1500 × 1625 | 0,54 M | 26 Mo | défaut de l'USD et de Blender |
| 600 m | 300 × 325 | 27 k | 1,3 Mo | tests rapides, vue lointaine |

Diviser le pas par 2 multiplie le nombre de sommets par 4. Une grille régulière
dépense pourtant autant de sommets sur la péninsule Courbet, plate, que sur le mont
Ross : c'est ce que corrige le maillage adaptatif ([03-rtin.md](03-rtin.md)), qui
descend à 324 000 sommets avec le détail du 30 m là où il compte.

Toutes les résolutions ne conviennent pas : la grille doit tomber juste sur l'emprise
(180 × 195 km) et s'emboîter dans la grille 30 m, donc **N divise 15 000 et est un
multiple de 30** (30, 60, 120, 150, 300, 600, 750, 1 500). Avec 480 m (406,25 lignes),
gdalwarp élargirait l'emprise et les UV ne s'aligneraient plus ; le script refuse.

Dans l'USD, les LOD sont les variants d'un même prim `/Kerguelen/Terrain`, chargés
en payload : on en choisit un, les autres ne sont pas lus (voir [07-usd.md](07-usd.md)).
Un seul LOD est actif à la fois sur toute l'île, donc pas de fissure entre
résolutions. Le jeu Godot, lui, découpe le terrain en tuiles de résolutions différentes
selon la distance, et des jupes bouchent les fissures entre elles
([09-godot.md](09-godot.md#le-terrain-par-tuiles)).

## Commandes

```bash
scripts/build_lods.sh            # LOD 30, 60, 120, 600 m + RTIN + normal maps + racine USD
                                 # (~1 min 30, 3,8 Go de RAM au plus)
scripts/build_lods.sh 60 600     # seulement certains LOD ; -f pour tout recalculer

# un maillage seul, à la main
python scripts/tif_to_usd.py data/processed/kerguelen_local_120.tif output/terrain_lod120.usdc
```

Pour chaque résolution N, `build_lods.sh` écrit `data/processed/kerguelen_local_N.tif`,
`output/terrain_lodN.usdc` et sa normal map (sauf au LOD 30), puis les maillages RTIN
de la variable `RTIN` ([03-rtin.md](03-rtin.md)), et enfin la racine
`output/kerguelen.usda` (`assemble_usd.py`, [07-usd.md](07-usd.md)). Il ne refait
que les fichiers absents.

Options de `tif_to_usd.py` :

| Option | Défaut | Effet |
|---|---|---|
| `--exag` | `1` | exagération verticale (×1 pour toute donnée de simulation) |
| `--sea-level` | `1` | altitude (m) du trait de côte, le long duquel les cellules sont découpées |
| `--step` | `1` | ne garder qu'un pixel sur N, pour un aperçu rapide |
| `--rtin`, `--rtin-coast` | — | maillage adaptatif ([03-rtin.md](03-rtin.md)) |
| `--name` | `Kerguelen` | nom du prim racine |
| `--udim` | `3 4` | primvars `st_xF` = `st` × F pour les textures UDIM ([05-textures.md](05-textures.md)) ; `--udim` seul : aucune |

Préférer `.usdc` (binaire) ; `.usda` seulement pour inspecter, avec `--step 8`.

Les figures de cette page : `python scripts/doc_figures.py maillage_grille
maillage_cote maillage_lods` et `blender -b --python scripts/doc_renders.py --
maillage_ross_lod120`.

---

[← 1. Le relief](01-mnt.md) · [Sommaire](README.md) · [3. Le maillage adaptatif →](03-rtin.md)
