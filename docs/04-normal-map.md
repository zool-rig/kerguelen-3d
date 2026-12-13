# 4. Normal map

*Page en cours de réécriture : contenu repris de l'ancienne page terrain.*


Détail du relief à 30 m, appliqué à un maillage plus grossier (bake haute → basse
résolution fait en numpy). `build_lods.sh` en fait une par LOD, sauf au LOD 30 où le
maillage porte déjà tout le relief du MNT. À la main : d'abord le MNT à 30 m, même
projection, même emprise :

```bash
gdalwarp -overwrite \
  -t_srs "+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m" \
  -tr 30 30 -te -90000 -85000 90000 110000 \
  -r bilinear -dstnodata -9999 -co COMPRESS=DEFLATE -co PREDICTOR=3 -co TILED=YES \
  data/processed/kerguelen.vrt data/processed/kerguelen_local_30.tif

python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_120.tif \
  output/kerguelen_normal_30_lod120.png
```

- Espace **tangent**, convention **OpenGL** (vert = +v = nord) : Blender et Godot.
  Dans Maya, régler le bump 2D sur *Tangent Space Normals*.
- Le repère tangent est celui du maillage (T = est, B = nord, N = normale du
  maillage interpolée) : la map ne contient que le détail que le maillage n'a pas.
  Elle n'est donc valable que pour le maillage du même MNT (`lodN` ↔
  `kerguelen_local_N.tif`), avec le même `--exag` (option du script, défaut 1).
  Au LOD 600, elle porte presque tout le relief.
- Mer et nodata : normale plate (0,5 ; 0,5 ; 1).
- Maillage quelconque (RTIN) : `--mesh terrain.usdc`. La normale du maillage n'est
  plus la grille du MNT grossier interpolée en bilinéaire, mais celle des sommets du
  maillage USD, interpolée en barycentrique sur ses triangles (rastérisation numba ;
  polygones de côte en éventail), comme au rendu. Vérifié : sur le maillage grille du
  LOD 120, `--mesh` redonne la normal map bilinéaire à 0,16° près (médiane ; écarts dus
  à la découpe des quads en triangles). Sur `lod30_rtin20_c60`, des rendus Storm
  (`usdrecord`, vues de 10 × 10 km, lumière rasante du nord-ouest) s'écartent de la
  grille 30 m de (luminance moyenne, échelle 0–1) :

  | Zone                             | sans normal map | avec normal map |
  |----------------------------------|----------------:|----------------:|
  | mont Ross (intérieur, glaciers)  |          0,0149 |          0,0016 |
  | Port-aux-Français (côte)         |          0,0018 |          0,0008 |

  Le détail perdu sur les grands triangles revient ; le contour de la côte au pas de
  60 m reste pratiquement celui de la grille 30 m.

```bash
python scripts/dem_to_normalmap.py \
  data/processed/kerguelen_local_30.tif data/processed/kerguelen_local_30.tif \
  output/kerguelen_normal_30_lod30_rtin20_c60.png --mesh output/terrain_lod30_rtin20_c60.usdc
```
- Dans Blender, charger l'image en *Non-Color*. Environ 25 s et 3 Go de RAM.

