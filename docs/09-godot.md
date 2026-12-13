# 9. Godot : se promener sur l'île

![Le mont Ross dans Godot, avec les noms des lieux, le HUD et la barre des familles](img/godot/godot_vue.jpg)

*Le mont Ross vu du sud-est dans le projet Godot : terrain 120 m texturé, noms de lieux
avec l'icône de leur famille, HUD (lieu le plus proche, position, altitude, vitesse) et,
en haut à droite, la barre des familles de noms.*

Le projet `godot/` (Godot 4.7) permet de survoler l'archipel en caméra libre, avec les
noms de lieux, un menu pour les chercher et un vol automatique jusqu'à eux. Toutes les
commandes se lancent depuis la racine du dépôt.

```bash
blender -b --python scripts/export_gltf.py      # → godot/assets/terrain/kerguelen_lod120.glb (81 Mo, ~15 s)
.venv/bin/python scripts/make_icons.py          # → godot/assets/icons/*.png (~1 s)
godot --path godot                              # lance la scène (godot -e --path godot : éditeur)
```

## Du USD au glTF

Godot n'importe pas l'USD. `export_gltf.py` fait lire `kerguelen.usda` par Blender
(même import que `build_scene.py`, [08-blender.md](08-blender.md)), puis écrit un `.glb` :

| Contenu | Dans le `.glb` | Adaptation |
|---|---|---|
| Maillage | le LOD choisi (`-- --lod 600` pour un fichier léger), normales | seul le jeu d'UV `st` : glTF ne connaît pas l'UDIM, `st_x3` / `st_x4` sont retirées |
| Albedo, normal map | textures du matériau | |
| Rugosité | texture *metallicRoughness* (G = rugosité) | calculée depuis le masque d'eau : glTF n'a pas de *Multiply Add* |
| Toponymes | un nœud par lieu (`Names/Peaks/Mont_Ross`) | attributs `kerguelen:*` en *extras* glTF : `node.get_meta("extras")["kerguelen:name"]` |
| Repère | X est, Y haut, −Z nord, 1 unité = 1 m, comme l'USD | la rotation Y-up → Z-up de l'import Blender est figée dans les données (`bake_root_rotation`) |

Les coordonnées vont jusqu'à ~100 km de l'origine : en float32, la précision reste
sous le centimètre. Le `.glb` et le cache `godot/.godot/` ne sont pas versionnés.

## La scène

![La vue au lancement : l'île à 40 km d'altitude, avec le HUD, l'aide et la barre des familles](img/godot/godot_depart.jpg)

*Au lancement : caméra à 40 km d'altitude au sud de l'île, aide des commandes en bas à
gauche (F1 pour la masquer). À cette distance, aucun nom n'est encore affiché.*

`godot/main.tscn` :

| Nœud | Rôle |
|---|---|
| `WorldEnvironment` | ciel procédural, brouillard léger (perspective aérienne), tonemapping |
| `Sun` | soleil rasant du nord-ouest, comme dans Blender ; ombres jusqu'à 40 km |
| `Terrain` | le `.glb` |
| `Sea` | plan de 2 000 km à 0,5 m, sous le trait de côte (1 m) |
| `FlyCamera` | caméra libre (`fly_camera.gd`), `far` = 1 000 km (l'horizon est à ~700 km vu de 40 km) |
| `HUD`, `Help`, `LegendBar` | HUD (`hud.gd`), aide (`help_panel.gd`), barre des familles (`legend_bar.gd`) |
| `Locations` | les noms (`place_labels.gd`) |
| `PlacesMenu`, `Marker` | menu des lieux (`places_menu.gd`), marqueur (`marker.gd`) |

## Les commandes

| Touche | Action |
|---|---|
| souris | regarder |
| Z Q S D | avancer, se décaler, reculer (touches physiques : W A S D sur QWERTY) |
| Espace / Maj | monter / descendre |
| molette | vitesse × 1,25 ou ÷ 1,25 |
| Échap / clic | libérer / reprendre la souris |
| F1 | aide des commandes |
| F2 | tous les noms |
| F3 | HUD et barre des familles |
| `&` … `à` | une famille de noms (rangée des chiffres) |
| Tab | menu des lieux |

L'aide (F1) lit ses touches dans l'`InputMap` : changer un raccourci dans
`project.godot` la met à jour.

## Les noms de lieux

Chaque lieu du `.glb` reçoit une **icône** (`Sprite3D`) et son **nom** (`Label3D`),
toujours face à la caméra et de taille constante à l'écran. Ce qui empêche l'écran d'être
illisible, c'est la **distance d'affichage**, propre à chaque famille : de 60 km pour les
îles à 6 km pour les rivières. Pour les sommets, elle dépend de l'altitude : de 5 km
(sommet de 200 m) à 60 km (1 400 m et plus). Au-delà, le nom s'estompe puis disparaît.

On peut aussi cacher une famille entière (touches `&` à `à`) ou tous les noms (F2). La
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

## Repères d'implémentation

Ces scripts ont été écrits à la main, pour apprendre Godot. Les notes ci-dessous sont
les points qui ont demandé réflexion.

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
  vitesse (`MOUSE_BUTTON_WHEEL_UP` / `DOWN`), de 5 m/s à 50 km/s. Altitude bornée entre 2 m
  et 100 km.

### HUD (`hud.gd`)

Rafraîchi toutes les 0,2 s. Tableau à deux colonnes construit dans `_ready()` depuis
`ROWS`, nombres à la française (virgule décimale, espace fine entre les milliers).
Vitesse lissée par une moyenne glissante (`SPEED_SMOOTHING`).

- **Lat / lon** : inverse de la Transverse Mercator sphérique, avec les rayons de courbure
  de l'ellipsoïde à −49,35° (M = 6 372 236,8 m, N = 6 390 461,7 m) :
  `D = φ0 + y/M`, `lat = asin(sin D / cosh(x/N))`, `lon = λ0 + atan2(sinh(x/N), cos D)`.
  Écart inférieur à 15 m avec GDAL sur toute l'emprise.
- **Lieu le plus proche** : les toponymes sont collectés une fois dans `_ready()` (nœuds
  portant `kerguelen:name` dans `get_meta("extras")`), en (x, −z) comme la caméra ;
  recherche linéaire à la distance horizontale.

### Noms (`place_labels.gd`, `legend_bar.gd`)

- `Sprite3D` et `Label3D` en `billboard` et `fixed_size`, sur un ancrage remonté de 30 m
  (les lieux sont posés sur le MNT 30 m, le maillage est en 120 m). Le décalage du texte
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
  `all_visibility_changed`, s'estompe quand F2 cache tout et se masque avec le HUD (F3).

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
`lerp_angle` (chemin le plus court), tangage en fin de vol. Durée proportionnelle à la
distance, bornée (`FLY_*`). Pendant le vol, la souris ne tourne plus la caméra ; une
touche de déplacement l'interrompt (`stop_flight`). Le vol ne touche pas à
`controls_enabled`, réservé aux menus.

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
modifier au projet, pilote la caméra, le menu et le marqueur, et capture le viewport. Il
lui faut un écran : la fenêtre s'ouvre puis se ferme seule.

```bash
godot --path godot -s "$PWD/scripts/doc_godot.gd"     # → output/doc_renders/godot_*.png
python scripts/doc_figures.py godot_vue godot_depart godot_menu godot_marqueur
```
