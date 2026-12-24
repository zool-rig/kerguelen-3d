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
	[["toggle_labels_all"], "Afficher / cacher tous les noms"],
	[["toggle_hud"], "HUD, barre des familles, aide et minimap"],
	[["toggle_places"], "Menu des lieux (recherche, filtres)"],
	[["debug_tiles"], "Tuiles du terrain colorées par niveau"],
	[["toggle_labels_peaks", "toggle_labels_land"], "Une famille de noms (voir la barre en haut à droite)"],
]
const KEY_COLOR := Color(1.0, 0.85, 0.45)  # touches en jaune pâle, descriptions en blanc

@onready var grid: GridContainer = %Grid
# F3 cache l'aide et la rétablit selon le dernier choix de F1 (_wanted)
var _wanted := true
var _hud_shown := true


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


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("toggle_help"):
		# F1 affiche ou cache l'aide, même quand F3 a caché le reste de l'interface
		visible = not visible
		_wanted = visible
		get_viewport().set_input_as_handled()
	elif event.is_action_pressed("toggle_hud"):
		_hud_shown = not _hud_shown   # pas set_input_as_handled : le HUD et la barre écoutent aussi
		visible = _wanted and _hud_shown
