extends CanvasLayer


const Utils = preload("res://scripts/utils.gd")


@export var labels: PlaceLabels
@export var marker: PlaceMarker

@onready var filters_row: HFlowContainer = $PanelContainer/VBoxContainer/Filters_HContainer
@onready var item_list: ItemList = $PanelContainer/VBoxContainer/ItemList
@onready var line_edit: LineEdit = $PanelContainer/VBoxContainer/LineEdit
@onready var close_btn: Button = $PanelContainer/VBoxContainer/HBoxContainer/Close
@onready var mark_btn: Button = $PanelContainer/VBoxContainer/HBoxContainer/Mark
@onready var go_btn: Button = $PanelContainer/VBoxContainer/HBoxContainer/Go


var sorted_places: Array[Dictionary] = []
var family_bits: Dictionary[String, int] = {}
var family_icons: Dictionary[String, Texture2D] = {}
var filter_text := ""
var family_filter : int = 0
var selected_index : int = -1


func refresh_list() -> void:
	item_list.clear()
	for place in sorted_places:
		if filter_text and filter_text not in place["folded_name"]:
			continue
			
		if family_bits[place["family"]] & family_filter == 0:
			continue
			
		var item_index := item_list.add_item(place["name"], family_icons[place["family"]])
		item_list.set_item_metadata(item_index, place)
	# la liste a changé : l'ancien index ne désigne plus le même lieu
	_clear_selection()


func _clear_selection() -> void:
	selected_index = -1
	mark_btn.disabled = true
	go_btn.disabled = true


func _selected_place() -> Dictionary:
	return item_list.get_item_metadata(selected_index)


func _ready() -> void:
	assert(labels != null, "PlacesMenu : assigner Locations dans l'inspecteur")
	assert(marker != null, "PlacesMenu : assigner Marker dans l'inspecteur")
	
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
	item_list.item_clicked.connect(_on_list_item_clicked)
	close_btn.pressed.connect(close)
	mark_btn.pressed.connect(_on_mark_pressed)
	go_btn.pressed.connect(_on_go_pressed)


func close() -> void:
	visible = false
	var camera := get_viewport().get_camera_3d() as FlyCamera
	if camera:
		camera.controls_enabled = not visible
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_places"):
		visible = not visible
		var camera := get_viewport().get_camera_3d() as FlyCamera
		if camera:
			camera.controls_enabled = not visible
		if visible:
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			line_edit.grab_focus()
		else:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	elif visible and event.is_action_pressed("ui_cancel"):
		close()
		get_viewport().set_input_as_handled()


func _on_text_changed(text: String) -> void:
	filter_text = Utils.fold(text)
	refresh_list()
	

func _on_filter_button_toggled(state: bool, value: int) -> void:
	if state:
		family_filter |= value
	else:
		family_filter &= ~value
	refresh_list()
	
	
func _on_mark_pressed() -> void:
	var place := _selected_place()
	marker.mark_at(place["position"], labels.FAMILY_COLORS[place["family"]])
	close()


func _on_go_pressed() -> void:
	var place := _selected_place()
	marker.mark_at(place["position"], labels.FAMILY_COLORS[place["family"]])
	close()
	var camera := get_viewport().get_camera_3d() as FlyCamera
	if camera:
		camera.fly_to(place["position"])
	

func _on_list_item_clicked(index: int, at_position: Vector2, mouse_button_index: int) -> void:
	var selected := item_list.is_selected(index)
	mark_btn.disabled = not selected
	go_btn.disabled = not selected
	if selected:
		selected_index = index
	else:
		selected_index = -1
