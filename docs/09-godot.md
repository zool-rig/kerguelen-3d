# 9. Godot : se promener sur l'île

![Le mont Ross dans Godot, avec les noms des lieux, le HUD et la barre des familles](img/godot/godot_vue.jpg)

*Le mont Ross vu du sud-est dans le projet Godot : terrain par tuiles (jusqu'à 30 m de
près), noms de lieux avec l'icône de leur famille, HUD (lieu le plus proche, position,
altitude, vitesse), barre des familles de noms en haut à droite et minimap en bas à
droite.*

Le projet `godot/` (Godot 4.7) est l'aboutissement du pipeline : on y survole l'archipel
en caméra libre, au-dessus d'une mer animée, avec les noms des lieux, un menu pour les
chercher et un vol automatique jusqu'à eux. Le relief se précise quand on s'approche :
le terrain est découpé en tuiles de plus en plus fines, chargées à la volée.

Cette page suit l'ordre de la découverte : lancer le jeu et le piloter, puis ce qu'on
voit à l'écran (terrain, mer, nuages, noms), et enfin, pour qui veut lire le code, les
repères d'implémentation.

## Lancer le jeu

```bash
scripts/build_all.sh udim godot        # prépare tout ce que lit le projet (~15 min la première fois)
godot --path godot                     # lance le jeu ; godot -e --path godot ouvre l'éditeur
```

La cible `godot` a besoin des textures UDIM 7,5 m (cible `udim`, [05-textures.md](05-textures.md)),
d'où les deux cibles. Ce qu'elle écrit dans `godot/assets/` (non versionné) :

| Commande | Écrit | Pour |
|---|---|---|
| `python scripts/make_tiles.py` | `assets/tiles/` (321 tuiles, ~145 Mo, ~1 min) | le terrain ([Le terrain par tuiles](#le-terrain-par-tuiles)) |
| `python scripts/names_to_json.py` | `assets/terrain/kerguelen_names.json` | les toponymes ([Les noms de lieux](#les-noms-de-lieux)) |
| `python scripts/sea_to_godot.py` | `assets/terrain/kerguelen_sea_dist.png` | la couleur et l'écume de la mer ([La mer](#la-mer)) |
| `python scripts/dem_to_collision_grid.py` | `assets/terrain/kerguelen_height_30.bin` | l'altitude du sol ([L'altitude du sol](#laltitude-du-sol)) |
| `python scripts/minimap_texture.py` | `assets/terrain/kerguelen_minimap.png` | la minimap |
| `python scripts/make_icons.py` | `assets/icons/*.png` (~1 s) | les icônes des familles de noms |

Toutes les commandes se lancent depuis la racine du dépôt (avec le venv : `.venv/bin/python`).

## Les commandes

![La vue au lancement : l'île à 40 km d'altitude, avec le HUD, l'aide, la barre des familles et la minimap](img/godot/godot_depart.jpg)

*Au lancement : caméra à 40 km d'altitude au sud de l'île, aide des commandes en bas à
gauche (F1 pour la masquer), minimap en bas à droite (la flèche, hors de la carte, est
bloquée au bord sud). À cette distance, aucun nom n'est encore affiché.*

| Touche | Action |
|---|---|
| souris | regarder |
| Z Q S D | avancer, se décaler, reculer (touches physiques : W A S D sur QWERTY) |
| Espace / Maj | monter / descendre |
| molette | vitesse × 1,25 ou ÷ 1,25 (de 5 m/s à 50 km/s) |
| Échap / clic | libérer / reprendre la souris |
| F1 | aide des commandes |
| F2 | tous les noms |
| F3 | HUD, barre des familles, aide et minimap |
| `&` … `à` | une famille de noms (rangée des chiffres) |
| Tab | menu des lieux |
| F4 | tuiles du terrain colorées par niveau |

L'aide (F1) lit ses touches dans l'`InputMap` : changer un raccourci dans
`project.godot` la met à jour.

## La scène

`godot/main.tscn` réunit tous les éléments :

| Nœud | Rôle |
|---|---|
| `WorldEnvironment` | ciel procédural, brouillard léger (perspective aérienne), tonemapping |
| `Sun` | soleil rasant du nord-ouest, comme dans Blender ; ombres jusqu'à 40 km |
| `TerrainTiles` | le relief affiché : quadtree de tuiles chargées selon la distance (`terrain_tiles.gd`, voir [Le terrain par tuiles](#le-terrain-par-tuiles)) |
| `Terrain` | l'altitude du sol en tout point (`terrain.gd`) |
| `Sea` | plan de 2 000 km à 0,5 m, sous le trait de côte (1 m), shader `sea.gdshader` (voir [La mer](#la-mer)) |
| `Clouds` | couche de nuages à 1 500 m et ses ombres (`clouds.gd`), **cachée** : réservée aux futurs modes marche et 4×4 (voir [Les nuages](#les-nuages)) |
| `FlyCamera` | caméra libre (`fly_camera.gd`), `far` = 1 000 km (l'horizon est à ~700 km vu de 40 km) |
| `HUD`, `Help`, `LegendBar`, `MiniMap` | HUD (`hud.gd`), aide (`help_panel.gd`), barre des familles (`legend_bar.gd`), minimap (`mini_map.gd`) |
| `Locations` | les noms (`place_labels.gd`) |
| `PlacesMenu`, `Marker` | menu des lieux (`places_menu.gd`), marqueur (`marker.gd`) |

Les axes sont ceux de l'USD : X vers l'est, Y vers le haut, −Z vers le nord, 1 unité =
1 m, origine au centre de l'archipel ([01-mnt.md](01-mnt.md)). Les coordonnées vont
jusqu'à ~100 km de l'origine : en float32, la précision reste sous le centimètre.

## Le terrain par tuiles

![La même vue rendue normalement, puis avec les tuiles teintées selon leur niveau](img/godot/godot_tuiles.jpg)

*Le sud de l'île vu de 5 km d'altitude. À droite, la touche F4 teinte chaque tuile selon
son niveau : violet (30 m) au premier plan, bleu (60 m) derrière, vert puis jaune au loin.
Le rendu ne montre pas de couture entre les niveaux.*

**Le problème.** Un seul maillage pour toute l'île oblige à choisir : fin (le 30 m a
8 millions de sommets, et une texture GPU plafonne à 16 384 px, soit 12 m par pixel sur
l'île) ou léger (le 120 m, flou de près). Il faut du détail près de la caméra, et
seulement là.

**Le principe.** Le terrain est découpé en un **quadtree** (arbre où chaque tuile a
quatre enfants deux fois plus petits) : de près, des tuiles petites et fines ; au loin,
de grandes tuiles grossières. Toutes partent de la même grille, 256 × 256 cellules, et
d'une texture de 1 024 px : une tuile coûte à peu près autant à afficher quel que soit
son niveau. La grille est ensuite simplifiée par un RTIN ([Le maillage de chaque
tuile](#le-maillage-de-chaque-tuile-rtin)).

| Niveau | 0 | 1 | 2 | 3 | 4 | 5 |
|---|---|---|---|---|---|---|
| Pas des sommets | 960 m | 480 m | 240 m | 120 m | 60 m | 30 m |
| Texel de l'albedo | 240 m | 120 m | 60 m | 30 m | 15 m | 7,5 m |
| Côté d'une tuile | 246 km | 123 km | 61 km | 31 km | 15 km | 7,7 km |
| Tuiles (avec de la terre) | 1 | 4 | 8 | 23 | 67 | 218 |

![Vue de dessus des tuiles choisies pour deux positions de la caméra](img/godot/godot_quadtree.png)

*Les tuiles affichées, vues de dessus, pour deux positions de la caméra (étoile) : à
gauche, celle de la figure précédente ; à droite, en rase-mottes sur la péninsule
Courbet. Les tuiles fines se resserrent autour de la caméra ; les zones blanches n'ont
pas de tuile (que de la mer). Une vingtaine ou une trentaine de tuiles suffisent pour
toute l'île.*

### Préparer les tuiles (`make_tiles.py`)

La racine couvre 8 192 × 8 192 pixels du MNT 30 m, depuis le coin nord-ouest de
l'emprise. Le niveau L prend un pixel sur 2^(5−L), au centre des pixels comme les
maillages USD ([02-maillage.md](02-maillage.md)) : les sommets d'un parent sont
exactement un sommet sur deux de ses enfants, et deux tuiles voisines ont le même bord.

Chaque tuile est rangée dans `godot/assets/tiles/L<niveau>/<x>_<y>.*` :

| Fichier | Contenu |
|---|---|
| `.rtin` | le maillage simplifié : sommets gardés, avec leur altitude et leur normale, triangles, sommets du tour (voir plus bas) |
| `.jpg` | albedo, 1 024 px. Feuilles : recopié des UDIM 7,5 m ; parents : réduction 2 × 2 de leurs quatre enfants, comme une mipmap |
| `_n.png` | normales, 512 px (voir plus bas) |

Une tuile n'existe que s'il y a de la terre dans son emprise (testé au 30 m, pour qu'un
îlot entre deux sommets du parent ait quand même ses ancêtres). La mer y vaut −20 m,
pour que la côte plonge sous le plan d'eau. `tiles.json` liste les tuiles avec leur
altitude min / max. Les `.import` écrits à côté des images demandent à Godot une
compression GPU (S3TC / BPTC, RGTC pour les normales) et des mipmaps.

### Le maillage de chaque tuile (RTIN)

Une grille de 257 × 257 sommets en met autant dans la mer plate que dans les falaises.
`make_tiles.py` passe donc la grille de chaque tuile au RTIN de `rtin.py`
([03-rtin.md](03-rtin.md)) : 257 = 2⁸ + 1 est justement sa taille native, sans
remplissage. Le seuil vaut **0,1 × le pas** de la tuile (3 m aux feuilles, 96 m à la
racine). La sélection garde le pas sous 4 px à l'écran (voir [Choisir les
tuiles](#choisir-les-tuiles)) : l'erreur du RTIN, au pire ~1,7 × le seuil, y reste sous
le pixel. Le pas et la règle de sélection ne changent pas, seuls les triangles inutiles
disparaissent.

![La côte sud du mont Ross en rendu normal, puis en fil de fer](img/godot/godot_rtin.jpg)

*La côte sud du mont Ross vue de 2,6 km d'altitude, en rendu normal puis en fil de fer
(mer masquée). Les triangles se resserrent sur les crêtes, les falaises et le rivage, et
s'élargissent sur les replats et le glacier. Au premier plan, tuiles de 30 m de pas ;
au fond, de 60 et 120 m.*

| Niveau | 0 | 1 | 2 | 3 | 4 | 5 | total |
|---|---|---|---|---|---|---|---|
| Seuil | 96 m | 48 m | 24 m | 12 m | 6 m | 3 m | |
| Sommets gardés | 10 % | 9 % | 15 % | 17 % | 19 % | 16 % | 3,5 M au lieu de 21 M |

La mer à −20 m est plate : quelques grands triangles. La côte est découpée au pixel près
par la règle terre / mer de `compute_errors` (seuil de mer à 1 m), sinon un grand
triangle enjamberait une baie. Le calcul prend environ 5 s pour les 321 tuiles (version
numba).

Le fichier `.rtin` (little-endian) : trois u32 (sommets, triangles, sommets du tour),
puis les sommets en (i, j) u16, leur altitude en float32, leur normale en deux int8
(nx et nz × 127, Godot reconstruit ny), enfin les triangles et le tour en u16 (u32 si la
tuile dépassait 65 536 sommets). La normale des sommets est le gradient centré du niveau,
pris sur un anneau de voisins pour ne pas faire de couture entre tuiles ; elle ne sert
qu'au biais des ombres, l'éclairage vient de la texture de normales. Seuls les sommets
gardés sont écrits : 75 Mo pour toutes les tuiles, au lieu de 83 Mo pour les seules
grilles d'altitudes complètes. Les triangles sont retournés à l'écriture : `rtin.py` les
oriente comme l'USD (sens trigonométrique vu de dessus), Godot veut le sens horaire. Le
tour liste les sommets du bord dans l'ordre, pour les jupes.

### Les normales

L'éclairage ne vient pas des sommets mais d'une **texture de normales** par tuile, en
**espace monde** : R = (nx + 1) / 2, G = (nz + 1) / 2, et le shader
`terrain_tile.gdshader` reconstruit ny (la normale est unitaire et pointe vers le haut).
Pas besoin d'espace tangent comme pour la normal map de l'USD
([04-normal-map.md](04-normal-map.md)) : une tuile n'est que translatée, jamais tournée.

Feuilles : gradient du MNT 30 m, interpolé aux texels ; parents : moyenne 2 × 2 des
enfants, renormalisée. Le relief fin ne dépend donc plus du pas du maillage : une tuile
de 960 m de pas est éclairée par des normales à 480 m, moyennes de celles à 30 m. Le
gradient est pris avec la mer à 0, pas à −20 m : la pente qui plonge sous l'eau reste
éclairée comme le rivage (avec les normales des sommets, elle faisait une bande sombre).

### Choisir les tuiles

À chaque image, `terrain_tiles.gd` descend depuis la racine tant que le pas de la tuile,
vu de la caméra, dépasse `pixel_error` (4 px) à l'écran :

```
erreur à l'écran = pas × K / d        K = hauteur de l'écran / (2 tan(fov / 2))
```

avec `d` la distance de la caméra à la boîte englobante de la tuile. Le texel faisant
un quart du pas, il couvre alors environ un pixel.

On n'affiche les enfants que quand ils sont **tous** chargés : sinon le parent reste
affiché, et le relief s'affine par paliers, sans trou. Les ancêtres de ce qui est
affiché restent chargés, ce qui permet de reculer sans attendre.

### Charger sans bloquer

La texture se charge par `ResourceLoader.load_threaded_request` ; les sommets, normales
et UV se calculent dans une tâche du `WorkerThreadPool`. Seule la création de
l'`ArrayMesh` et du nœud se fait sur le thread principal. Six chargements au plus en
même temps, les tuiles grossières puis les plus proches d'abord. Une tuile inutilisée
depuis 5 s est libérée. Le thread n'a qu'un fichier à lire, le `.rtin`.

### Les fissures

Là où une tuile touche une voisine plus fine, le bord de la voisine a des sommets
intermédiaires que la tuile n'a pas : une fente peut s'ouvrir entre les deux. Le RTIN
en ajoute entre voisines du même niveau : chacune simplifie son bord d'après son propre
relief, et elles ne gardent pas forcément les mêmes sommets. Chaque tuile a donc une
**jupe** : les sommets de son tour dupliqués un pas plus bas (20 m au moins), reliés par
une bande de triangles verticaux, qui bouche la fente.

### Le trait de côte

![Le masque de côte lissé, et les côtes des tuiles de niveau 3, de niveau 5 et du masque](img/godot/godot_cote.png)

*Un carré de 2,4 km sur la côte de l'île Longue. À gauche, `coast_mask.png` : la terre du
MNT 30 m floutée, et sa ligne 0,5 (bleu). À droite, la côte que dessineraient les
tuiles seules : à 120 m de pas (orange), les îlots et la crique disparaissent ; à 30 m
(rouge), le tracé suit les pixels. La côte du masque (bleu) est lisse et la même à
tous les niveaux.*

Les tuiles ne découpent pas leurs cellules littorales, comme le fait `tif_to_usd.py`
([02-maillage.md](02-maillage.md)) : chaque triangle côtier coupe le plan d'eau près de
son sommet de terre, et le rivage suivrait les pixels de 30 m, en escalier (et bien
plus grossièrement sur les tuiles lointaines). Il est donc tracé par les shaders,
d'après `coast_mask.png` (écrit par `make_tiles.py`) :

- **le masque** : la terre du MNT 30 m floutée par une gaussienne d'un pixel, bornée à
  ≥ 0,55 au centre des pixels de terre et ≤ 0,45 au centre des pixels de mer, pour que
  le seuil 0,5 passe toujours entre les deux (ni îlot d'un pixel ni chenal étroit
  perdus) ;
- **le terrain** (`terrain_tile.gdshader`) élimine ses pixels que le masque met en mer,
  sous `coast_cut_height` (la moitié du pas, 8 m au moins : 15 m sur les feuilles,
  davantage sur les tuiles grossières, dont les triangles débordent plus). Le seuil
  évite de trouer les falaises ; les tuiles sont rendues des deux côtés pour qu'une fente
  au pied d'une paroi montre son envers plutôt que le ciel. Le masque est lu pour tous
  les pixels, avant le test de hauteur : lu seulement sous le seuil (dans une branche),
  le GPU calculait mal le niveau de mipmap des blocs de 2 × 2 pixels à cheval sur
  `coast_cut_height`, lisait une mipmap grossière qui passait sous 0,5, et éliminait une
  ligne de pointillés le long de cette courbe de niveau ;
- **la mer** (`sea.gdshader`) s'élimine là où le masque met de la terre, à moins de
  60 m de la côte (plus loin, les mipmaps du masque lues au bord de l'emprise
  éliminaient la mer en deux traits). Près du rivage, elle estime la distance à la côte
  par le masque, `(0,5 − masque) × 75 m`, pour que le ressac colle au rivage lissé.

## La mer

![La mer près de l'île Longue : vagues, reflet du soleil, écume le long de la côte](img/godot/godot_mer.jpg)

*La mer à 300 m de la côte de l'île Longue, vue de 350 m : vagues, reflet du soleil,
écume et ressac le long du rivage.*

La mer est un seul plan, colorié par un shader (`godot/shaders/sea.gdshader`) d'après la
**distance à la côte**, lue dans une texture :

| Effet | Comment |
|---|---|
| Couleur | dégradé de `shore_color` (bord) à `deep_color` (large) sur `shore_width` (2,5 km) ; sans bathymétrie, la distance à la côte tient lieu de profondeur |
| Vagues | une normal map de bruit (`NoiseTexture2D`) lue deux fois, à deux tailles (220 m et 61 m), deux directions et deux vitesses, vers l'est (vent d'ouest) ; estompée entre 1,5 et 25 km de la caméra |
| Reflets | réflectance de l'eau (`SPECULAR` = 0,25, soit 2 %) : le rendu de Godot applique Fresnel, la mer reflète le ciel en vue rasante |
| Écume | seuil sur un bruit cellulaire, d'autant plus bas qu'on est près du bord (décroissance exponentielle sur `foam_width`), et qui respire au passage de fronts de vague marchant vers la côte |
| Écume sans motif | une seule texture de bruit de 256 px, lue trois fois : deux couches de détail d'échelles 1 et 0,43 (`foam_size`), tournées et dérivant différemment, et une couche « macro » (`foam_macro_size`, 900 m) qui déforme leurs coordonnées (*domain warping*), fait varier la densité le long de la côte (`foam_patchiness`) et décale l'arrivée des vagues d'un endroit à l'autre. La moyenne des deux couches est recontrastée (× 1,37), sinon le seuil n'est presque plus dépassé |
| Ressac | un trait d'écume presque continu au contact de la côte (`swash_width`, largeur variable), à la place d'un bord net |

Tous les réglages sont des paramètres du matériau, modifiables dans l'inspecteur du
nœud `Sea`. `debug_distance` affiche la distance en niveaux de gris, pour vérifier
l'alignement de la texture avec le trait de côte.

**La texture de distance.** `derive_layers.sh` calcule `sea_dist.tif`, la distance de
chaque pixel de mer à la terre la plus proche (`gdal_proximity.py`, grille 30 m, 0 sur
terre ; voir [05-textures.md](05-textures.md)). `sea_to_godot.py` l'écrit en PNG 8 bits
(6000 × 6500, 1,7 Mo), plafonnée à 10 km et encodée en racine carrée,
`v = √(d / 10 000)`, pour garder la précision près du bord : un niveau de gris vaut
0,15 m au rivage, 78 m à 10 km. Le shader décode `d = 10 000 · v²`. Le script écrit
aussi le `.import` (import sans perte, mipmaps, uid fixe référencé par `main.tscn`) :
la compression par défaut de Godot abîmerait la donnée.

La distance vient d'une texture précalculée plutôt que du depth buffer (profondeur réelle
sous la surface) pour rester compatible avec le rendu *Compatibility*, le seul disponible
pour un export web.

## Les lacs

![Le lac Bontemps, mat puis avec la rugosité de l'eau](img/godot/godot_lacs.jpg)

*Le lac Bontemps vu de 900 m. À gauche, avec la rugosité du sol : une tache sombre. À
droite, avec celle de l'eau : il reflète le ciel comme la mer au fond. Le petit lac du
premier plan, vu presque à la verticale, reste sombre : l'eau ne reflète presque rien
sous un angle raide (Fresnel).*

Les lacs font partie du terrain (le MNT Copernicus les aplanit à leur altitude) : c'est
le shader des tuiles qui les traite en eau. `make_tiles.py` recopie le masque d'eau douce
de la splat map ([05-textures.md](05-textures.md) : lacs du MNT ∪ OSM, 30 m, valeurs
intermédiaires au bord) dans `assets/tiles/lake_mask.png`, à la même emprise que
`coast_mask.png`. `terrain_tile.gdshader` y lit, en coordonnées monde :

- la **rugosité** : 0,9 au sol, 0,05 sur l'eau, comme le matériau USD
  ([07-usd.md](07-usd.md)) ;
- la **normale** : celle de l'eau, verticale (la texture de normales garde sinon le
  petit relief du MNT autour des berges), plus des **rides**. Ce sont deux couches de la
  texture de vagues de la mer (`wave_normal_tex` de `main.tscn`, passée par
  `TerrainTiles.wave_normal`), plus petites (37 et 11 m par répétition) et plus lentes
  (1,2 et 0,6 m/s) qu'en mer, qui glissent dans deux directions. Elles s'effacent entre
  300 m et 6 km : au loin, le lac redevient un miroir du ciel, et la texture ne
  scintille pas.

Le masque est resserré par `smoothstep(0,35, 0,65)` : de près, la rive suit sa ligne 0,5
au lieu d'un dégradé de 30 m. Un seul masque de 6 000 × 6 500 px (39 Mo sans perte en
mémoire vidéo) sert toutes les tuiles, comme celui de la côte.

Limite : une lagune au niveau de la mer (le lac Marville, sous 1 m dans le MNT) est
traitée en mer par le masque de côte, avec écume et ressac.

## Les nuages

![La couche de nuages à 1 500 m et ses ombres sur le terrain, vue oblique à 6 km](img/godot/godot_nuages.jpg)

*Les nuages vus de 6 km d'altitude, au sud-est du mont Ross. Les ombres portées
se voient sur la mer et sur le terrain. En vol, ils cachent trop l'île : le nœud
`Clouds` est caché dans `main.tscn` et ne s'affichera que dans les modes marche et 4×4.*

Une couche de stratocumulus à 1 500 m (le mont Ross la perce), qui dérive avec le vent
d'ouest :

- **Densité** (`clouds.gdshaderinc`) : un bruit lu à trois échelles, des zones nuageuses
  et claires (170 km) aux bords déchiquetés (9 km), seuillé avec un bord flou.
- **Couche visible** (`clouds.gdshader`) : transparente et non éclairée. Sur un plan,
  l'éclairage de Godot serait uniforme ; le shader simule le relief en comparant la
  densité au point et 500 m plus loin vers le soleil (bord éclairé ou côté ombragé). Vu
  de dessous, un nuage est d'autant plus gris qu'il est épais. Elle s'estompe quand la
  caméra la traverse et au loin.
- **Ombres** (`cloud_shadows.gdshader`) : la même couche, en *Shadows Only*, rendue
  seulement dans la shadow map du soleil, avec un seuil alpha (*alpha scissor*) car une
  shadow map ne connaît pas la transparence. Ombres jusqu'à 40 km de la caméra, comme
  celles du terrain.
- **Réglages** sur le nœud `Clouds` (`clouds.gd`) : `coverage` (part du ciel couverte,
  30 % par défaut), `altitude`, `wind`, `softness`. Le script mesure la répartition du
  bruit et en déduit le seuil (le quantile à 70 % pour 30 % de couverture), pose les
  réglages sur les deux matériaux et garde la couche (300 km de côté) sous la caméra.

`sun_direction` est recopiée à la main du nœud `Sun` : à reporter si l'on tourne le
soleil. `TIME` repart à zéro toutes les heures (`rendering/limits/time/time_rollover_secs`) :
les nuages sautent alors d'environ 30 km.

## Les noms de lieux

Les 1 225 toponymes de l'USD sont exportés en JSON par `names_to_json.py`
(`kerguelen_names.json`, 76 Ko : nom, type, altitude, position). Chaque lieu reçoit une **icône** (`Sprite3D`) et son **nom** (`Label3D`),
toujours face à la caméra et de taille constante à l'écran. Ce qui empêche l'écran d'être
illisible, c'est la **distance d'affichage**, propre à chaque famille : de 60 km pour les
îles à 6 km pour les rivières. Pour les sommets, elle dépend de l'altitude : de 5 km
(sommet de 200 m) à 60 km (1 400 m et plus). Au-delà, le nom s'estompe puis disparaît.

On peut aussi cacher une famille entière (touches `&` à `à`) ou tous les noms (F2) ;
F3 cache toute l'interface (HUD, barre, aide, minimap) pour un écran épuré. La
barre en haut à droite montre l'état de chaque famille (œil ouvert ou fermé) :

| `&` | `é` | `"` | `'` | `(` | `-` | `è` | `_` | `ç` | `à` |
|---|---|---|---|---|---|---|---|---|---|
| Peaks | Islands | Glaciers | Sea | Places | Coast | Lakes | Relief | Rivers | Land |

Les icônes sont dessinées par `make_icons.py` (PySide6, `QPainter`) : une pastille de la
couleur de la famille, avec un pictogramme blanc. Le script dessine aussi les yeux de la
barre et affiche les couleurs en GDScript (`FAMILY_COLORS`).

## Trouver un lieu

![Le menu des lieux : recherche « mont r », filtres par famille, Mont Ross sélectionné](img/godot/godot_menu.jpg)

Tab ouvre la liste des ~1 200 toponymes, avec une **recherche** qui ignore la casse et
les accents, et un **filtre** par famille. Une fois un lieu sélectionné :

- **Marquer** pose un marqueur sur le lieu ;
- **Y aller** le marque aussi et y fait **voler** la caméra : montée, cap vers le lieu,
  arrivée à 4 km avant lui et 1 500 m au-dessus, en le regardant. Une touche de
  déplacement interrompt le vol.

![Le marqueur sur le mont Ross : une colonne de lumière et une pointe à la couleur de la famille](img/godot/godot_marqueur.jpg)

Le marqueur est une colonne de lumière et une pointe, à la couleur de la famille du lieu.
La pointe tombe avec des rebonds, puis flotte et tourne. Il disparaît quand on arrive sur
place.

## L'altitude du sol

La caméra ne traverse pas le relief : elle reste au moins 5 m au-dessus du sol, ou de la
mer. Plutôt qu'une collision avec le maillage (un million de triangles), le jeu lit
l'altitude dans la grille du MNT : c'est direct, possible partout et sans moteur physique.

`dem_to_collision_grid.py` écrit le MNT 30 m dans `kerguelen_height_30.bin` : des int16
little-endian en **décimètres**, sans en-tête, 6000 colonnes × 6500 lignes (78 Mo), ligne
0 au nord, nodata à 0. L'int16 couvre ± 3 276,7 m au décimètre près : moitié moins de
mémoire qu'en float32, pour une précision bien meilleure que celle du MNT. `terrain.gd`
garde le fichier en octets et décode les quatre altitudes autour du point à chaque appel
(`decode_s16`, 1,4 µs l'appel) : le convertir en tableau de float doublerait la mémoire.
`Terrain.ground_height(x, z)` interpole ensuite entre ces quatre altitudes.

L'interpolation suit des **triangles** (diagonale nord-ouest → sud-est), comme les
maillages, et non une interpolation bilinéaire, qui s'en écarterait davantage. La grille
est celle des tuiles les plus fines, affichées près du sol : sur 2 000 points tirés au
hasard (à plus de 30 m d'altitude), l'écart au maillage RTIN de ces tuiles est de 0,5 m
en médiane, 2,5 m pour 99 % des points, 5 m au plus (l'erreur du RTIN lui-même).

| Écart au relief 30 m | Grille 120 m (avant) | Grille 30 m |
|---|---|---|
| médiane | 2,4 m | 0,5 m (au maillage RTIN) |
| 99 % des points | 24 m | 2,5 m |
| pire cas | 175 m (falaises) | 5 m |

Avec la grille 120 m, le sol réel dépassait le plancher de la caméra (5 m) sur 15 % de
l'île : on pouvait entrer dans les crêtes en rase-mottes.

## Le terrain en glTF

Godot n'importe pas l'USD. `export_gltf.py` fait lire `kerguelen.usda` par Blender
(même import que `build_scene.py`, [08-blender.md](08-blender.md)), puis écrit un `.glb`.
C'est ainsi que le projet affichait le terrain avant les tuiles, puis ses toponymes
(remplacés par `kerguelen_names.json`, 76 Ko au lieu de 100 Mo de maillage et de
textures). Le jeu ne s'en sert plus, mais l'export reste complet, pour qui voudrait le
terrain d'un seul bloc dans un autre moteur :

| Contenu | Dans le `.glb` | Adaptation |
|---|---|---|
| Maillage | le LOD choisi (`-- --lod 600` pour un fichier léger), normales | seul le jeu d'UV `st` : glTF ne connaît pas l'UDIM, `st_x3` / `st_x4` sont retirées |
| Albedo, normal map | textures du matériau | |
| Rugosité | texture *metallicRoughness* (G = rugosité) | calculée depuis le masque d'eau : glTF n'a pas de *Multiply Add* |
| Toponymes | un nœud par lieu (`Names/Peaks/Mont_Ross`) | attributs `kerguelen:*` en *extras* glTF : `node.get_meta("extras")["kerguelen:name"]` |
| Repère | X est, Y haut, −Z nord, 1 unité = 1 m, comme l'USD | la rotation Y-up → Z-up de l'import Blender est figée dans les données (`bake_root_rotation`) |

Le `.glb` et le cache `godot/.godot/` ne sont pas versionnés.

## La version web

`scripts/build_web.sh` exporte le jeu pour le navigateur dans `output/web/`
(`index.html`, moteur `.wasm` de 40 Mo, données `.pck` de 58 Mo ; GitHub Pages les envoie
compressés en gzip : ~45 Mo à télécharger), publié sur
[GitHub Pages](https://zool-rig.github.io/kerguelen-3d/).
Mise en ligne : le contenu de `output/web/` (plus un fichier `.nojekyll`) devient l'unique
commit de la branche `gh-pages`, poussée en force à chaque mise à jour.

Un lien vers la page partagé sur un réseau social ou une messagerie s'affiche avec une
image d'aperçu : balises Open Graph (`og:title`, `og:image`…) ajoutées à l'`index.html`
par le preset (`html/head_include` dans `export_presets.cfg`), et `preview.jpg`
(1200 × 630) composée par `web_preview.py` à partir d'une capture de `doc_godot.gd`, avec
le titre. Le script écrit aussi `output/social_preview.jpg` (1280 × 640) pour l'aperçu
du dépôt lui-même, à déposer à la main dans *Settings → General → Social preview*.
Il faut les modèles d'export de Godot 4.7.2 (*Editor → Manage Export Templates*, ou le
`.tpz` des releases de Godot dans `~/.local/share/godot/export_templates/4.7.2.stable/`).

```bash
scripts/build_web.sh                          # ~20 s
python -m http.server -d output/web 8000      # test : http://localhost:8000
```

Deux contraintes de GitHub Pages : pas de fichier de plus de **100 Mo**, et pas d'en-têtes
COOP / COEP, sans lesquels le navigateur refuse les threads WebAssembly. Le projet
importé pèse ~500 Mo, en un seul `.pck`. Le script copie donc `godot/` dans
`output/web_project/` et l'allège, sans toucher au projet de bureau :

| | Bureau | Web |
|---|---|---|
| Tuiles | 6 niveaux, jusqu'à 30 m | 5 niveaux, jusqu'à 60 m (le niveau 30 m pèse à lui seul ~300 Mo importé) |
| Textures des tuiles | S3TC (compressées pour le GPU, ~1 Mo la tuile) | WebP avec perte (`compress/mode=1`), décodées au chargement : ~10 fois plus léger |
| Altitude du sol | grille 30 m (78 Mo) | grille 60 m (19,5 Mo), un sommet sur deux comme les tuiles du niveau 4 |
| Threads | chargement des tuiles en tâche de fond | export sans threads (`variant/thread_support=false`) : les tâches s'exécutent sur le fil principal, d'où de petits à-coups au chargement des tuiles |

Le rendu web est toujours **Compatibility** (WebGL 2) : les shaders du projet y passent
sans changement. Le navigateur impose aussi quelques adaptations, actives seulement
sur le web (`OS.has_feature("web")`) : pas de capture de la souris ni de plein écran
avant un clic ; et, faute de disposition clavier connue, l'aide suppose AZERTY si le
navigateur est en français (hors Canada) et QWERTY sinon (`key_names.gd`). Les touches
elles-mêmes marchent sur toutes les dispositions : l'InputMap utilise les positions
physiques.

## Repères d'implémentation

La plupart des scripts ont été écrits à la main, pour apprendre Godot ; le terrain par
tuiles et les shaders de la mer et des nuages, décrits plus haut, sont l'œuvre de Claude.
Les notes ci-dessous sont les points qui ont demandé réflexion.

### Caméra libre (`fly_camera.gd`)

- **Souris** : `Input.mouse_mode = Input.MOUSE_MODE_CAPTURED` dans `_ready()`. Dans
  `_unhandled_input`, un `InputEventMouseMotion` donne `event.relative` (pixels) : lacet
  sur `rotation.y`, tangage sur `rotation.x` borné à ±89° (`clampf`). L'ordre d'Euler par
  défaut de Godot est YXZ : les deux angles restent indépendants, sans roulis.
- **Clavier** : actions de l'`InputMap` sur des touches *physiques* (position de la
  touche) : W, A, S, D sur un clavier QWERTY donnent Z, Q, S, D sur AZERTY. Construire une
  direction locale (x, y, z), puis la passer dans le repère de la caméra :
  `global_basis * dir`.
- **Vitesse** : l'île fait 180 km, une vitesse fixe ne va pas. La molette multiplie la
  vitesse (`MOUSE_BUTTON_WHEEL_UP` / `DOWN`), de 5 m/s à 50 km/s. Altitude bornée entre 5 m
  au-dessus du sol (`MIN_ALTITUDE_OFFSET`) et 100 km. Le plan *near* est à 2 m, et ses
  coins à presque 4 m de l'œil : plus bas, on verrait à travers le sol.

### Altitude du sol (`terrain.gd`, `camera_utils.gd`)

- **Du monde à la grille** : les altitudes sont au centre des pixels, d'où le −0,5 :
  `c = (x + 90000) / 120 − 0,5`, `r = (z + 110000) / 120 − 0,5`. La partie entière
  (`floori`) donne la cellule `(i, j)`, le reste la position dedans, `u` vers l'est et `v`
  vers le sud. Hors de la grille : 0.
- **Dans le triangle** : chaque cellule est coupée du nord-ouest au sud-est. Sur un plan,
  `u` multiplie la pente est-ouest et `v` la pente nord-sud, lues sur les bords droits du
  triangle :
  - nord-est (`u ≥ v`) : `h00 + u (h10 − h00) + v (h11 − h10)`
  - sud-ouest (`u < v`) : `h00 + u (h11 − h01) + v (h01 − h00)`
- `CameraUtils.min_altitude(terrain, pos, margin)` : le plus haut du sol et de la mer,
  plus une marge. La marge est un paramètre, elle dépend de la caméra.

### Minimap (`mini_map.gd`)

- La carte est une image fixe, `kerguelen_minimap.png` (`minimap_texture.py`, 120 m par
  pixel) : teintes d'altitude et ombrage du MNT, glaciers OSM, lacs, mer en dégradé selon
  la distance à la côte, trait de côte foncé tracé après réduction.
- Monde → carte : `u = (x + 90 000) / 180 000`, `v = (z + 110 000) / 195 000` (même
  emprise que le reste du projet), bornés à [0, 1] : hors de l'emprise, la flèche reste
  au bord. La flèche tourne avec le cap de la caméra ; un lieu marqué y apparaît comme une
  épingle qui pulse.
- Mipmaps à l'import et filtre *Linear Mipmap* : la carte est affichée à ~230 px de large,
  sans mipmaps le trait de côte scintillerait.

### HUD (`hud.gd`)

Rafraîchi toutes les 0,2 s. Tableau à deux colonnes construit dans `_ready()` depuis
`ROWS`, nombres à la française (virgule décimale, espace fine entre les milliers).
Vitesse lissée par une moyenne glissante (`SPEED_SMOOTHING`).

- **Lat / lon** : inverse de la Transverse Mercator sphérique, avec les rayons de courbure
  de l'ellipsoïde à −49,35° (M = 6 372 236,8 m, N = 6 390 461,7 m) :
  `D = φ0 + y/M`, `lat = asin(sin D / cosh(x/N))`, `lon = λ0 + atan2(sinh(x/N), cos D)`.
  Écart inférieur à 15 m avec GDAL sur toute l'emprise.
- **Lieu le plus proche** : les toponymes sont lus une fois dans `_ready()`
  (`PlaceLabels.load_toponyms()`), en (x, −z) comme la caméra ;
  recherche linéaire à la distance horizontale.

### Noms (`place_labels.gd`, `legend_bar.gd`)

- `Sprite3D` et `Label3D` en `billboard` et `fixed_size`, sur un ancrage remonté de 30 m
  (les lieux sont posés sur le MNT 30 m ; les tuiles lointaines, plus grossières, peuvent
  passer au-dessus). Le décalage du texte
  se déduit des `pixel_size` et de la taille de l'icône.
- Famille d'après `kerguelen:kind` (`FAMILY_OF_KIND`, copie de `FAMILIES` de
  `names_to_usd.py`) ; distance d'après `LABEL_DISTANCE_BY_FAMILY` (distance 3D :
  l'altitude de la caméra compte), avec un fondu sur 30 % de la distance
  (`visibility_range_end_margin`, en mètres).
- Sommets (`peak_distance`) : interpolation de 5 km à 200 m jusqu'à 60 km à 1 400 m, avec
  une puissance 1,5 pour écraser les sommets moyens (17 des 220 sommets visibles à 40 km
  ou plus).
- Un `Node3D` par famille sous `Locations` ; F2 cache le parent (l'état des familles est
  conservé). `legend_bar.gd` écoute les signaux `family_visibility_changed` et
  `all_visibility_changed`, s'estompe quand F2 cache tout et se masque avec le HUD (F3), comme l'aide et la minimap.

### Aide (`help_panel.gd`, `key_names.gd`)

Les lignes sont dans `ENTRIES` (actions, description). `KeyNames.key_text` lit les
touches dans l'`InputMap` et les traduit selon la disposition du clavier
(`DisplayServer.keyboard_get_label_from_physical` : `&` sur AZERTY, `1` sur QWERTY). Les
commandes hors `InputMap` (souris, molette, Échap, clic) sont écrites en clair.

### Menu des lieux (`places_menu.gd`, `utils.gd`)

- Liste triée par ordre naturel (`naturalnocasecmp_to`).
- Recherche : `Utils.fold` passe en minuscules et remplace les lettres accentuées (et
  l'apostrophe typographique) d'après une table, faute de normalisation Unicode en
  GDScript ; le nom replié est précalculé (`folded_name`).
- Filtres : une rangée de boutons à bascule, un bit par famille dans `family_filter`.
- Tant que le menu est ouvert, la souris est libre et la caméra ignore clavier et souris
  (`FlyCamera.controls_enabled`). Changer la recherche ou les filtres annule la
  sélection.

### Vol vers un lieu (`FlyCamera.fly_to`)

La caméra s'arrête à `STOP_DISTANCE` (horizontale, supérieure au `VISIBILITY_RANGE_END`
du marqueur pour qu'il reste visible) avant le lieu et `STOP_HEIGHT` au-dessus, dans
l'axe d'arrivée (cap actuel si l'on est pile au-dessus). Un `Tween` fait passer `t` de 0
à 1 et `_fly_step(t)` interpole : position linéaire plus une bosse `4 t (1 − t)`
(proportionnelle à la distance, assez pour franchir `FLY_MIN_PEAK`), cap par
`lerp_angle` (chemin le plus court), tangage en fin de vol. La position est ramenée
au-dessus du sol à chaque pas : en partant du fond d'une vallée, la trajectoire pourrait
traverser une pente raide. Durée proportionnelle à la
distance, bornée (`FLY_*`). Pendant le vol, la souris ne tourne plus la caméra ; une
touche de déplacement l'interrompt (`stop_flight`). Le vol ne touche pas à
`controls_enabled`, réservé aux menus.

### Grands plans et précision (`Sea`, `Clouds`)

Les shaders de la mer et des nuages calculent tout depuis la position monde du pixel
(`world_pos`, une *varying* écrite dans `vertex()`). Sur un plan de 2 000 km fait de
2 triangles, son interpolation en float32 se trompe de ~0,2 m, plus qu'un texel de vague
(0,12 m) : le premier plan se strie en vue rasante. Les plans sont donc subdivisés en
carrés de 10 km (`subdivide_width`, `subdivide_depth` du `PlaneMesh`).

### Marqueur (`marker.gd`, `shaders/`)

- `PlaceMarker.mark_at(position, couleur)` : colonne `Beam` (`marker_beam.gdshader` :
  translucide, fondu vers le haut, anneaux qui montent) et pointe `Pin/PinMesh`
  (`marker_pin.gdshader` : éclairée, lueur qui pulse).
- Taille constante à l'écran : échelle de `Pin` ∝ distance, comme `fixed_size` des
  `Label3D` ; la colonne s'élargit et s'allonge pour toujours dépasser la pointe. Tailles
  en pixels logiques (base 1280 × 720, stretch `canvas_items`).
- Animation par `Tween` : chute avec rebonds, puis flottement et rotation en boucle,
  sur `PinMesh` (enfant de `Pin`), donc ses déplacements suivent l'échelle.
- Disparition (`unmark()`) à moins de `VISIBILITY_RANGE_END` (distance horizontale), mais
  seulement après en être sorti une fois (`_armed`) : un lieu marqué sur place reste
  affiché.

## Les images de cette page

`scripts/doc_godot.gd` est un script `SceneTree` : il charge `main.tscn` sans rien
modifier au projet, pilote la caméra, le menu et le marqueur, affiche les nuages,
la teinte des tuiles ou le fil de fer (`Viewport.debug_draw`, albedo gris, sans mer ni
brouillard) le temps d'une capture, et capture le viewport. Il lui faut un
écran : la fenêtre s'ouvre puis se ferme seule. Avant chaque capture, il attend que les
tuiles de la vue soient chargées.

```bash
godot --path godot -s "$PWD/scripts/doc_godot.gd"     # → output/doc_renders/godot_*.png
python scripts/doc_figures.py godot_vue godot_depart godot_tuiles godot_menu \
    godot_marqueur godot_mer godot_nuages godot_quadtree godot_cote godot_rtin godot_lacs
```

L'animation du README vient de `scripts/doc_godot_video.gd` : un vol de caméra scripté
en quatre plans (l'île entière vue de 90 km puis la descente, le mont Ross, la mer près
de l'île Longue, le golfe du Morbihan),
enregistré par le *Movie Maker* de Godot (`--write-movie`). Celui-ci fait avancer le
temps du jeu d'exactement 1/15 s par image, quelle que soit la durée du rendu : les
vagues restent fluides même si la machine est lente. Avant chaque plan, la caméra
attend sur place que les tuiles soient chargées ; ces images d'attente sont retirées.
À 15 images/s, un plan en rase-mottes doit rester lent : quand le relief proche défile
de plus de ~10 px par image, il avance par sauts, et ses ombres semblent aller et venir.

```bash
rm -rf output/doc_renders/video && mkdir -p output/doc_renders/video
godot --path godot --resolution 1280x720 --fixed-fps 15 \
    --write-movie "$PWD/output/doc_renders/video/frame.png" -s "$PWD/scripts/doc_godot_video.gd"
python scripts/doc_figures.py kerguelen_vol          # → docs/img/index/kerguelen_vol.webp
```

L'animation est en WebP plutôt qu'en GIF : 5 Mo au lieu de 37 (le GIF, limité à 256
couleurs, code mal le scintillement des vagues).

---

[← 8. Blender](08-blender.md) · [Sommaire](README.md) · [Glossaire](glossaire.md)
