# 8. Blender : la scène reconstruite par script

![Le viewport de Blender autour du mont Ross, avec les noms des sommets, glaciers et lacs](img/blender/blender_noms.jpg)

*Le viewport de Blender en Material Preview, autour du mont Ross, avec trois familles de
noms affichées (sommets, glaciers, lacs). Tout vient de `kerguelen.usda` : maillage,
textures, normal map, noms.*

`scenes/kerguelen.blend` n'est pas versionné : c'est `build_scene.py` qui le
reconstruit, en ~4 s, à partir d'une scène vide. Le `.blend` est réécrit à chaque
lancement : un réglage qu'on veut garder se fait dans le script, pas dans le fichier.

```bash
blender -b --python scripts/build_scene.py                         # écrit scenes/kerguelen.blend
blender --python scripts/build_scene.py                            # ouvre la scène sans l'écrire
```

Le script fait très peu, parce que l'USD porte presque tout ([07-usd.md](07-usd.md)) :
il importe la racine, puis ajoute ce que l'USD ne décrit pas (lumière, réglages du
viewport) et range les noms.

## Ce que l'import USD apporte

L'import USD de Blender 5.3 lit le maillage et **tout le matériau UsdPreviewSurface**,
sans retouche :

![L'éditeur de shaders de Blender sur le matériau Terrain importé](img/blender/blender_materiau.jpg)

| USD (`/Kerguelen/Looks/Terrain`) | Blender, après import |
|---|---|
| `UsdPreviewSurface` | *Principled BSDF* |
| `UsdPrimvarReader_float2` (`st`, `st_x3`, `st_x4`) | *UV Map* sur le jeu d'UV du même nom |
| `UsdUVTexture` (y compris `<UDIM>`) | *Image Texture* (tuiles UDIM comprises), espace de couleur conservé |
| `scale` / `bias` du masque d'eau | *Multiply Add* (× −0,85 + 0,9), puis *Separate Color* pour le canal R |
| `UsdUVTexture` de la normal map, scale 2 / bias −1 | *Normal Map* en espace tangent, OpenGL, sur l'UV `st` |

Côté maillage, l'import :
- convertit le repère Y-up de l'USD en Z-up Blender (rotation de 90° autour de X sur
  l'objet) : dans Blender, X est à l'est, Y au nord, Z en haut ;
- reprend les normales du fichier comme *normales personnalisées* : pas besoin de
  *Shade Smooth*, et l'ombrage est celui du MNT, pas celui recalculé sur les triangles ;
- prend `st` comme UV active, qui sert aussi aux tangentes de la normal map.

## Ce que le script ajoute

| Réglage | Valeur | Pourquoi |
|---|---|---|
| Filtrage des textures | *Cubic* | l'import laisse *Linear*, qui fait des marches vues de près |
| Soleil | ~25° au-dessus de l'horizon, du nord-ouest, diamètre 0,526° | relief lisible, ombres douces comme le vrai soleil |
| World | bleu-gris, intensité 0,2 | un peu de lumière dans les ombres |
| Clipping | 1 m à 500 km | l'île fait ~155 km : avec les valeurs par défaut, elle disparaît |
| Vue | perspective plongeante depuis le sud, cadrée sur l'île | sinon la vue reste à quelques mètres de l'origine |
| Overlays | grille, axes et lignes de relation masqués | à cette échelle, ce ne sont que des traits parasites |
| Shading | *Solid* à l'ouverture | *Material Preview* charge toutes les textures au démarrage ; le passer à la main (Z) |
| Moteur | EEVEE, *AgX* | |

Les valeurs sont en tête du script (`SUN`, `WORLD`, `CLIP`).

## Les noms

![La fenêtre de Blender : l'île entière avec les noms, l'Outliner rangé par familles](img/blender/blender_interface.jpg)

*L'île entière avec les familles affichées par défaut (sommets et lieux habités). À
cette distance, les noms se chevauchent : on n'affiche que les familles utiles, et on
s'approche.*

Chaque lieu de `/Kerguelen/Names` ([06-osm.md](06-osm.md)) arrive comme un **Empty**
posé sur le relief. Le script :

1. le **renomme** avec son vrai nom (`kerguelen:name`, accents compris), précédé d'une
   icône de famille : ⛰ sommets, ❄ glaciers, 🏞 relief, 🏝 îles, 🏖 côte, ⚓ mer, 💧 lacs,
   〰 rivières, 🏠 lieux habités, 🌿 milieux. Blender embarque Noto Emoji et les
   affiche en monochrome. Un nom en double reçoit `.001` ;
2. affiche ce nom dans le viewport (*Object › Viewport Display › Name*) ;
3. remplace les Empties de famille de l'USD, tous à l'origine, par des **collections**
   `Names › Peaks`, `Lakes`… Ce sont elles qui servent d'interrupteurs.

Dans l'Outliner :

| Action | Effet |
|---|---|
| clic sur l'œil d'une famille | montre ou cache cette famille |
| Ctrl + clic sur l'œil | n'affiche qu'elle |
| clic sur l'œil de `Names` | coupe ou rallume toutes les étiquettes |

Les familles visibles à l'ouverture se choisissent avec `--names` (défaut
`Peaks,Places` ; `all`, `none`). La capture en tête de page :
`--names Peaks,Glaciers,Lakes`.

## Choisir le maillage et les textures

```bash
blender -b --python scripts/build_scene.py -- --lod 60             # maillage 60 m (défaut 120)
blender -b --python scripts/build_scene.py -- --lod 30_rtin20_c60  # RTIN (MNT 30 m, seuil 20 m, côte 60 m)
blender -b --python scripts/build_scene.py -- --textures tex10m    # textures UDIM 10 m (tex7m5 : 7,5 m)
blender -b --python scripts/build_scene.py -- --names Peaks,Lakes  # familles de noms visibles
```

`--udim 3` et `--udim 4` sont des raccourcis pour `--textures tex10m` et `tex7m5`.

L'import USD de Blender ne propose pas de choisir un variant : il suit la sélection
enregistrée dans le fichier. Le script importe donc un petit calque temporaire qui
sous-calque `kerguelen.usda` et ne change que les sélections (une opinion plus forte) :

```
#usda 1.0
(
    defaultPrim = "Kerguelen"
    metersPerUnit = 1
    upAxis = "Y"
    subLayers = [@/…/output/kerguelen.usda@]
)

over "Kerguelen" (
    variants = {
        string lod = "lod60"
        string textures = "tex30m"
    }
)
{
}
```

`upAxis` et `metersPerUnit` sont relus sur le calque ouvert, pas sur la racine : il
faut les répéter. Le script vérifie d'abord que les variants demandés existent.

Ordres de grandeur à l'import : ~0,5 s au LOD 120. Le LOD 30 (8 M de sommets) prend
~10 s et 3,7 Go de RAM ; le RTIN `lod30_rtin20_c60` donne presque le même rendu pour 25
fois moins de sommets ([03-rtin.md](03-rtin.md)).

## Les images de la documentation

Deux autres scripts Blender produisent les images de cette documentation, à partir du
même import (ils réutilisent `build_scene.py`) :

- `doc_renders.py` (`blender -b`) : rendus Cycles des pages maillage, RTIN et normal map
  (découpe d'un carré du terrain, fil de fer éventuel, caméra oblique) ;
- `doc_screens.py` : les captures de cette page. Il ouvre une vraie fenêtre (il faut un
  écran), passe en Material Preview, prend les captures avec
  `bpy.ops.screen.screenshot*`, puis se ferme seul. À lancer avec `--factory-startup`,
  qui laisse les préférences de l'utilisateur intactes et permet de couper l'écran
  d'accueil.

## Commandes

```bash
blender -b --python scripts/build_scene.py [-- [fichier.blend] [--lod N] [--textures T] [--names F]]
blender --factory-startup --python scripts/doc_screens.py   # captures → output/doc_renders/
```

Prérequis : `output/kerguelen.usda` ([07-usd.md](07-usd.md)) et les fichiers qu'il
référence. En mode `-b`, Blender garde l'ancienne version du `.blend` en
`kerguelen.blend1`.

Les figures de cette page : `blender --factory-startup --python scripts/doc_screens.py`,
puis `python scripts/doc_figures.py blender_noms blender_interface blender_materiau`.

---

[← 7. L'USD](07-usd.md) · [Sommaire](README.md) · [9. Godot →](09-godot.md)
