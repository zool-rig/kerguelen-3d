# 4. Normal map : remettre le détail perdu

![Le mont Ross : maillage 600 m sans et avec normal map, et maillage 30 m](img/normal-map/nm_lod600.jpg)

*Le mont Ross vu du sud, lumière rasante du nord-ouest. Le maillage 600 m n'a que
27 000 sommets sur toute l'île ; avec sa normal map, son éclairage se rapproche de celui
du maillage 30 m, qui en a 300 fois plus. Seule la silhouette trahit le maillage grossier.
Rendus Blender (`scripts/doc_renders.py`).*

Un maillage allégé ([02-maillage.md](02-maillage.md), [03-rtin.md](03-rtin.md)) perd
le détail fin du relief : ravines, crêtes, petites falaises. Une **normal map** le rend
à l'éclairage sans ajouter de sommets. C'est le « bake haute → basse résolution »
classique des jeux vidéo, calculé ici directement en numpy depuis le MNT, sans passer
par un DCC (`scripts/dem_to_normalmap.py`).

## Le principe

![En coupe : normales du MNT fin et du maillage grossier, et leur écart](img/normal-map/nm_principe.png)

L'éclairage d'une surface ne dépend que de sa **normale**. En chaque texel, on calcule
deux normales :

- celle du **MNT 30 m**, tirée de sa pente (le vrai relief) ;
- celle que le moteur de rendu aura à cet endroit sur le **maillage** : la normale de
  ses sommets, interpolée sur les faces.

La normal map stocke la première **exprimée dans le repère de la seconde** (l'écart en
bas de la figure). Au rendu, le shader refait le chemin inverse : il lit l'écart et
l'applique à la normale du maillage, ce qui redonne la normale du MNT fin.

## L'espace tangent

Le repère du maillage en un point s'appelle l'**espace tangent** : T (tangente),
B (bitangente) et N (normale). Les moteurs le calculent depuis les UV (MikkTSpace) :
T suit +u, donc l'est, et B suit +v, donc le nord. `tangent_space` construit le même
repère : T = est, redressé pour être perpendiculaire à N, puis B = N × T.

Les trois composantes (T, B, N), de −1 à 1, sont rangées dans (R, G, B) d'une image
16 bits par `couleur = (n + 1) / 2`. Une zone où le maillage suit déjà le relief vaut
(0,5 ; 0,5 ; 1) : le bleu-violet uniforme des normal maps. Le vert monte sur les
pentes tournées vers le nord (convention **OpenGL**, celle de Blender et de Godot ;
Maya veut *Tangent Space Normals* sur son nœud bump 2D).

![La normal map sur le mont Ross, pour le maillage 600 m, 120 m et le RTIN](img/normal-map/nm_cartes.jpg)

*La même zone de 9 km dans trois normal maps. Pour le maillage 600 m, elle porte
presque tout le relief ; pour le 120 m, il ne reste que le détail fin ; pour le RTIN,
elle corrige surtout l'intérieur des grands triangles.*

Une normal map en espace tangent n'est donc **valable que pour son maillage** : même
MNT (`lodN` ↔ `kerguelen_local_N.tif`), même `--exag`. D'où une normal map par LOD,
sauf au LOD 30, où le maillage porte déjà tout le relief du MNT. Une normal map en
espace objet serait indépendante du maillage, mais UsdPreviewSurface et glTF n'acceptent
que l'espace tangent.

La mer et le nodata reçoivent une normale plate (0,5 ; 0,5 ; 1).

## Pour un maillage RTIN

Sur une grille, la normale du maillage se calcule sans le maillage : c'est la pente du
MNT grossier, interpolée en bilinéaire entre les sommets. Les grands triangles d'un RTIN
n'ont rien à voir avec cette grille. Avec `--mesh terrain.usdc`, le script lit donc
le maillage USD et **rastérise ses triangles** dans la grille 30 m (numba) : en chaque
texel, la normale est interpolée en barycentrique entre les trois sommets du triangle
qui le couvre, comme au rendu. Les polygones de côte sont découpés en éventail.

![Grille 30 m, RTIN sans normal map, RTIN avec sa normal map](img/normal-map/nm_rtin.jpg)

*Le RTIN `lod30_rtin20_c60` sans normal map montre ses facettes sur les pentes
(au milieu) ; avec sa normal map, il redevient très proche de la grille 30 m.*

Contrôles :

- sur le maillage grille du LOD 120, `--mesh` redonne la normal map bilinéaire à 0,16°
  près (médiane ; l'écart vient de la découpe des quads en deux triangles) ;
- sur `lod30_rtin20_c60`, des rendus Storm (`usdrecord`, vues de 10 × 10 km, lumière
  rasante du nord-ouest) s'écartent de la grille 30 m de (luminance moyenne, échelle
  0–1) :

  | Zone                             | sans normal map | avec normal map |
  |----------------------------------|----------------:|----------------:|
  | mont Ross (intérieur, glaciers)  |          0,0149 |          0,0016 |
  | Port-aux-Français (côte)         |          0,0018 |          0,0008 |

## Commandes

`build_lods.sh` fait une normal map par LOD (sauf au LOD 30) et par maillage RTIN. À la
main :

```bash
# grille : MNT fin, MNT du maillage, sortie
python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_120.tif \
  output/kerguelen_normal_30_lod120.png

# maillage quelconque (RTIN) : normales interpolées sur ses triangles (~25 s, 3 Go)
python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_30.tif \
  output/kerguelen_normal_30_lod30_rtin20_c60.png --mesh output/terrain_lod30_rtin20_c60.usdc
```

| Option | Défaut | Effet |
|---|---|---|
| `--exag` | `1` | exagération verticale : la même que celle du maillage |
| `--sea-level` | `1` | comme `tif_to_usd.py` |
| `--bits` | `16` | profondeur par canal (8 ou 16) |
| `--mesh` | — | maillage USD dont on interpole les normales |

Dans Blender, l'image se charge en *Non-Color*, derrière un nœud *Normal Map* (l'import
USD le fait seul, voir [08-blender.md](08-blender.md)). Dans l'USD, la normal map est
branchée par le variant `lod` ([07-usd.md](07-usd.md)).

Les figures de cette page : `blender -b --python scripts/doc_renders.py --
nm_lod600_sans nm_lod600_avec nm_lod30 nm_rtin_sans nm_rtin_avec` (images brutes dans
`output/doc_renders/`), puis `python scripts/doc_figures.py nm_lod600 nm_rtin
nm_principe nm_cartes`.

---

[← 3. Le maillage adaptatif](03-rtin.md) · [Sommaire](README.md) · [5. La texture →](05-textures.md)
