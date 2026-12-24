# 5. Texture procédurale : colorer l'île

![L'île entière : classes de surface de la splat map, et l'albedo qui en découle](img/textures/tex_apercu.jpg)

*À gauche, la part de chaque surface (splat map) ; à droite, la couleur de base
(albedo) calculée à partir d'elle. Le carré rouge est la zone détaillée plus bas.*

Il n'existe pas de carte d'occupation du sol des Kerguelen à 30 m (voir
[sources.md](sources.md)). La texture est donc **procédurale** : des règles déduisent
de la forme du relief ce qui recouvre le sol (neige, roche, éboulis, végétation,
lacs). Elles s'appuient sur les glaciers et les lacs d'OpenStreetMap
([06-osm.md](06-osm.md)) et sont calées sur des images satellite et sur la verdure
mesurée par MODIS.

Le résultat tient en trois images sur la grille 30 m, alignées sur les UV du maillage
([01-mnt.md](01-mnt.md)) :

- la **splat map** (RGBA 8 bits) : un canal par surface, R neige / glace, G roche,
  B éboulis / désert de froid, A végétation ;
- le **masque d'eau** des lacs (8 bits). Sur terre, splat map + eau = 255 ;
- l'**albedo** (sRGB), la couleur de base.

## 1. Les couches dérivées du MNT

![Altitude, pente, northness, eastness, TPI et lacs sur un carré de 12 km](img/textures/tex_couches.jpg)

*Le carré de 12 km au nord-est de la calotte Cook (en rouge sur la carte du haut).*

`derive_layers.sh` calcule à partir du MNT 30 m tout ce dont les règles ont besoin.
Toutes les couches sont dans `data/processed/derived/`, sur la même grille
(6000 × 6500, nodata −9999) :

| Fichier | Contenu | Outil |
|---|---|---|
| `land.tif` | 1 = terre (altitude > 1 m), 0 = mer ou nodata | `gdal_calc.py` |
| `slope.tif` | pente en degrés | `gdaldem slope` |
| `aspect.tif` | exposition en degrés, 0 = nord, sens horaire ; plat = nodata | `gdaldem aspect` |
| `northness.tif` | cos(aspect) · sin(pente) : +1 sur un versant raide face au nord (au soleil dans l'hémisphère sud), 0 sur le plat | `derive_layers.py` |
| `eastness.tif` | sin(aspect) · sin(pente) : +1 face à l'est, −1 face à l'ouest (aux vents dominants) | `derive_layers.py` |
| `tpi_90.tif` | altitude − moyenne des 8 voisins (m) : > 0 sur les crêtes, < 0 dans les creux | `gdaldem TPI` |
| `tpi_300.tif`, `tpi_1500.tif` | idem sur des carrés de 630 m et 3 030 m | `derive_layers.py` |
| `coast_dist.tif` | distance à la mer la plus proche (m), 0 en mer | `gdal_proximity.py` |
| `sea_dist.tif` | distance à la terre la plus proche (m), 0 sur terre : couleur et écume de la mer dans Godot ([09-godot.md](09-godot.md#la-mer)) | `gdal_proximity.py` |
| `lakes_raw.tif` | 1 = pixel dont les 8 voisins ont exactement la même altitude (lac aplani par Copernicus, voir [01-mnt.md](01-mnt.md)), dilaté d'un pixel | `derive_layers.py` |
| `lakes.tif` | `lakes_raw` sans les groupes de moins de 20 pixels (1,8 ha) : ~190 km² de lacs | `gdal_sieve.py` |

Le nord d'`aspect` est celui de la grille de la projection locale, à moins de 1,5° du
vrai nord sur l'emprise. Les lacs et autres zones plates n'ont pas d'exposition
(`aspect` en nodata, `northness` et `eastness` à 0).

## 2. Les règles

Chaque surface reçoit un **poids entre 0 et 1**, calculé par une règle dans
`class_weights` (`splat.py`). Une règle multiplie des facteurs, un par condition, et
chaque facteur est un `smoothstep` : 0 d'un côté d'un seuil, 1 de l'autre, avec une
transition douce plutôt qu'une marche.

![Anatomie de la règle de neige : facteur altitude, facteur pente](img/textures/tex_regle.png)

*La règle de neige. La limite des neiges monte de 100 m sur les versants tournés vers
le nord, au soleil dans l'hémisphère sud, et descend d'autant à l'ombre. Les parois de
plus de 55° ne retiennent pas la neige.*

Multiplier, c'est un « ET » : un seul facteur nul annule le poids. Pour un « OU », on
prend le maximum de deux poids. Les quatre règles :

- **neige** (saisonnière) : au-dessus d'une limite des neiges qui varie d'ouest en est
  (`SNOW_LINE` au centre, `SNOW_LINE_PER_KM` vers l'est : plus basse à l'ouest, sous les
  vents humides) et selon l'exposition, sauf sur les parois raides ;
- **roche** : parois raides (au-delà de ~35°, rien ne tient) OU crêtes exposées en
  altitude (TPI 300 m positif), balayées par le vent ;
- **éboulis / désert de froid** : le haut des plateaux, trop froid pour la végétation et
  sous la limite des neiges (le *fellfield*) OU les talus au pied des parois ;
- **végétation** : basse altitude et pente faible, sous une limite (`VEG_LINE`) qui
  monte au soleil et dans les creux abrités, plus une frange côtière dense sur les
  premières centaines de mètres (embruns, apports des oiseaux marins).

Les poids sont ensuite normalisés (somme = 1 sur terre), puis deux couches passent
**par-dessus**, comme des calques, avec la priorité **eau > glace permanente > règles** :

- la **glace permanente** : les glaciers d'OSM (`osm_glaciers.tif`), imposés dans le
  canal R. La règle de neige ne décrit donc que la neige saisonnière ;
- les **lacs** : l'union des lacs du MNT et de l'eau douce d'OSM. Les deux masques
  binaires sont flous (sigma ≈ 1,4 pixel) puis seuillés en douceur autour de 0,5, ce qui
  arrondit les marches d'escalier des pixels.

![Les 4 canaux de la splat map, le masque d'eau et l'albedo](img/textures/tex_canaux.jpg)

*Le même carré de 12 km. En blanc, un poids de 1. La glace de la calotte Cook (en bas à
gauche) vient d'OSM ; les petites taches de neige sur les sommets viennent de la règle.*

## 3. Comment la splat map est stockée

![La splat map telle qu'elle est stockée : canaux RGB, canal alpha, valeurs de trois pixels](img/textures/tex_stockage.jpg)

La splat map est un PNG **RGBA 8 bits** de 6000 × 6500 pixels
(`output/kerguelen_splat_30.png`). Chaque pixel couvre 30 × 30 m et range **quatre
poids**, un par canal, de 0 à 255 :

| Canal | Surface | 255 veut dire |
|---|---|---|
| R | neige / glace | tout le pixel est enneigé |
| G | roche | tout le pixel est de la roche nue |
| B | éboulis / désert de froid | tout le pixel est en éboulis |
| A | végétation | tout le pixel est végétalisé |

Les lacs sont dans un second PNG, 8 bits, à un seul canal
(`output/kerguelen_water_30.png`), car il n'y a pas de cinquième canal. Sur terre, les
cinq valeurs font toujours **255 au total** : ce sont des proportions. Un pixel au bord
d'un lac vaut par exemple 127 en végétation et 128 en eau. En mer, tout vaut 0.

Ouverte dans un visualiseur d'images, la splat map est donc étrange (à gauche) : la
neige y est rouge, la roche verte, les éboulis bleus, et la végétation n'apparaît que
dans le canal alpha (au milieu), où beaucoup de logiciels la prennent pour de la
transparence. Ce ne sont pas des couleurs à regarder mais des **poids** : le shader, ou
`splat_to_albedo.py`, les multiplie par une couleur par surface et additionne.

Pourquoi stocker des poids plutôt que la couleur finale ? Les mêmes poids servent à
plusieurs choses : l'albedo, mais aussi un shader qui plaquerait une texture de détail
par surface (herbe, rocher, neige) vue de près, et plus tard la simulation (où pousse
la végétation, où vivent les lapins).

## 4. L'albedo

`splat_to_albedo.py` mélange une couleur par surface (`PALETTE`), pondérée par la
splat map. Le mélange se fait en espace **linéaire**, pas en sRGB, pour que les
transitions ne s'assombrissent pas. Une légère variation de luminosité (`VARIATION`,
±12 %) casse l'uniformité. Les lacs reçoivent `LAKE_COLOR`, une eau sombre.

Les couleurs d'éboulis et de végétation sont mesurées sur une image satellite : vue
d'en haut, l'île est brun-kaki, et le vert franc y est rare. En mer, l'albedo reprend la
couleur de la végétation pour éviter un liseré sombre au trait de côte, puisque le
maillage ne couvre pas la mer.

## 5. Caler les règles sur la réalité

Les seuils des règles sont des points de départ. Les paramètres réglables sont
regroupés dans `PARAMS`, en tête de `splat.py`, et chacun est calé sur une référence
extérieure. Deux surfaces ont demandé du travail : la neige et la végétation.

### La neige et les glaciers

**Le problème.** Une seule règle de neige (« au-dessus d'une altitude ») ne peut pas
décrire à la fois la neige de saison et les glaciers. On l'a mesuré en comparant la
règle aux 470 km² de glaciers d'OpenStreetMap (`compare_osm.py`) :

![Règle de neige seule contre glaciers OSM, et altitude des deux](img/textures/tex_glaciers.jpg)

*À gauche, l'ouest de l'île : en bleu, la neige de la règle tombe sur un glacier OSM ;
en orange, un glacier que la règle manque ; en violet, de la neige hors des glaciers.
À droite, l'altitude des pixels de chaque masque.*

- les **langues glaciaires** (en orange) descendent bas (5 % des pixels de glacier sont
  sous 330 m), bien sous la limite des neiges : la règle les manque ;
- à l'inverse, la règle met de la neige sur des sommets qui ne portent pas de glacier
  (en violet) : c'est la neige de saison.

L'accord se mesure par l'**IoU** (intersection sur union : surface où les deux sont
d'accord, divisée par la surface couverte par l'un ou l'autre ; 1 = identiques). Il
n'est que de 0,49.

**La solution.** On sépare les deux phénomènes :

1. la **glace permanente** vient des glaciers d'OSM, imposée telle quelle dans le
   canal R (voir les priorités plus haut) ;
2. la règle ne décrit plus que la **neige saisonnière**. Sa limite, `SNOW_LINE` au
   centre de l'île, et sa pente d'ouest en est, `SNOW_LINE_PER_KM`, sont calées à l'œil
   sur des images satellite (`references/`, non versionnées).

![Neige saisonnière avec SNOW_LINE 700 m et 600 m](img/textures/tex_neige.jpg)

*Deux réglages. 700 m et 3 m/km (le défaut) reproduisent la fin de l'été : il ne reste
de la neige que sur la calotte Cook, le Rallier du Baty et le sommet du mont Ross.
600 m et 4 m/km ressemblent à une saison plus enneigée.*

### La végétation

**Le problème.** La limite de la végétation (`VEG_LINE`, et sa pente d'ouest en est
`VEG_LINE_PER_KM`) ne se voit pas bien à l'œil sur une image satellite : la végétation
des Kerguelen est souvent rase et brune.

**La référence.** Le satellite MODIS mesure depuis 2003 le **NDVI**, un indice de
végétation tiré du rouge et du proche infrarouge. Lemettais et al. (2025) en ont résumé
vingt ans par une analyse en composantes principales ; la première composante (**PC1**)
mesure la verdure moyenne de chaque pixel de 250 m.

**La mesure.** PC1 n'a pas d'unité et notre poids de végétation est une proportion :
on ne peut pas les comparer directement. On demande seulement qu'ils soient **rangés
dans le même ordre** : « plus vert chez MODIS » doit donner « plus de végétation chez
nous ». C'est ce que mesure la **corrélation de Spearman** (la corrélation des rangs :
1 si les deux classements sont identiques, 0 s'ils n'ont aucun rapport). On la calcule
sur des blocs de 240 m (l'échelle de MODIS), en ne gardant que les blocs presque
entièrement à terre (sur la côte, le NDVI mélange terre et mer).

**Le réglage.** `calibrate_veg.py` essaie une grille de valeurs de `VEG_LINE` et de
`VEG_LINE_PER_KM`, calcule la splat map pour chacune et garde celle qui maximise la
corrélation.

![Verdure MODIS, notre part de végétation, et le score de chaque réglage](img/textures/tex_modis.jpg)

*À gauche et au milieu, les deux cartes comparées, par blocs de 240 m (gris : hors
comparaison). À droite, le score selon `VEG_LINE`, pour trois valeurs de
`VEG_LINE_PER_KM`. Faire monter la limite vers l'est (où il y a moins de vent) améliore
l'accord.*

**Le résultat.** 200 m au centre et 1,5 m/km vers l'est, soit une limite de 65 m à
l'ouest et de 335 m à l'est. Spearman passe de 0,725 (réglage initial, 150 m sans pente)
à 0,758 lors de la calibration ; 0,763 avec les règles actuelles (sur la figure). La
végétation couvre alors ~46 % du sol hors lacs : le NDVI compte aussi la végétation
rase et brune (*Azorella*, *Acaena*), d'où sa couleur brun-olive dans l'albedo.

Limites : les glaciers et les hautes terres (~800 km², altitude médiane 520 m) sont
hors de la carte MODIS ; ses 5 classes de paysage viennent d'un regroupement
automatique et n'ont pas de nom. Et nos poids restent presque binaires (0 ou 100 %),
là où le NDVI varie continûment.

## 6. Textures haute résolution (UDIM)

![Albedo 30 m contre UDIM 7,5 m sur le même carré de 2 km](img/textures/tex_udim.jpg)

Le MNT est à 30 m : une texture plus fine n'apporte pas d'information nouvelle, mais des
**frontières plus nettes**. Au lieu d'agrandir l'albedo 30 m, `hires_textures.py`
sur-échantillonne en bilinéaire les couches d'entrée (altitude, pente, TPI, distance à
la côte, champs flous des lacs et des glaciers) et leur applique les mêmes règles
(`splat.class_weights`, `splat.assemble`, `splat_to_albedo.shade`). Les bords des lacs,
la limite des neiges et le pied des parois deviennent des courbes lisses. Avec
`--factor 1`, le script reproduit les sorties 30 m (à un arrondi près).

- **Tuiles** : l'image complète (6000 f × 6500 f px) dépasse la taille maximale d'une
  texture GPU (16 384 px). Elle est découpée en f × f tuiles de 6000 × 6500 px,
  `output/udim/kerguelen_{albedo,water,splat}_x{f}.<UDIM>.png`.
- **Numérotation UDIM** : tuile 1001 + a + 10 b, a = colonne (0 à l'ouest), b = rangée
  (0 au sud). Les maillages portent, en plus de `st` (0 à 1), les primvars `st_x3` et
  `st_x4` = `st` × f (`tif_to_usd.py --udim`), sur lesquelles chaque carré unité tombe
  sur sa tuile. Calculer `st` × f dans le shader (`UsdTransform2d`) serait plus léger,
  mais Storm 24.11 (usdview) ne compile pas `UsdTransform2d` combiné à une texture
  UDIM, et glTF / Godot n'ont que des jeux d'UV. Coût : +50 % sur les `.usdc`.
- **Dans Godot** : les tuiles les plus fines du terrain recopient l'albedo 7,5 m
  ([09-godot.md](09-godot.md#le-terrain-par-tuiles)).
- **Limites** : la normal map reste à 30 m. Le filtrage ne traverse pas les bords de
  tuile, d'où une couture possible d'un texel, visible en vue lointaine dans usdview
  au facteur 4 (ligne fine sur la calotte Cook).

## Commandes

```bash
scripts/derive_layers.sh            # couches dérivées (~25 s, MNT 30 m nécessaire)
python scripts/splat.py             # splat map + masque d'eau (~30 s ; OSM importé avant)
python scripts/splat_to_albedo.py   # albedo (~12 s)
python scripts/hires_textures.py               # UDIM 7,5 m, 16 tuiles (~7 min, ~120 Mo)
python scripts/hires_textures.py --factor 3    # UDIM 10 m, 9 tuiles
python scripts/assemble_usd.py      # rebrancher les textures dans kerguelen.usda

scripts/import_modis.sh             # paysages MODIS → grille (téléchargement manuel avant)
python scripts/calibrate_veg.py     # ~3 min, n'écrit rien : valeurs à reporter dans PARAMS
```

`splat.py` utilise les couches OSM si elles existent ; sinon il tourne sur le MNT seul,
avec un avertissement ([06-osm.md](06-osm.md) : `download_osm.sh` puis `import_osm.sh`).
`import_modis.sh` rasterise le shapefile des paysages (`gdal_rasterize`, après
`ogr2ogr` : `gdal_rasterize` ne reprojette pas) et reprojette l'ACP du NDVI. Pour des
classes, jamais de `-r bilinear` : on rasterise, ou on utilise `-r near` / `-r mode`.

Dans Blender : albedo en **sRGB** sur *Base Color* ; splat map en *Non-Color*, avec
l'*Alpha mode* sur **Channel Packed** (sinon le canal végétation est pris pour de la
transparence).

Les figures de cette page : `python scripts/doc_figures.py tex_apercu tex_couches
tex_regle tex_canaux tex_stockage tex_glaciers tex_neige tex_modis tex_udim`.

---

[← 4. La normal map](04-normal-map.md) · [Sommaire](README.md) · [6. Les noms (OSM) →](06-osm.md)
