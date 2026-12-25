# place_labels.gd
class_name PlaceLabels
extends Node3D

const Utils = preload("res://scripts/utils.gd")
const TOPONYMS_PATH := "res://assets/terrain/kerguelen_names.json"

const FAMILY_OF_KIND := {
	# Peaks (220 ; 222 dans OSM, voir KIND_FIX)
	"peak": "Peaks",             # 217
	"volcano": "Peaks",          # 5
	# Relief (39)
	"saddle": "Relief",          # 13
	"valley": "Relief",          # 10
	"bare_rock": "Relief",       # 8
	"cave_entrance": "Relief",   # 7
	"cliff": "Relief",           # 1
	"ridge": "Relief",           # 0
	# Glaciers (29)
	"glacier": "Glaciers",       # 29
	# Islands (84)
	"island": "Islands",         # 35
	"islet": "Islands",          # 28
	"archipelago": "Islands",    # 21
	# Coast (64)
	"cape": "Coast",             # 29
	"peninsula": "Coast",        # 14
	"beach": "Coast",            # 7
	"isthmus": "Coast",          # 6
	"shingle": "Coast",          # 6
	"arch": "Coast",             # 1, Arche des Kerguelen (KIND_FIX de names_to_usd.py)
	"stack": "Coast",            # 1, Doigt de Saint Anne
	# Sea (142)
	"bay": "Sea",                # 105
	"fjord": "Sea",              # 20
	"channel": "Sea",            # 15
	"strait": "Sea",             # 0
	"detroit": "Sea",            # 1
	"anse": "Sea",               # 1
	# Lakes (222)
	"lake": "Lakes",             # 110
	"pond": "Lakes",             # 53
	"water": "Lakes",            # 49
	"lagoon": "Lakes",           # 9
	"reservoir": "Lakes",        # 1
	# Rivers (195)
	"river": "Rivers",           # 121
	"stream": "Rivers",          # 73
	"spring": "Rivers",          # 1
	# Places (214)
	"locality": "Places",        # 181
	"hamlet": "Places",          # 23
	"isolated_dwelling": "Places", # 7
	"village": "Places",         # 2
	"town": "Places",            # 1 (Port-aux-Français)
	# Land (16)
	"grassland": "Land",         # 12
	"wetland": "Land",           # 4
}
const LABEL_DISTANCE_BY_FAMILY := {
	# Distance max caméra → étiquette (m, en 3D : l'altitude de la caméra compte).
	# Repères : l'île fait ~180 km, la caméra démarre à 40 km d'altitude.
	"Islands": 60000.0,    # repères majeurs, peu nombreux et espacés
	"Glaciers": 40000.0,   # grandes surfaces (Cook…), lisibles de haut
	"Sea": 30000.0,        # baies et fjords structurent la côte découpée
	"Peaks": 25000.0,      # 220 sommets : au-delà, la soupe de texte
	"Places": 20000.0,     # 181 lieux-dits, denses autour du golfe du Morbihan
	"Coast": 12000.0,      # caps et presqu'îles, détail de côte
	"Lakes": 10000.0,      # 222 lacs, souvent petits
	"Relief": 8000.0,      # cols, vallées : utiles au ras du sol
	"Rivers": 6000.0,      # 195 cours d'eau, très denses
	"Land": 6000.0,
	"Other": 10000.0,
}
const FAMILY_ORDER := [
	"Peaks",
	"Islands",
	"Glaciers",
	"Sea",
	"Places",
	"Coast",
	"Lakes",
	"Relief",
	"Rivers",
	"Land",
]
# copié de la sortie de scripts/make_icons.py (couleurs des pastilles)
const FAMILY_COLORS := {
	"Peaks": Color("#8d5b34"),
	"Relief": Color("#a3826a"),
	"Glaciers": Color("#5fb8dc"),
	"Islands": Color("#3e8e5e"),
	"Coast": Color("#d29a32"),
	"Sea": Color("#1f4e8c"),
	"Lakes": Color("#3a8dde"),
	"Rivers": Color("#2aa3b5"),
	"Places": Color("#c0392b"),
	"Land": Color("#76a83a"),
	"Other": Color("#808080"),
}
const FADE_RATIO := 0.3
const ANCHOR_HEIGHT := 30.0        # m : sort le point du maillage 120 m (lieux posés sur le MNT 30 m)
const ICON_SIZE := 128.0           # px, côté des PNG de make_icons.py
const ICON_PIXEL_SIZE := 0.0002
const LABEL_PIXEL_SIZE := 0.001
const LABEL_GAP := 5.0             # px de texte entre le haut de l'icône et le bas du texte
const E_MIN := 200.0               # Elevation minimum
const E_MAX := 1400.0              # Elevation maximum
const D_MIN := 5000.0
const D_MAX := 60000.0

var family_nodes: Dictionary[String, Node3D] = {}
var places: Array[Dictionary] = []

signal family_visibility_changed(family: String, shown: bool)
signal all_visibility_changed(shown: bool)


func apply_visibility(inst: GeometryInstance3D, distance: float) -> void:
	inst.visibility_range_end = distance
	inst.visibility_range_end_margin = distance * FADE_RATIO
	inst.visibility_range_fade_mode = GeometryInstance3D.VISIBILITY_RANGE_FADE_SELF


func peak_distance(elevation: float) -> float:
	var t := inverse_lerp(E_MIN, E_MAX, elevation)
	var clamped := clampf(t, 0.0, 1.0)
	return lerpf(D_MIN, D_MAX, pow(clamped, 1.5))


## Toponymes de assets/terrain/kerguelen_names.json (scripts/names_to_json.py), sous la
## forme des anciens extras glTF : clés kerguelen:name, kerguelen:kind,
## kerguelen:elevation, plus position (Vector3, coordonnées Godot).
static func load_toponyms() -> Array[Dictionary]:
	var rows: Array = JSON.parse_string(FileAccess.get_file_as_string(TOPONYMS_PATH))
	var toponyms: Array[Dictionary] = []
	for row in rows:
		toponyms.append({
			"kerguelen:name": row[0],
			"kerguelen:kind": row[1],
			"kerguelen:elevation": row[2],
			"position": Vector3(row[3], row[4], row[5]),
		})
	return toponyms


func _ready() -> void:
	for family in FAMILY_ORDER:
		var family_node := Node3D.new()
		family_node.name = family
		add_child(family_node)
		family_nodes[family] = family_node

	for meta in load_toponyms():
		var kind: String = meta.get("kerguelen:kind", "Other")
		var family: String = FAMILY_OF_KIND.get(kind, "Other")
		if family not in family_nodes:
			continue
		var label_distance: float = LABEL_DISTANCE_BY_FAMILY[family]
		if family == "Peaks":
			var elevation: float = meta.get("kerguelen:elevation", -1)
			if elevation >= 0.0:
				label_distance = peak_distance(elevation)

		# point d'ancrage commun à l'icône et au texte
		var anchor := Node3D.new()
		family_nodes[family].add_child(anchor)
		anchor.global_position = meta["position"] + Vector3.UP * ANCHOR_HEIGHT

		# icône : posée sur le point (bas de l'icône sur l'ancre)
		var icon := Sprite3D.new()
		var texture: Texture2D = load("res://assets/icons/%s.png" % family)
		icon.texture = texture
		icon.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		icon.fixed_size = true
		icon.pixel_size = ICON_PIXEL_SIZE
		icon.offset.y = ICON_SIZE / 2.0
		apply_visibility(icon, label_distance)
		anchor.add_child(icon)

		# texte : blanc (l'icône porte la couleur), juste au-dessus de l'icône
		var label := Label3D.new()
		label.text = meta["kerguelen:name"]
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.fixed_size = true
		label.pixel_size = LABEL_PIXEL_SIZE
		label.outline_size = 12
		label.outline_modulate = Color(0.126, 0.126, 0.126, 1.0)
		label.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
		label.offset.y = ICON_SIZE * ICON_PIXEL_SIZE / LABEL_PIXEL_SIZE + LABEL_GAP
		label.sorting_offset = 0.1  # dessiné devant l'icône si elles se chevauchent
		apply_visibility(label, label_distance)
		anchor.add_child(label)
		
		places.append({
			"name": meta["kerguelen:name"],
			"family": family,
			"kind": kind,
			"elevation": meta["kerguelen:elevation"],
			"position": anchor.global_position,
			"anchor": anchor,
			"folded_name": Utils.fold(meta["kerguelen:name"])
		})


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_labels_all"):
		visible = not visible
		all_visibility_changed.emit(visible)
		get_viewport().set_input_as_handled()
		return
		
	for family in FAMILY_ORDER:
		if event.is_action_pressed("toggle_labels_" + family.to_lower()):
			var family_node := family_nodes[family]
			family_node.visible = not family_node.visible
			family_visibility_changed.emit(family, family_node.visible)
			get_viewport().set_input_as_handled()
			return
