# 10. Projet Godot

Toutes les commandes se lancent depuis la racine du dépôt.

```bash
blender -b --python scripts/export_gltf.py               # → godot/assets/terrain/kerguelen_lod120.glb (81 Mo, ~15 s)
blender -b --python scripts/export_gltf.py -- --lod 600  # maillage léger pour tester
godot --path godot                                       # lance la scène (godot -e --path godot : éditeur)
```

Godot (4.7) n'importe pas l'USD : `export_gltf.py` fait lire `kerguelen.usda` par
Blender (même import que `build_scene.py`, variant `tex30m`) puis écrit un `.glb` :

- **maillage** du LOD avec ses normales et le seul jeu d'UV `st` (glTF ne connaît pas
  l'UDIM : `st_x3` / `st_x4` sont retirées) ;
- **matériau** : albedo, normal map, et rugosité en texture *metallicRoughness*
  (G = rugosité, calculée depuis le masque d'eau : glTF n'a pas de *Multiply Add*) ;
- **toponymes** : un nœud par lieu (`Names/Peaks/Mont_Ross`), attributs `kerguelen:*` en
  *extras* glTF, que Godot range dans les métadonnées du nœud :
  `node.get_meta("extras")["kerguelen:name"]` ;
- **repère** : la rotation Y-up → Z-up de l'import est figée dans les données ; dans Godot,
  X est, Y haut, −Z nord, 1 unité = 1 m, comme l'USD. Les coordonnées vont jusqu'à
  ~100 km : en float32, la précision reste sous le centimètre.

Le `.glb` et le cache `godot/.godot/` ne sont pas versionnés. La scène `godot/main.tscn` :
ciel procédural, soleil rasant du nord-ouest (comme dans Blender), brouillard léger
(perspective aérienne), mer (plan à 0,5 m, sous le trait de côte à 1 m), caméra à 40 km
d'altitude au sud de l'île, `far` = 1 000 km (l'horizon est à ~700 km vu de 40 km).

## Caméra libre (`godot/scripts/fly_camera.gd`)

Commandes : souris pour regarder, Z Q S D pour avancer et se décaler (touches physiques
W A S D : la même position sur AZERTY et QWERTY), Espace / Maj pour monter et descendre,
molette pour la vitesse (5 m/s à 50 km/s), Échap pour rendre la souris, clic pour la
reprendre. Altitude bornée entre 2 m et 100 km, tangage à ±89°.

Repères qui ont servi à l'écrire :

- **Souris** : `Input.mouse_mode = Input.MOUSE_MODE_CAPTURED` dans `_ready()`. Dans
  `_unhandled_input`, un `InputEventMouseMotion` donne `event.relative` (pixels) : lacet
  sur `rotation.y`, tangage sur `rotation.x` borné à ±89° (`clampf`). L'ordre d'Euler par
  défaut de Godot est YXZ : les deux angles restent indépendants, sans roulis.
- **Clavier** : `Input.is_physical_key_pressed(KEY_W)` lit la *position* de la touche :
  W, A, S, D sur un clavier QWERTY donnent Z, Q, S, D sur AZERTY. Construire une direction
  locale (x, y, z), puis la passer dans le repère de la caméra : `global_basis * dir`.
- **Vitesse** : l'île fait 180 km, une vitesse fixe ne va pas. Molette pour la multiplier
  (`InputEventMouseButton`, `MOUSE_BUTTON_WHEEL_UP` / `DOWN`), Maj pour accélérer, ou
  une vitesse proportionnelle à l'altitude (`max(20.0, position.y)`).
- **Échap** pour rendre la souris (`MOUSE_MODE_VISIBLE`), clic pour la reprendre.

## HUD (`godot/scripts/hud.gd`)

Affiché par défaut, F3 pour le masquer (action `toggle_hud`). Rafraîchi toutes les 0,2 s.
Tableau à deux colonnes (intitulé gris | valeur blanche en chasse fixe, alignée à droite)
construit dans `_ready()` depuis `ROWS` : lieu le plus proche (avec l'icône de sa famille)
et sa distance ; latitude / longitude en degrés et minutes décimales (49°35,49′ S) ;
position est / nord en km dans la projection locale ; altitude ; vitesse en km/h
(moyenne glissante, `SPEED_SMOOTHING`) et multiplicateur ; FPS. Nombres à la française
(virgule décimale, espace fine entre les milliers).

- **Lat / lon** : inverse de la Transverse Mercator sphérique, avec les rayons de courbure
  de l'ellipsoïde à −49,35° (M = 6 372 236,8 m, N = 6 390 461,7 m) :
  `D = φ0 + y/M`, `lat = asin(sin D / cosh(x/N))`, `lon = λ0 + atan2(sinh(x/N), cos D)`.
  Écart inférieur à 15 m avec GDAL sur toute l'emprise.
- **Lieu le plus proche** : les toponymes sont collectés une fois dans `_ready()` (nœuds
  portant `kerguelen:name` dans `get_meta("extras")`), en (x, −z) comme la caméra ; recherche
  linéaire à la distance horizontale.

## Noms de lieux (`godot/scripts/place_labels.gd`)

```bash
.venv/bin/python scripts/make_icons.py   # → godot/assets/icons/<Famille>.png (PySide6, ~1 s)
```

`make_icons.py` dessine au `QPainter` une pastille par famille (disque de la couleur de la
famille, pictogramme blanc) ; les couleurs sont dans `COLORS`, et le script les affiche en
GDScript (`FAMILY_COLORS`). À lancer avant d'ouvrir le projet Godot.

`place_labels.gd` parcourt les nœuds du `.glb` qui portent `kerguelen:name` dans leurs
extras et ajoute, sur un ancrage remonté de 30 m (les lieux sont posés sur le MNT 30 m, le
maillage est en 120 m), un `Sprite3D` (icône) et un `Label3D` (nom, blanc à contour sombre)
juste au-dessus. Les deux sont en `billboard` et `fixed_size` (taille constante à l'écran) ;
le décalage du texte se déduit des `pixel_size` et de la taille de l'icône. La famille vient
de `kerguelen:kind` (`FAMILY_OF_KIND`, copie de `FAMILIES` de `names_to_usd.py`), la
distance d'affichage de `LABEL_DISTANCE_BY_FAMILY` (de 60 km pour les îles à 6 km pour les
rivières ; distance 3D, l'altitude de la caméra compte), avec un fondu sur 30 % de la
distance (`visibility_range_end_margin`, en mètres).

Distance des sommets selon l'altitude (`peak_distance`) : interpolation de 5 km à 200 m
jusqu'à 60 km à 1 400 m, avec une puissance 1,5 pour écraser les sommets moyens (17 des
222 sommets visibles à 40 km ou plus).

Affichage par famille : chaque famille a son `Node3D` sous `Locations` ; F2 cache tout
(nœud parent, l'état des familles est conservé), la rangée des chiffres une famille
(touches physiques, `&` à `à` sur AZERTY) :

| `&` | `é` | `"` | `'` | `(` | `-` | `è` | `_` | `ç` | `à` |
|---|---|---|---|---|---|---|---|---|---|
| Peaks | Islands | Glaciers | Sea | Places | Coast | Lakes | Relief | Rivers | Land |

`legend_bar.gd` affiche en haut à droite une case par famille (icône, œil ouvert/fermé),
estompée quand F2 cache tout. Elle
écoute les signaux `family_visibility_changed` et `all_visibility_changed` de
`PlaceLabels` et se masque avec le HUD (F3). `make_icons.py` génère aussi
`eye_open.png` et `eye_closed.png`.

## Aide des commandes (`godot/scripts/help_panel.gd`)

Panneau semi-transparent en bas à gauche, visible au lancement, F1 pour le masquer
(action `toggle_help`). Les lignes sont dans `ENTRIES` (actions, description) ; les touches
sont lues dans l'`InputMap` par `KeyNames.key_text` (`key_names.gd`), qui les traduit selon
la disposition du clavier (`DisplayServer.keyboard_get_label_from_physical` : `&` sur
AZERTY, `1` sur QWERTY). Changer un raccourci dans `project.godot` met l'aide à jour. Les
commandes hors `InputMap` (souris, molette, Échap, clic) sont écrites en clair.

## Menu des lieux (`godot/scripts/places_menu.gd`)

Tab ouvre au centre de l'écran la liste de tous les toponymes, triée par ordre naturel
(`naturalnocasecmp_to`), avec l'icône de la famille. La recherche ignore la casse et les
accents : `Utils.fold` (`utils.gd`) passe en minuscules et remplace les lettres accentuées
(et l'apostrophe typographique) d'après une table, faute de normalisation Unicode en
GDScript ; le nom replié est précalculé dans `PlaceLabels.places` (`folded_name`). Une
rangée de boutons à bascule filtre par famille (un bit par famille dans `family_filter`).
Tant que le menu est ouvert, la souris est libre et la caméra ignore clavier et souris
(`FlyCamera.controls_enabled`), pour que la saisie ne la déplace pas. « Marquer » pose le
marqueur sur le lieu choisi (voir ci-dessous) ; « Y aller » le marque aussi et y fait voler
la caméra (`FlyCamera.fly_to`). Changer la recherche ou les filtres annule la sélection.

## Vol vers un lieu (`FlyCamera.fly_to`)

La caméra s'arrête à `STOP_DISTANCE` (horizontale, supérieure au `VISIBILITY_RANGE_END` du
marqueur pour qu'il reste visible) avant le lieu et `STOP_HEIGHT` au-dessus, dans l'axe
d'arrivée (cap actuel si l'on est pile au-dessus), et finit en le regardant. Un `Tween`
fait passer `t` de 0 à 1 et `_fly_step(t)` interpole : position linéaire plus une bosse
`4 t (1 − t)` (proportionnelle à la distance, assez pour franchir `FLY_MIN_PEAK`), cap par
`lerp_angle` (chemin le plus court) dans la première moitié, tangage en fin de vol. Durée
proportionnelle à la distance, bornée (`FLY_*`). Pendant le vol, la souris ne tourne plus
la caméra ; une touche de déplacement interrompt le vol (`stop_flight`). Le vol ne touche
pas à `controls_enabled`, réservé aux menus.

## Marqueur (`godot/scripts/marker.gd`)

`PlaceMarker.mark_at(position, couleur)` pose sur un lieu une colonne de lumière (`Beam`,
shader `shaders/marker_beam.gdshader` : translucide, fondu vers le haut, anneaux qui
montent) et une pointe (`Pin/PinMesh`, `shaders/marker_pin.gdshader` : éclairée, lueur qui
pulse), à la couleur de la famille (`PlaceLabels.FAMILY_COLORS`, recopié de la sortie de
`make_icons.py`). La pointe garde une taille constante à l'écran (échelle de `Pin` ∝
distance, comme `fixed_size` des `Label3D`) ; la colonne s'élargit et s'allonge pour
toujours dépasser la pointe. Les tailles sont en pixels logiques (`window/stretch/scale`).
Animation par `Tween` : chute avec rebonds, puis flottement et rotation en boucle ;
l'animation porte sur `PinMesh`, enfant de `Pin`, donc ses déplacements suivent l'échelle.
Le marqueur disparaît (`unmark()`) quand la caméra arrive à moins de
`VISIBILITY_RANGE_END` (distance horizontale), mais seulement après en être sortie une
fois (`_armed`) : un lieu marqué sur place reste affiché.
