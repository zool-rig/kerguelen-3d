# 7. L'USD : un fichier pour tout assembler

![Le même fichier kerguelen.usda rendu par Storm avec quatre sélections de variants](img/usd/usd_variants.jpg)

*Le mont Ross vu du sud, rendu par Storm (le moteur d'usdview) à partir du **même
fichier** `output/kerguelen.usda`, seules les sélections de variants changent. À 14 km,
la normal map rattrape presque tout le maillage 600 m : on ne voit la différence qu'aux
contours des glaciers et des crêtes. La texture 10 m ne se remarque qu'en s'approchant.*

Les pages précédentes produisent beaucoup de fichiers : cinq maillages, une normal map
par maillage, des textures en trois résolutions, les toponymes. `assemble_usd.py` les
réunit dans une **racine** de moins d'1 Mo, `output/kerguelen.usda`, qui ne contient
presque rien elle-même : elle référence les autres fichiers et dit comment les
combiner. C'est le seul fichier à ouvrir, dans usdview, Maya ou Blender.

## Ce que contient la racine

![Schéma : la racine kerguelen.usda et les fichiers qu'elle assemble](img/usd/usd_fichiers.png)

```
/Kerguelen                 Xform, defaultPrim
  variantSet lod      = lod30 | lod60 | lod120 (défaut) | lod600 | lod30_rtin20_c60
  variantSet textures = tex30m (défaut) | tex10m | tex7m5      (selon les fichiers présents)
  Terrain                  payload @./terrain_<variant lod>.usdc@</Kerguelen/terrain>
    kerguelen:resolution   résolution du MNT du maillage (m)
    kerguelen:rtinMaxError seuil RTIN (m), variants RTIN seulement
    kerguelen:rtinCoast    pas de la côte (m), variants _cC seulement
    material:binding       → /Kerguelen/Looks/Terrain
  Looks/Terrain            Material UsdPreviewSurface (voir plus bas)
  Names                    référence @./kerguelen_names.usda@, si le fichier existe
```

Trois mécanismes de composition, chacun pour une raison :

| Mécanisme | Où | Pourquoi |
|---|---|---|
| **variantSet** | `lod`, `textures` | **choisir** une version parmi plusieurs (des sublayers, eux, s'empileraient) |
| **payload** | `Terrain` | ne lire le maillage que s'il est sélectionné **et** chargé |
| **référence** | `Names` | les toponymes, toujours présents, écrits par un autre script |

Les chemins sont relatifs (`./terrain_lod120.usdc`) : on peut déplacer `output/` d'un
bloc.

## Choisir le maillage : variantSet `lod` et payloads

Chaque maillage reste dans son propre `.usdc`, écrit par `tif_to_usd.py`
([02-maillage.md](02-maillage.md), [03-rtin.md](03-rtin.md)) :

| Variant | Fichier | Sommets | Taille |
|---|---|---:|---:|
| `lod600` | `terrain_lod600.usdc` | 26 727 | 2 Mo |
| `lod120` (défaut) | `terrain_lod120.usdc` | 541 938 | 26 Mo |
| `lod60` | `terrain_lod60.usdc` | ~2 M | 97 Mo |
| `lod30_rtin20_c60` | `terrain_lod30_rtin20_c60.usdc` | 324 010 | 18 Mo |
| `lod30` | `terrain_lod30.usdc` | 8 132 094 | 375 Mo |

Le variant `lod` ne fait qu'une chose : changer la cible du **payload** de
`/Kerguelen/Terrain`. Un payload est une référence à chargement différé. Seul le
fichier sélectionné est lu, et une scène ouverte sans charger les payloads n'en lit
aucun : la hiérarchie, le matériau et les noms s'affichent tout de suite, même avec le
LOD 30 sélectionné.

```python
from pxr import Usd
stage = Usd.Stage.Open("output/kerguelen.usda", Usd.Stage.LoadNone)   # 0,07 s, aucun maillage lu
root = stage.GetPrimAtPath("/Kerguelen")
root.GetVariantSet("lod").SetVariantSelection("lod30_rtin20_c60")
root.GetVariantSet("textures").SetVariantSelection("tex10m")
stage.Load("/Kerguelen/Terrain")                                      # lit ce maillage-là seulement
```

Le payload vise directement le prim `</Kerguelen/terrain>` du fichier : le `Mesh`
arrive en `/Kerguelen/Terrain`, sans Xform intermédiaire.

Le variant `lod` porte aussi la **normal map** du maillage
(`kerguelen_normal_30_<variant>.png`) : elle encode l'écart entre le relief 30 m et
*ce* maillage-là ([04-normal-map.md](04-normal-map.md)), elle change donc avec lui. Au
LOD 30, le maillage a déjà tout le détail, il n'y a pas de normal map.

## Le matériau

![Schéma : le réseau de shaders du matériau Terrain](img/usd/usd_materiau.png)

Un seul matériau, `/Kerguelen/Looks/Terrain`, lié au terrain. Il n'utilise que
**UsdPreviewSurface** et ses nœuds standard : c'est le seul matériau que tous les
logiciels lisent (usdview, Maya, Blender, Houdini).

| Nœud | Type | Rôle |
|---|---|---|
| `Surface` | `UsdPreviewSurface` | metallic 0 |
| `StReader` | `UsdPrimvarReader_float2` | lit la primvar `st` (UV de 0 à 1 sur l'emprise) |
| `Albedo` | `UsdUVTexture`, sRGB | couleur ([05-textures.md](05-textures.md)) → `diffuseColor` |
| `Water` | `UsdUVTexture`, raw | masque d'eau `r` → `roughness`, scale −0,85, bias 0,9 |
| `Normal` | `UsdUVTexture`, raw | normal map → `normal`, scale 2, bias −1 (variant `lod`, sauf LOD 30) |
| `UdimSt` | `UsdPrimvarReader_float2` | lit `st_x3` ou `st_x4` à la place de `st` (variants `tex10m`, `tex7m5`) |

**Remapper sans nœud de calcul.** UsdPreviewSurface n'a pas de *Map Range* ni de
*Multiply*. Mais `UsdUVTexture` a deux entrées, `scale` et `bias`, et sa sortie vaut
`texture × scale + bias`. Cela suffit pour les deux remappages :

- **rugosité** : le masque d'eau vaut 0 sur terre et 1 sur un lac ;
  0 × (−0,85) + 0,9 = **0,9** (terre mate), 1 × (−0,85) + 0,9 = **0,05** (lac
  brillant, d'où les reflets sur les lacs des rendus) ;
- **normal map** : une image stocke [0, 1], une normale va de −1 à 1 ;
  t × 2 − 1 fait la conversion.

**Chaque variant n'ajoute que ce qui dépend de lui.** La partie commune (Surface,
StReader, les connexions) est écrite hors des variants. Le variant `lod` ajoute le nœud
`Normal` et son fichier. Le variant `textures` donne les chemins d'`Albedo` et de
`Water` et, en UDIM, le nœud `UdimSt`. Les 5 × 3 combinaisons fonctionnent sans
dupliquer le matériau (vérifié avec `usdchecker` et un rendu par combinaison).

## Les textures haute résolution : UDIM

Les variants `tex10m` et `tex7m5` pointent vers les tuiles UDIM de `hires_textures.py`
([05-textures.md](05-textures.md)) : `udim/kerguelen_albedo_x3.<UDIM>.png`, où le
logiciel remplace `<UDIM>` par le numéro de la tuile (1001, 1002…). Chaque tuile occupe
un carré unité de l'espace UV, alors que `st` va de 0 à 1 sur toute l'île. Il faut
donc des UV multipliées par 3 (ou 4).

La solution naturelle serait un nœud `UsdTransform2d` (st × 3) dans le matériau. Mais
Storm 24.11 (l'usdview livré avec mayaUsd) ne compile pas `UsdTransform2d` combiné à
une texture UDIM (`undefined variable HdGet_…_st_transform2d`). D'où des UV déjà
multipliées, écrites dans chaque maillage par `tif_to_usd.py --udim` : les primvars
`st_x3` et `st_x4`. `st` reste de 0 à 1 pour les textures 30 m.

## Les noms

`/Kerguelen/Names` référence `kerguelen_names.usda`, écrit par `names_to_usd.py` : un
Xform par lieu, rangé par famille, posé à l'altitude du MNT ([06-osm.md](06-osm.md)).
Les noms ne dépendent d'aucun variant : ils sont toujours là. Les rendus ci-dessus les
désactivent (`active = false`) pour ne montrer que le terrain.

## Conventions

| | Valeur |
|---|---|
| Unités | `metersPerUnit = 1` |
| Axes | `upAxis = "Y"`, X vers l'est, **−Z vers le nord** |
| Origine | (0, 0) au centre de l'archipel (projection locale, [01-mnt.md](01-mnt.md)) |
| Prim par défaut | `/Kerguelen` (`defaultPrim`) |
| Maillage | normales par sommet (`vertex`), `subdivisionScheme = none` |
| UV | `primvars:st` de 0 à 1 bord à bord ; `st_x3`, `st_x4` pour l'UDIM |
| Format | `.usdc` pour les maillages ; `.usda` pour la racine et les noms (petits, lisibles) |
| Exagération | ×1 dans l'USD ; exagérer seulement dans le logiciel, pour voir |

`−Z vers le nord` vient de l'ordre des lignes du raster (ligne 0 au nord) et du repère
Y-up droit : avec X à l'est et Y en haut, Z pointe vers le sud.

## Dans les logiciels

- **usdview** : les variants se choisissent dans l'onglet *Metadata* du prim
  `/Kerguelen`. `usdrecord` (même dossier) fait le même rendu en ligne de commande :
  c'est lui qui produit l'image en tête de page.
- **Blender** importe tout le matériau UsdPreviewSurface. Il n'a pas de sélecteur de
  variants : `build_scene.py` écrit un petit calque qui fixe les sélections avant
  l'import ([08-blender.md](08-blender.md)).
- **Godot** ne lit pas l'USD : il affiche des tuiles taillées dans le MNT et les
  textures (`make_tiles.py`), et reçoit les noms par un glTF exporté de Blender
  (`export_gltf.py`, [09-godot.md](09-godot.md)).

## Commandes

```bash
scripts/build_lods.sh                    # maillages, normal maps, puis assemble_usd.py
python scripts/assemble_usd.py [--lod lod120] [--textures tex30m]   # sélections par défaut
usdchecker output/kerguelen.usda          # « Success! »
```

Avec les binaires OpenUSD de NVIDIA (`~/usd_root`), `usdchecker` ne trouve pas seul son
Python embarqué : `source ~/usd_root/scripts/set_usd_env.sh`, puis
`PYTHONHOME=~/usd_root/python usdchecker output/kerguelen.usda`.

`assemble_usd.py` ne crée que les variants dont les fichiers existent. Les textures
venant après les maillages, le relancer après `splat_to_albedo.py` et après
`hires_textures.py` (variants UDIM). `build_all.sh` s'en charge.

Les figures de cette page : `python scripts/doc_figures.py usd_variants usd_fichiers
usd_materiau` (rendus Storm par `usdrecord`, dans `output/doc_renders/`).

---

[← 6. Les noms (OSM)](06-osm.md) · [Sommaire](README.md) · [8. Blender →](08-blender.md)
