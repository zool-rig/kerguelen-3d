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
#     godot_tuiles_a/b la même région de plus haut, sans interface, puis tuiles colorées
#                      par niveau (F4)
#     godot_rtin_a/b   la côte sud du mont Ross à 2,6 km : rendu normal, puis fil de fer
#                      (maillages RTIN des tuiles, albedo gris, sans mer ni
#                      brouillard)
#     godot_menu       menu des lieux (Tab) avec une recherche
#     godot_marqueur   marqueur posé sur le mont Ross
#     godot_mer        la mer près de l'île Longue : vagues, reflet, écume, ressac
#     godot_lacs_a/b   le lac Bontemps : lacs mats (rugosité du sol), puis rugosité de l'eau
#     godot_nuages     la couche de nuages (cachée dans main.tscn) et ses ombres
# Après chaque téléport de la caméra, la mesure de vitesse du HUD (moyenne glissante)
# est remise à zéro (reset_hud) : sinon elle affiche encore des dizaines de km/h après
# plusieurs secondes. Avant chaque capture, wait_tiles attend que le terrain par tuiles
# ait fini de charger les niveaux fins de la vue.
extends SceneTree

const ROSS := Vector3(-445.0, 1850.0, 26867.0)   # Godot : (est, haut, −nord)
const LONGUE := Vector3(30855.0, 0.0, 22585.0)   # mer à 300 m de la côte
var out_dir: String
var main: Node


func _initialize() -> void:
	out_dir = ProjectSettings.globalize_path("res://").path_join("../output/doc_renders")
	DirAccess.make_dir_recursive_absolute(out_dir)
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	_run.call_deferred()


func shot(name: String) -> void:
	await wait_tiles()
	for i in 3:
		await process_frame
	var path := out_dir.path_join(name + ".png")
	root.get_texture().get_image().save_png(path)
	print("capture : ", path)


func place_camera(pos: Vector3, look_at_point: Vector3) -> void:
	var cam: Camera3D = main.get_node("FlyCamera")
	cam.global_position = pos
	cam.look_at(look_at_point, Vector3.UP)
	reset_hud()


# Même remise à zéro que hud.gd quand on réaffiche le HUD (F3) : la vitesse repart de
# la prochaine mesure, prise sur une caméra immobile.
func reset_hud() -> void:
	var hud: Node = main.get_node("HUD")
	hud.cam_last_pos = main.get_node("FlyCamera").global_position
	hud.elapsed = 0.0
	hud.speed = -1.0


# Attend que TerrainTiles n'ait plus rien en attente ni en cours pendant 30 images de
# suite : une tuile chargée peut en demander d'autres (ses enfants) à l'image suivante.
func wait_tiles(timeout := 30.0) -> void:
	var tiles: Node = main.get_node("TerrainTiles")
	var idle := 0
	var t0 := Time.get_ticks_msec()
	while idle < 30 and Time.get_ticks_msec() - t0 < timeout * 1000.0:
		await process_frame
		idle = idle + 1 if tiles._queue.is_empty() and tiles._loading.is_empty() else 0


# Fil de fer des tuiles : albedo remplacé par un gris sombre, pour que les arêtes se
# lisent sur le fond clair ; mer et brouillard retirés. Tout est remis en place ensuite.
func wire_shot(name: String) -> void:
	await wait_tiles()
	var tiles: Node = main.get_node("TerrainTiles")
	var env: Environment = main.get_node("WorldEnvironment").environment
	var img := Image.create_empty(4, 4, false, Image.FORMAT_RGB8)
	img.fill(Color(0.3, 0.3, 0.3))
	var grey := ImageTexture.create_from_image(img)
	var saved := {}
	for tile in tiles._tiles.values():
		if tile.material:
			saved[tile] = tile.material.get_shader_parameter("albedo_tex")
			tile.material.set_shader_parameter("albedo_tex", grey)
	main.get_node("Sea").visible = false
	env.fog_enabled = false
	root.debug_draw = Viewport.DEBUG_DRAW_WIREFRAME
	await shot(name)
	root.debug_draw = Viewport.DEBUG_DRAW_DISABLED
	env.fog_enabled = true
	main.get_node("Sea").visible = true
	for tile in saved:
		tile.material.set_shader_parameter("albedo_tex", saved[tile])


# Rugosité de l'eau des lacs sur toutes les tuiles chargées (0,05 dans terrain_tile.gdshader).
func set_water_roughness(r: float) -> void:
	await wait_tiles()
	for tile in main.get_node("TerrainTiles")._tiles.values():
		if tile.material:
			tile.material.set_shader_parameter("water_roughness", r)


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
	await wait(3.0)   # FPS du HUD : moyenne sur 1 s, lente juste après le téléport
	await shot("godot_vue")

	# 3. la mer de près : vagues, reflet du soleil, écume et ressac le long de la côte
	main.get_node("HUD").visible = false
	main.get_node("LegendBar").visible = false
	var minimap: CanvasLayer = main.get_node("MiniMap")
	var tiles: Node = main.get_node("TerrainTiles")
	minimap.visible = false
	main.get_node("Locations").visible = false
	place_camera(ROSS + Vector3(7000, 3500, 17000), ROSS + Vector3(0, -1800, -9000))
	await wait(1.0)
	await shot("godot_tuiles_a")
	tiles.debug_levels = true
	await shot("godot_tuiles_b")
	tiles.debug_levels = false

	place_camera(ROSS + Vector3(6000, 800, 9000), ROSS + Vector3(0, -900, 0))
	await wait(1.0)
	await shot("godot_rtin_a")
	await wire_shot("godot_rtin_b")

	var bontemps := Vector3(-3777.8, 0.0, -6058.1)
	place_camera(bontemps + Vector3(-3000, 900, 2800), bontemps + Vector3(800, 100, -800))
	await wait(1.0)
	set_water_roughness(0.9)
	await shot("godot_lacs_a")
	set_water_roughness(0.05)
	await shot("godot_lacs_b")

	minimap.visible = true
	main.get_node("Locations").visible = true

	place_camera(LONGUE + Vector3(0, 350, 500), LONGUE)
	await wait(1.0)
	await shot("godot_mer")

	# 4. les nuages (cachés en mode vol) et leurs ombres, vue oblique à 6 km
	var clouds: Node3D = main.get_node("Clouds")
	clouds.visible = true
	place_camera(Vector3(10000, 6000, 40000), Vector3(0, 0, 25000))
	await wait(1.0)
	await shot("godot_nuages")
	clouds.visible = false
	main.get_node("HUD").visible = true
	reset_hud()
	main.get_node("LegendBar").visible = true

	# 5. menu des lieux, avec une recherche sans majuscule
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

	# 6. marqueur posé sur le mont Ross (bouton Marquer)
	menu.get_node("PanelContainer/VBoxContainer/HBoxContainer/Mark").pressed.emit()
	place_camera(ROSS + Vector3(-3500, 1200, 7500), ROSS + Vector3(0, 300, 0))
	await wait(5.0)   # chute et rebonds de la pointe
	await shot("godot_marqueur")

	quit()
