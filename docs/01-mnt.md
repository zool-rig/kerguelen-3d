# 1. Le relief : du satellite à une grille en mètres

![L'archipel en relief ombré, teintes d'altitude](img/mnt/mnt_relief.jpg)

*Le MNT reprojeté (ici à 60 m) : la calotte Cook à l'ouest, le mont Ross au sud,
la péninsule Courbet à l'est, plate et basse. Lumière du nord-ouest.*

Tout le projet part d'un **modèle numérique de terrain** (MNT) : une image dont chaque
pixel contient une altitude. Cette page explique d'où il vient, pourquoi on le change de
projection, et ce qu'il faut savoir de ses défauts avant de s'en servir. Le maillage
([02-maillage.md](02-maillage.md)), les textures ([05-textures.md](05-textures.md)) et la position des
noms ([06-osm.md](06-osm.md)) sont tous calculés sur la grille produite ici.

## La source : Copernicus GLO-30

Le MNT **Copernicus GLO-30** couvre toute la Terre avec un pixel d'une seconde d'arc
(~30 m). Il est tiré de la mission radar TanDEM-X (2011-2015) et se télécharge sans
compte depuis une copie publique sur AWS (`scripts/download_data.sh`, ~42 Mo).

Il est découpé en **tuiles de 1° × 1°**, nommées d'après leur coin sud-ouest :
`S49 E068` couvre de 49° à 48° S et de 68° à 69° E. L'archipel tient sur cinq tuiles.
`gdalbuildvrt` les assemble en une mosaïque *virtuelle* (`kerguelen.vrt`) : un petit
fichier XML qui pointe vers les tuiles, sans recopier les pixels.

## Pourquoi changer de projection

![À gauche, les cinq tuiles en degrés, l'île étirée ; à droite, la grille locale en mètres](img/mnt/mnt_projection.jpg)

*À gauche, les données d'origine en degrés, avec les tuiles (tirets rouges) et l'emprise
de travail (trait noir, un rectangle en mètres qui devient un trapèze en degrés). À
droite, la même île dans la projection locale ; les méridiens et parallèles (gris) y
deviennent des courbes.*

Les tuiles sont en **degrés** de longitude et de latitude. Pour un maillage 3D, c'est
inutilisable tel quel :

- **les pixels ne sont pas carrés** : à 49° S, un degré de longitude fait 72 km et un
  degré de latitude 111 km. Un pixel fait donc 20 m d'est en ouest et 31 m du nord au
  sud ; affichée en degrés, l'île est étirée de 50 % ;
- **les altitudes sont en mètres, les positions en degrés** : pentes, normales et
  distances demanderaient une conversion à chaque calcul ;
- un système métrique courant comme l'UTM donne des coordonnées de l'ordre de
  500 000 / 4 000 000 m. En float32 (le type des points USD et du GPU), le pas
  représentable vers 4 000 000 est de 0,5 m : les sommets se mettraient à trembler.

D'où une **projection transverse de Mercator locale**, centrée sur l'archipel
(49,35° S, 69,5° E) : coordonnées en mètres, origine (0, 0) au milieu de l'île, x vers
l'est, y vers le nord. Les coordonnées restent sous 110 km, où le float32 est précis
au centimètre. La déformation des distances, nulle au méridien central, atteint 0,01 %
aux bords de l'emprise (10 m sur 100 km).

```
+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m
```

## L'emprise et les grilles

`gdalwarp` rééchantillonne la mosaïque sur une grille régulière de la projection
locale, sur une **emprise fixe** (`-te -90000 -85000 90000 110000`, soit
180 × 195 km) :

| Grille | Taille | Usage |
|---|---|---|
| 30 m | 6000 × 6500 | référence : textures, couches dérivées, normal map, maillage le plus fin |
| 60, 120, 600 m | 3000 × 3250 … 300 × 325 | maillages plus légers (LOD, voir [02-maillage.md](02-maillage.md)) |

![Le mont Ross aux résolutions 30, 120 et 600 m](img/mnt/mnt_resolution.jpg)

*Le même carré de 9 km autour du mont Ross aux trois résolutions. À 120 m, les
crêtes sont encore lisibles ; à 600 m, il ne reste que la masse du volcan.*

C'est l'emprise qui permet d'aligner tout le reste sans réglage : **toute donnée
reprojetée avec les mêmes `-t_srs` et `-te` tombe sur la même grille**, quelle que soit
sa résolution. Les UV du maillage vont de 0 à 1 d'un bord à l'autre de cette emprise,
donc une texture à 30 m, une à 7,5 m ou une couche OSM se plaquent toutes au bon
endroit. Pour la même raison, une résolution doit diviser 15 000 et être un multiple
de 30 (30, 60, 120, 150, 300, 600…) : sinon la grille ne tombe pas juste sur l'emprise,
gdalwarp l'élargit et les UV glissent.

## Ce qu'il faut savoir du MNT

- **C'est un modèle de surface**, pas de sol nu. Aux Kerguelen, sans forêt ni ville,
  la différence est faible, sauf sur les glaciers (surface de la glace).
- **La mer vaut 0.** Le trait de côte est pris à 1 m (`--sea-level`), juste au-dessus.
- **Les sommets sont sous-estimés** : le mont Ross culmine à 1 664 m dans le MNT, pour
  ~1 850 m en réalité. Le radar voit mal les pics étroits et raides.
- **Les lacs sont aplanis** : Copernicus remplace chaque plan d'eau par une surface
  d'altitude constante. C'est un défaut pour le relief, mais une aubaine pour la texture :
  un pixel dont les 8 voisins ont exactement la même altitude est un lac
  (`lakes.tif`, voir [05-textures.md](05-textures.md)).

![Lacs aplanis : ombrage, pixels détectés et profil d'altitude](img/mnt/mnt_lacs.jpg)

*Un carré de 6 km au centre de l'île. Les lacs apparaissent comme des zones sans
aucun relief (à gauche) ; la règle des 8 voisins les retrouve (à droite) ; le profil
le long de la ligne rouge montre le palier parfaitement horizontal (en bas).*

## Commandes

`scripts/build_all.sh` fait tout ce qui suit. À la main, depuis la racine du dépôt :

```bash
scripts/download_data.sh                 # → data/raw/copernicus/*.tif

mkdir -p data/processed
cd data/processed && gdalbuildvrt kerguelen.vrt ../raw/copernicus/*.tif && cd ../..

gdalwarp -overwrite \
  -t_srs "+proj=tmerc +lat_0=-49.35 +lon_0=69.5 +k=1 +x_0=0 +y_0=0 +datum=WGS84 +units=m" \
  -te -90000 -85000 90000 110000 -tr 120 120 \
  -r bilinear -dstnodata -9999 \
  data/processed/kerguelen.vrt data/processed/kerguelen_local_120.tif
# même commande avec -tr 30 30 → kerguelen_local_30.tif (6000 × 6500) ;
# scripts/build_lods.sh le fait pour chaque LOD
```

Pièges :

- le VRT stocke des chemins **relatifs à son emplacement** : il doit rester dans
  `data/processed/` ;
- sans **`-overwrite`**, gdalwarp écrit dans le fichier existant et garde son ancienne
  emprise ;
- toujours reprojeter **depuis le `.vrt`**, jamais depuis un `.tif` déjà reprojeté
  (on rééchantillonnerait deux fois) ;
- `-r bilinear` convient aux altitudes, pas aux données en classes (voir
  [05-textures.md](05-textures.md)).

Les figures de cette page : `python scripts/doc_figures.py mnt_projection mnt_relief
mnt_resolution mnt_lacs`.

---

[Sommaire](README.md) · [2. Le maillage →](02-maillage.md)
