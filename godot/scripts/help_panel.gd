extends CanvasLayer
## Panneau des commandes (F1), visible au lancement. Les touches sont lues dans
## l'InputMap (KeyNames.key_text) : changer un raccourci dans project.godot suffit.

# Une ligne = [actions, description]. Plusieurs actions sur une même ligne sont
# affichées côte à côte (ZQSD) ; une chaîne qui n'est pas une action (souris…) est
# affichée telle quelle.
const ENTRIES := [
	[["fly_forward", "fly_left", "fly_backward", "fly_right"], "Avancer, se décaler, reculer"],
	[["fly_up", "fly_down"], "Monter / descendre"],
	[["Souris"], "Regarder"],
	[["Molette"], "Vitesse ×1,25 / ÷1,25"],
	[["Échap"], "Libérer la souris"],
	[["Clic gauche"], "Reprendre la souris"],
	[[], ""],
	[["toggle_help"], "Afficher / cacher cette aide"],
	[["toggle_labels_all"], "Afficher / cacher les noms, la minimap et l'aide"],
	[["toggle_hud"], "HUD et barre des familles"],
	[["toggle_places"], "Menu des lieux (recherche, filtres)"],
	[["toggle_labels_peaks", "toggle_labels_land"], "Une famille de noms (voir la barre en haut à droite)"],
]
const KEY_COLOR := Color(1.0, 0.85, 0.45)  # touches en jaune pâle, descriptions en blanc

@export var labels: PlaceLabels   ## F2 (tous les noms) cache aussi l'aide

@onready var grid: GridContainer = %Grid
# état de l'aide (F1) au moment où F2 a tout caché, rétabli quand F2 réaffiche
var _visible_before_hide := true


func keys_text(actions: Array) -> String:
	var keys: PackedStringArray = []
	for action in actions:
		if InputMap.has_action(action):
			keys.append(KeyNames.key_text(action))
		else:
			keys.append(action)
	# première et dernière touche d'une rangée (& … à) : « & … à » plutôt que deux touches
	if actions.size() == 2 and str(actions[0]).begins_with("toggle_labels_"):
		return "%s … %s" % [keys[0], keys[1]]
	return " ".join(keys)


func add_label(text: String, color: Color = Color.WHITE) -> void:
	var label := Label.new()
	label.text = text
	label.add_theme_color_override("font_color", color)
	grid.add_child(label)


func _ready() -> void:
	for entry in ENTRIES:
		add_label(keys_text(entry[0]), KEY_COLOR)
		add_label(entry[1])
	if labels:
		labels.all_visibility_changed.connect(_on_all_visibility_changed)


func _on_all_visibility_changed(shown: bool) -> void:
	if shown:
		visible = _visible_before_hide
	else:
		_visible_before_hide = visible
		visible = false


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_help"):
		visible = not visible
		get_viewport().set_input_as_handled()
