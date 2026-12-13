# Captures du projet Godot pour la documentation → output/doc_renders/godot_*.png.
#
# Usage (depuis la racine du dépôt, avec un écran : la fenêtre s'ouvre puis se ferme seule) :
#     godot --path godot -s "$PWD/scripts/doc_godot.gd"
#
# Script SceneTree : il charge main.tscn tel quel, sans rien modifier au projet, puis
# enchaîne les vues en pilotant les nœuds de la scène (caméra, menu, marqueur) et capture
# le viewport à chaque étape. doc_figures.py recadre et compresse.
#     godot_depart     la vue au lancement (caméra de main.tscn) : HUD, aide, légende
#     godot_vue        le mont Ross depuis le sud-est, aide masquée (F1) : noms et icônes
#     godot_menu       menu des lieux (Tab) avec une recherche
#     godot_marqueur   marqueur posé sur le mont Ross
# Après chaque déplacement, on attend que la vitesse du HUD (moyenne glissante) retombe :
# la caméra a été téléportée.
extends SceneTree

const ROSS := Vector3(-445.0, 1850.0, 26867.0)   # Godot : (est, haut, −nord)
var out_dir: String
var main: Node


func _initialize() -> void:
	out_dir = ProjectSettings.globalize_path("res://").path_join("../output/doc_renders")
	DirAccess.make_dir_recursive_absolute(out_dir)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	_run.call_deferred()


func shot(name: String) -> void:
	for i in 3:
		await process_frame
	var path := out_dir.path_join(name + ".png")
	root.get_texture().get_image().save_png(path)
	print("capture : ", path)


func place_camera(pos: Vector3, look_at_point: Vector3) -> void:
	var cam: Camera3D = main.get_node("FlyCamera")
	cam.global_position = pos
	cam.look_at(look_at_point, Vector3.UP)


func wait(seconds: float) -> void:
	await create_timer(seconds).timeout


func _run() -> void:
	await wait(3.0)   # import, shaders, premier HUD

	# 1. la vue au lancement, interface par défaut (HUD, aide, légende)
	await wait(3.0)
	await shot("godot_depart")

	# 2. le mont Ross de près, sans l'aide
	main.get_node("Help").visible = false
	place_camera(ROSS + Vector3(4000, 1500, 9000), ROSS + Vector3(0, -600, 0))
	await wait(5.0)
	await shot("godot_vue")

	# 3. menu des lieux, avec une recherche sans majuscule
	var menu: CanvasLayer = main.get_node("PlacesMenu")
	var ev := InputEventAction.new()
	ev.action = "toggle_places"
	ev.pressed = true
	Input.parse_input_event(ev)
	await wait(0.5)
	var line_edit: LineEdit = menu.get_node("PanelContainer/VBoxContainer/LineEdit")
	line_edit.text = "mont r"
	line_edit.text_changed.emit(line_edit.text)
	var item_list: ItemList = menu.get_node("PanelContainer/VBoxContainer/ItemList")
	for i in item_list.item_count:
		if item_list.get_item_text(i) == "Mont Ross":
			item_list.select(i)
			menu._on_list_item_clicked(i, Vector2.ZERO, MOUSE_BUTTON_LEFT)
	await wait(0.5)
	await shot("godot_menu")

	# 4. marqueur posé sur le mont Ross (bouton Marquer)
	menu.get_node("PanelContainer/VBoxContainer/HBoxContainer/Mark").pressed.emit()
	place_camera(ROSS + Vector3(-3500, 1200, 7500), ROSS + Vector3(0, 300, 0))
	await wait(5.0)   # chute et rebonds de la pointe, vitesse du HUD
	await shot("godot_marqueur")

	quit()
