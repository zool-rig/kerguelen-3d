extends CanvasLayer


const Utils = preload("res://scripts/utils.gd")


@export var labels: PlaceLabels

@onready var filters_row: HFlowContainer = $PanelContainer/VBoxContainer/Filters_HContainer
@onready var item_list: ItemList = $PanelContainer/VBoxContainer/ItemList
@onready var line_edit: LineEdit = $PanelContainer/VBoxContainer/LineEdit


var sorted_places: Array[Dictionary] = []
var family_bits: Dictionary[String, int] = {}
var family_icons: Dictionary[String, Texture2D] = {}
var filter_text := ""
var family_filter : int = 0


func refresh_list() -> void:
	item_list.clear()
	for i in sorted_places.size():
		var place := sorted_places[i]
		if filter_text and filter_text not in place["folded_name"]:
			continue
			
		if family_bits[place["family"]] & family_filter == 0:
			continue
			
		var item_index := item_list.add_item(place["name"], family_icons[place["family"]])
		item_list.set_item_metadata(item_index, i)


func _ready() -> void:
	assert(labels != null, "PlacesMenu : assigner Locations dans l'inspecteur")
	
	visible = false
	
	for i in labels.FAMILY_ORDER.size():
		var family: String = labels.FAMILY_ORDER[i]
		family_icons[family] = load("res://assets/icons/%s.png" % family)
		family_bits[family] = 1 << i
		family_filter |= 1 << i
		
		var button := Button.new()
		button.text = family
		button.icon = family_icons[family]
		button.toggle_mode = true
		button.button_pressed = true
		button.add_theme_constant_override("icon_max_width", 20)
		button.toggled.connect(_on_filter_button_toggled.bind(1 << i))
		filters_row.add_child(button)
	
	sorted_places = labels.places.duplicate()
	sorted_places.sort_custom(func(a, b): return a.name.naturalnocasecmp_to(b.name) < 0)
	
	refresh_list()
	
	line_edit.text_changed.connect(_on_text_changed)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_places"):
		visible = not visible
		var camera: FlyCamera = get_viewport().get_camera_3d() as FlyCamera
		if camera:
			camera.controls_enabled = not visible
		if visible:
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		else:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
			

func _on_text_changed(text: String) -> void:
	filter_text = Utils.fold(text)
	refresh_list()
	

func _on_filter_button_toggled(state: bool, value: int) -> void:
	if state:
		family_filter |= value
	else:
		family_filter &= ~value
	refresh_list()
