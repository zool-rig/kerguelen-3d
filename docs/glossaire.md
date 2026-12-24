# Glossaire

Les termes du projet, par thème, avec la page où chacun est expliqué en détail.

## Relief et données géographiques

| Terme | Définition | Page |
|---|---|---|
| **MNT** (modèle numérique de terrain) | image dont chaque pixel contient une altitude. Ici Copernicus GLO-30, un pixel de ~30 m | [01](01-mnt.md) |
| **Copernicus GLO-30** | MNT mondial tiré de la mission radar TanDEM-X, téléchargeable sans compte | [01](01-mnt.md) |
| **GDAL** | bibliothèque et outils en ligne de commande pour lire, reprojeter et convertir les données géographiques (`gdalwarp`, `gdal_rasterize`, `ogr2ogr`…) | [01](01-mnt.md), [installation](installation.md) |
| **VRT** | mosaïque *virtuelle* de GDAL : un petit fichier XML qui pointe vers plusieurs tuiles sans recopier leurs pixels | [01](01-mnt.md) |
| **Projection** | façon de mettre la Terre (ronde) à plat. Les données d'origine sont en degrés ; le projet travaille en mètres | [01](01-mnt.md) |
| **Transverse Mercator locale** | la projection du projet, centrée sur l'archipel : coordonnées en mètres, origine (0, 0) au milieu de l'île | [01](01-mnt.md) |
| **Emprise** (`-te`) | le rectangle de 180 × 195 km sur lequel toutes les données sont calées. Toute donnée reprojetée sur la même emprise s'aligne sans réglage | [01](01-mnt.md) |
| **Grille, résolution** | la taille d'un pixel au sol : 30 m (référence), 60, 120, 600 m | [01](01-mnt.md) |
| **Nodata** | valeur réservée aux pixels sans donnée (−9999 ici) | [01](01-mnt.md) |
| **Trait de côte** | la ligne altitude = 1 m (la mer vaut 0 dans le MNT) | [02](02-maillage.md) |
| **Rééchantillonner** | recalculer une image sur une autre grille : bilinéaire pour des altitudes, *plus proche voisin* ou *mode* pour des classes | [01](01-mnt.md), [05](05-textures.md) |
| **OSM** (OpenStreetMap) | carte collaborative mondiale ; ici la source des noms, glaciers et lacs | [06](06-osm.md) |
| **Overpass** | le service de requêtes d'OSM, interrogé par `download_osm.sh` | [06](06-osm.md) |
| **GeoPackage** | format de fichier (base SQLite) pour les données vectorielles ; l'extrait OSM y est converti pour être interrogé en SQL | [06](06-osm.md) |
| **Toponyme** | nom de lieu (sommet, lac, baie, île…). Rangés ici en dix **familles** | [06](06-osm.md) |
| **MODIS, NDVI** | MODIS : capteur satellite de la NASA ; NDVI : indice de végétation tiré du rouge et du proche infrarouge. Sert à caler la limite de la végétation | [05](05-textures.md) |

## Maillages

| Terme | Définition | Page |
|---|---|---|
| **Maillage** | surface 3D faite de sommets reliés en triangles ou en quads | [02](02-maillage.md) |
| **LOD** (*level of detail*) | une même surface à plusieurs résolutions ; ici 30, 60, 120 et 600 m | [02](02-maillage.md) |
| **Marching squares** | découpe des cellules traversées par une ligne de niveau ; ici, celles du littoral, le long de la ligne 1 m | [02](02-maillage.md) |
| **Maillage adaptatif** | maillage dont les triangles sont grands là où le relief est simple et petits là où il est compliqué | [03](03-rtin.md) |
| **RTIN** (*Right-Triangulated Irregular Network*) | maillage adaptatif fait de triangles rectangles isocèles, coupés en deux tant que l'erreur dépasse un seuil | [03](03-rtin.md) |
| **Seuil d'erreur** | écart vertical toléré (en mètres) entre le maillage simplifié et le MNT | [03](03-rtin.md) |
| **Fissure, jonction en T** | fente qui s'ouvre quand un sommet existe d'un côté d'une arête et pas de l'autre | [03](03-rtin.md), [09](09-godot.md) |
| **Normale** | vecteur perpendiculaire à la surface ; c'est d'elle que dépend l'éclairage | [04](04-normal-map.md) |
| **Normal map** | texture qui stocke des normales, pour rendre à l'éclairage un détail que le maillage n'a pas | [04](04-normal-map.md) |
| **Espace tangent** | repère local de la surface (tangente, bitangente, normale) dans lequel une normal map est exprimée ; elle ne vaut alors que pour son maillage | [04](04-normal-map.md) |
| **Exagération verticale** (`--exag`) | multiplication des altitudes pour mieux voir le relief ; ×1 pour toute donnée de simulation | [02](02-maillage.md) |

## Textures

| Terme | Définition | Page |
|---|---|---|
| **UV** | coordonnées de texture de chaque sommet ; ici de 0 à 1 d'un bord à l'autre de l'emprise | [02](02-maillage.md) |
| **Texture procédurale** | texture calculée par des règles (ici d'après le relief) plutôt que peinte ou photographiée | [05](05-textures.md) |
| **Couches dérivées** | images calculées depuis le MNT : pente, exposition, TPI, distance à la côte, lacs | [05](05-textures.md) |
| **TPI** (*topographic position index*) | altitude d'un point moins la moyenne autour : positif sur les crêtes, négatif dans les creux | [05](05-textures.md) |
| **Northness, eastness** | à quel point un versant est tourné vers le nord (au soleil, dans l'hémisphère sud) ou vers l'est | [05](05-textures.md) |
| **Splat map** | image dont chaque canal donne la part d'une surface (R neige, G roche, B éboulis, A végétation) | [05](05-textures.md) |
| **Albedo** | la couleur de base d'une surface, sans éclairage | [05](05-textures.md) |
| **UDIM** | convention qui découpe une très grande texture en tuiles numérotées (1001, 1002…) ; ici les textures 10 m et 7,5 m | [05](05-textures.md), [07](07-usd.md) |
| **IoU** (intersection sur union) | mesure d'accord entre deux masques : surface commune divisée par surface couverte par l'un ou l'autre (1 = identiques) | [05](05-textures.md) |
| **Corrélation de Spearman** | corrélation des rangs : 1 si deux classements sont identiques, 0 s'ils n'ont aucun rapport | [05](05-textures.md) |

## USD et logiciels

| Terme | Définition | Page |
|---|---|---|
| **USD** (*Universal Scene Description*) | format de scène 3D de Pixar, lu par Blender, Maya, Houdini, usdview | [07](07-usd.md) |
| **Prim** | un élément de la hiérarchie USD (`/Kerguelen/Terrain`) | [07](07-usd.md) |
| **Racine** | ici `output/kerguelen.usda` : le fichier à ouvrir, qui référence tous les autres | [07](07-usd.md) |
| **VariantSet, variant** | choix entre plusieurs versions d'un prim (variantSet `lod` : un variant par maillage) | [07](07-usd.md) |
| **Payload** | référence à chargement différé : le fichier n'est lu que s'il est sélectionné et chargé | [07](07-usd.md) |
| **Référence** | inclusion d'un autre fichier USD (les noms, `kerguelen_names.usda`) | [07](07-usd.md) |
| **Primvar** | attribut d'un maillage interpolé sur sa surface (les UV `st`, `st_x3`, `st_x4`) | [07](07-usd.md) |
| **UsdPreviewSurface** | le matériau standard de l'USD, compris par tous les logiciels | [07](07-usd.md) |
| **usdview, Storm, usdrecord** | la visionneuse d'OpenUSD, son moteur de rendu, et sa version en ligne de commande | [07](07-usd.md) |
| **glTF, `.glb`** | format 3D des moteurs de jeu ; Godot l'importe, pas l'USD | [09](09-godot.md) |
| **Extras glTF** | données libres attachées à un nœud glTF ; ici les attributs des toponymes | [09](09-godot.md) |

## Godot

| Terme | Définition | Page |
|---|---|---|
| **Quadtree** | arbre où chaque tuile a quatre enfants deux fois plus petits ; sert à afficher le terrain fin de près et grossier au loin | [09](09-godot.md#le-terrain-par-tuiles) |
| **Tuile, niveau** | morceau carré du terrain ; le niveau 0 couvre toute l'île au pas de 960 m, le niveau 5 au pas de 30 m | [09](09-godot.md#le-terrain-par-tuiles) |
| **Erreur à l'écran** | taille à l'écran, en pixels, du pas d'une tuile ; on prend des tuiles plus fines tant qu'elle dépasse 4 px | [09](09-godot.md#choisir-les-tuiles) |
| **Jupe** | bande verticale autour d'une tuile, qui bouche les fentes avec ses voisines | [09](09-godot.md#les-fissures) |
| **Shader** | petit programme exécuté par la carte graphique pour chaque sommet ou chaque pixel (mer, nuages, tuiles, marqueur) | [09](09-godot.md) |
| **Mipmaps** | versions réduites d'une texture, utilisées au loin pour éviter le scintillement | [09](09-godot.md) |
| **Script SceneTree** | script lancé par `godot -s`, qui pilote une scène sans la modifier ; sert aux captures de la doc | [09](09-godot.md#les-images-de-cette-page) |
