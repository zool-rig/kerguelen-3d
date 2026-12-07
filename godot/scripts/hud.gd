extends CanvasLayer

const REFRESH_TIME := 0.2
const LAT_0_DEG := -49.35  # φ₀
const LON_0_DEG := 69.5  # λ₀ 
const MERIDIAN_RADIUS := 6372236.8
const PRIME_VERTICAL_RADIUS := 6390461.7


@export var camera: Camera3D
@onready var label: Label = $PanelContainer/Label
var elapsed := 0.0
var cam_last_pos := Vector3()
var location_names: Array[String] = []
var location_pos: Array[Vector2] = []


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
		var pos := location_pos[pos_index]
		var dist := cam_pos.distance_squared_to(pos)
		if dist < min_dist:
			min_dist = dist
			min_index = pos_index
	return min_index


func _ready() -> void:
	assert(camera != null, "HUD : assigner la caméra dans l'inspecteur")
	cam_last_pos = camera.global_position
	for node in get_tree().root.find_children("*", "Node3D", true, false):
		if not node.has_meta("extras"):
			continue

		var meta: Dictionary = node.get_meta("extras")
		if "kerguelen:name" not in meta:
			continue

		location_names.append(meta["kerguelen:name"])
		location_pos.append(Vector2(node.global_position.x, -node.global_position.z))


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_hud"):
		visible = not visible
		if visible:
			cam_last_pos = camera.global_position
			elapsed = 0.0


func _process(delta: float) -> void:
	if not visible:
		return
	elapsed += delta
	if elapsed < REFRESH_TIME:
		return
	
	var speed := (camera.global_position - cam_last_pos).length() / elapsed
	var x := camera.global_position.x
	var y := -camera.global_position.z
	var lat_lon := tmerc_to_lat_lon(x, y)
	var nearest_location_index := get_nearest_location_index(x, y)
	var nearest_location_text := "-"
	if nearest_location_index >= 0:
		var cam_pos := Vector2(x, y)
		var nearest_location_name := location_names[nearest_location_index]
		var nearest_location_pos := location_pos[nearest_location_index]
		var nearest_location_dist := cam_pos.distance_to(nearest_location_pos) / 1000
		nearest_location_text = "%s (%.1fkm)" % [nearest_location_name, nearest_location_dist]
	
	var lines: Array[String] = [
		"FPS : %d" % Engine.get_frames_per_second(),
		"Speed : %dm/s %dkm/h | Mult : x%.2f" % [speed, speed * 3.6, camera.speed_multiplier],
		"Altitude : %dm" % camera.global_position.y,
		"Est : %.1fkm | North : %.1fkm" % [(x / 1000), (y / 1000)],
		"Lat : %.4f°S | Lon : %.4f°E" % [-lat_lon.x, lat_lon.y],
		"Location : %s" % nearest_location_text
	]
	label.text = "\n".join(lines)
	
	cam_last_pos = camera.global_position
	elapsed = 0.0
