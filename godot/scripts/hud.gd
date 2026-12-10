extends CanvasLayer
## HUD (F3) : lieu le plus proche, coordonnées, altitude, vol, FPS.
## Tableau à deux colonnes (intitulé | valeur) construit dans _ready() ; valeurs en
## chasse fixe, alignées à droite, pour que les chiffres ne sautent pas.

const REFRESH_TIME := 0.2
const SPEED_SMOOTHING := 0.3       # moyenne glissante de la vitesse (0 = figée, 1 = brute)
const LAT_0_DEG := -49.35          # φ₀
const LON_0_DEG := 69.5            # λ₀
const MERIDIAN_RADIUS := 6372236.8
const PRIME_VERTICAL_RADIUS := 6390461.7
const NAME_COLOR := Color(0.75, 0.78, 0.82)    # intitulés, gris clair
const MUTED_COLOR := Color(0.6, 0.62, 0.66)    # FPS
const PLACE_ICON_SIZE := 20.0

# Lignes du tableau : [clé, intitulé] ; "-" = séparateur.
const ROWS := [
	["place", "Lieu proche"],
	["distance", "Distance"],
	"-",
	["lat", "Latitude"],
	["lon", "Longitude"],
	["local", "Est / Nord"],
	["altitude", "Altitude"],
	"-",
	["speed", "Vitesse"],
	["multiplier", "Multiplicateur"],
	["fps", "FPS"],
]

@export var camera: Camera3D
@onready var panel: PanelContainer = $PanelContainer

var elapsed := 0.0
var cam_last_pos := Vector3()
var speed := -1.0                  # < 0 : pas encore mesurée
var location_names: Array[String] = []
var location_families: Array[String] = []
var location_pos: Array[Vector2] = []
var values: Dictionary[String, Label] = {}
var place_icon: TextureRect
var mono := SystemFont.new()


# --- Formats ------------------------------------------------------------------

## Entier avec espace fine insécable entre les milliers : 12 345.
static func group_digits(n: int) -> String:
	var digits := str(absi(n))
	var out := ""
	while digits.length() > 3:
		out = " " + digits.right(3) + out
		digits = digits.left(digits.length() - 3)
	return ("-" if n < 0 else "") + digits + out


## Nombre décimal à la française : 1,2.
static func decimal(x: float, places: int) -> String:
	return String.num(x, places).pad_decimals(places).replace(".", ",")


## Degrés et minutes décimales, comme sur une carte marine : 49°35,49′ S.
static func deg_min(value: float, positive: String, negative: String) -> String:
	var a := absf(value)
	var d := floori(a)
	var m := (a - d) * 60.0
	return "%d°%s′ %s" % [d, decimal(m, 2).lpad(5, "0"), positive if value >= 0.0 else negative]


# --- Géographie -----------------------------------------------------------------

func tmerc_to_lat_lon(x: float, y: float) -> Vector2:
	var D := deg_to_rad(LAT_0_DEG) + y / MERIDIAN_RADIUS
	var lat := asin(sin(D) / cosh(x / PRIME_VERTICAL_RADIUS))
	var lon := deg_to_rad(LON_0_DEG) + atan2(sinh(x / PRIME_VERTICAL_RADIUS), cos(D))
	return Vector2(rad_to_deg(lat), rad_to_deg(lon))


func get_nearest_location_index(x: float, y: float) -> int:
	var min_dist := INF
	var min_index := -1
	var cam_pos := Vector2(x, y)
	for pos_index in location_pos.size():
		var dist := cam_pos.distance_squared_to(location_pos[pos_index])
		if dist < min_dist:
			min_dist = dist
			min_index = pos_index
	return min_index


# --- Construction -----------------------------------------------------------------

func make_label(text: String, color: Color, right := false) -> Label:
	var label := Label.new()
	label.text = text
	label.add_theme_color_override("font_color", color)
	if right:
		label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return label


func build_table() -> void:
	mono.font_names = PackedStringArray(["Monospace"])

	var grid := GridContainer.new()
	grid.columns = 2
	grid.add_theme_constant_override("h_separation", 16)
	grid.add_theme_constant_override("v_separation", 2)
	panel.add_child(grid)

	for row in ROWS:
		if row is String:  # séparateur sur les deux colonnes
			grid.add_child(HSeparator.new())
			grid.add_child(HSeparator.new())
			continue
		var key: String = row[0]
		grid.add_child(make_label(row[1], NAME_COLOR))

		var value := make_label("—", Color.WHITE, true)
		values[key] = value
		if key != "place":
			value.add_theme_font_override("font", mono)
			grid.add_child(value)
			continue

		# lieu : icône de la famille devant le nom (police normale, plus lisible)
		var box := HBoxContainer.new()
		box.alignment = BoxContainer.ALIGNMENT_END
		box.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		place_icon = TextureRect.new()
		place_icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
		place_icon.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
		place_icon.custom_minimum_size = Vector2(PLACE_ICON_SIZE, PLACE_ICON_SIZE)
		box.add_child(place_icon)
		value.size_flags_horizontal = Control.SIZE_SHRINK_END
		box.add_child(value)
		grid.add_child(box)

	values["fps"].add_theme_color_override("font_color", MUTED_COLOR)


func _ready() -> void:
	assert(camera != null, "HUD : assigner la caméra dans l'inspecteur")
	cam_last_pos = camera.global_position
	build_table()

	for node in get_tree().root.find_children("*", "Node3D", true, false):
		if not node.has_meta("extras"):
			continue
		var meta: Dictionary = node.get_meta("extras")
		if "kerguelen:name" not in meta:
			continue
		var kind: String = meta.get("kerguelen:kind", "")
		location_names.append(meta["kerguelen:name"])
		location_families.append(PlaceLabels.FAMILY_OF_KIND.get(kind, "Other"))
		location_pos.append(Vector2(node.global_position.x, -node.global_position.z))


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_hud"):
		visible = not visible
		if visible:
			cam_last_pos = camera.global_position
			elapsed = 0.0
			speed = -1.0


# --- Mise à jour ----------------------------------------------------------------

func _process(delta: float) -> void:
	if not visible:
		return
	elapsed += delta
	if elapsed < REFRESH_TIME:
		return

	var pos := camera.global_position
	var raw_speed := (pos - cam_last_pos).length() / elapsed
	speed = raw_speed if speed < 0.0 else lerpf(speed, raw_speed, SPEED_SMOOTHING)
	var x := pos.x
	var y := -pos.z
	var lat_lon := tmerc_to_lat_lon(x, y)

	var nearest := get_nearest_location_index(x, y)
	if nearest >= 0:
		var dist := Vector2(x, y).distance_to(location_pos[nearest])
		values["place"].text = location_names[nearest]
		if dist >= 1000.0:
			values["distance"].text = "%s km" % decimal(dist / 1000.0, 1)
		else:
			values["distance"].text = "%s m" % group_digits(roundi(dist))
		place_icon.texture = load("res://assets/icons/%s.png" % location_families[nearest])

	values["lat"].text = deg_min(lat_lon.x, "N", "S")
	values["lon"].text = deg_min(lat_lon.y, "E", "O")
	values["local"].text = "%s / %s km" % [decimal(x / 1000.0, 1), decimal(y / 1000.0, 1)]
	values["altitude"].text = "%s m" % group_digits(roundi(pos.y))
	values["speed"].text = "%s km/h" % group_digits(roundi(speed * 3.6))
	values["multiplier"].text = "×%s" % decimal(camera.speed_multiplier, 2)
	values["fps"].text = "%d" % Engine.get_frames_per_second()

	cam_last_pos = pos
	elapsed = 0.0
