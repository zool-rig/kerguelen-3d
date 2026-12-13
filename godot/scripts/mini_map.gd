class_name MiniMap
extends CanvasLayer
## Minimap : la carte de l'archipel (kerguelen_minimap.png, minimap_texture.py) et la
## position de la caméra, flèche orientée selon son cap.

@export var camera: Camera3D
@export var labels: PlaceLabels   ## F2 (tous les noms) cache aussi la minimap

@onready var map: TextureRect = $MarginContainer/PanelContainer/TextureRect
@onready var player: Sprite2D = $MarginContainer/PanelContainer/TextureRect/Player
@onready var marker: Sprite2D = $MarginContainer/PanelContainer/TextureRect/Marker


# Emprise de la carte (-te du pipeline), en coordonnées Godot : X est, Z sud (−Z nord).
const MIN_X := -90000.0
const MAX_X := 90000.0
const MIN_Z := -110000.0   # bord nord
const MAX_Z := 85000.0     # bord sud
const WIDTH := MAX_X - MIN_X     # 180 km
const HEIGHT := MAX_Z - MIN_Z    # 195 km


func map_position(pos: Vector3) -> Vector2:
	# monde → [0, 1] (u vers l'est, v vers le sud, comme l'image) → pixels de la carte ;
	# bornée : hors de l'emprise, la flèche reste au bord.
	var uv := Vector2(
		clampf((pos.x - MIN_X) / WIDTH, 0.0, 1.0),
		clampf((pos.z - MIN_Z) / HEIGHT, 0.0, 1.0),
	)
	uv *= map.size
	return uv
	

func _ready() -> void:
	unmark()
	if labels:
		labels.all_visibility_changed.connect(_on_all_visibility_changed)


func _on_all_visibility_changed(shown: bool) -> void:
	visible = shown


func _process(_delta: float) -> void:
	if camera == null:
		return
	var pos := camera.global_position
	player.position = map_position(pos)
	# lacet positif = tourne à gauche (antihoraire vu de dessus) ; rotation 2D positive =
	# sens horaire à l'écran : d'où le signe moins. Flèche dessinée vers le nord.
	player.rotation = -camera.rotation.y
	

func mark_at(pos: Vector3, color: Color) -> void:
	marker.visible = true
	marker.position = map_position(pos)
	marker.modulate = color
	

func unmark() -> void:
	marker.visible = false
