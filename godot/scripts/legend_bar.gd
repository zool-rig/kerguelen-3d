extends CanvasLayer

const EYE_OPEN := preload("res://assets/icons/eye_open.png")
const EYE_CLOSED := preload("res://assets/icons/eye_closed.png")
const ICON_SIZE := 32.0
const EYE_SIZE := 24.0
const HIDDEN_ALPHA := 0.35         # opacité de la barre quand F2 cache tout

@export var labels: PlaceLabels
@onready var row: HBoxContainer = $MarginContainer/PanelContainer/HBoxContainer

var eye_rects: Dictionary[String, TextureRect] = {}


func make_rect(tex: Texture2D, size: float) -> TextureRect:
	var rect := TextureRect.new()
	rect.texture = tex
	rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	rect.custom_minimum_size = Vector2(size, size)
	return rect


func _ready() -> void:
	assert(labels != null, "LegendBar : assigner Locations dans l'inspecteur")

	for family in labels.FAMILY_ORDER:
		var col := VBoxContainer.new()
		col.name = family
		row.add_child(col)

		var icon: Texture2D = load("res://assets/icons/%s.png" % family)
		col.add_child(make_rect(icon, ICON_SIZE))

		var eye := make_rect(EYE_OPEN, EYE_SIZE)
		col.add_child(eye)
		eye_rects[family] = eye

		# état initial lu sur les nœuds (Locations est prêt avant LegendBar)
		_on_family_visibility_changed(family, labels.family_nodes[family].visible)
	_on_all_visibility_changed(labels.visible)

	labels.family_visibility_changed.connect(_on_family_visibility_changed)
	labels.all_visibility_changed.connect(_on_all_visibility_changed)


func _on_family_visibility_changed(family: String, shown: bool) -> void:
	eye_rects[family].texture = EYE_OPEN if shown else EYE_CLOSED


func _on_all_visibility_changed(shown: bool) -> void:
	# F2 cache le nœud parent sans toucher aux familles : les yeux gardent leur état,
	# seule la barre entière s'estompe
	row.modulate.a = 1.0 if shown else HIDDEN_ALPHA


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_hud"):
		visible = not visible
