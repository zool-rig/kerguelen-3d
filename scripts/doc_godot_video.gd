# Vol de caméra scripté pour l'animation du README → output/doc_renders/video/.
#
# Usage (depuis la racine du dépôt, avec un écran) :
#     rm -rf output/doc_renders/video && mkdir -p output/doc_renders/video
#     godot --path godot --resolution 1280x720 --fixed-fps 15 \
#         --write-movie "$PWD/output/doc_renders/video/frame.png" \
#         -s "$PWD/scripts/doc_godot_video.gd"
#     python scripts/doc_figures.py kerguelen_vol
#
# Le Movie Maker de Godot (--write-movie) écrit une image par image rendue et fait avancer
# le temps du jeu d'exactement 1/15 s par image, quel que soit le temps de rendu : les
# vagues et la caméra restent fluides même si la machine est lente.
#
# Le vol est fait de plans. Avant chaque plan, la caméra attend sur place que les tuiles
# fines soient chargées ; ces images d'attente sont listées dans keep.json (« drop ») pour
# que doc_figures.py les retire. Pendant un plan, les tuiles se chargent en vol, comme en
# jeu.
extends SceneTree

const FPS := 15.0
const ROSS := Vector3(-445.0, 1850.0, 26867.0)     # Godot : (est, haut, −nord)
const LONGUE := Vector3(30855.0, 0.0, 22585.0)

# Chaque plan : durée (s) et images clés (position, point visé), interpolées en
# Catmull-Rom (courbe lisse qui passe par toutes les clés).
var SHOTS := [
	{   # vue d'ensemble de l'île depuis 90 km, puis descente vers le sud du mont Ross ;
		# finit sur la première clé du plan suivant, qui enchaîne sans coupure
		"duration": 8.0,
		"keys": [
			[Vector3(0, 90000, 25000), Vector3(0, 0, -8000)],
			[Vector3(4000, 45000, 75000), Vector3(0, 0, 18000)],
			[Vector3(8000, 5500, 60000), Vector3(0, 300, 26000)],
		],
	},
	{   # arrivée par le sud sur le mont Ross, puis tour par l'ouest
		"duration": 11.0,
		"keys": [
			[Vector3(8000, 5500, 60000), Vector3(0, 300, 26000)],
			[Vector3(6500, 4200, 50000), ROSS + Vector3(0, -500, 0)],
			[Vector3(3500, 2900, 37000), ROSS + Vector3(0, -400, 0)],
			[Vector3(-5000, 2700, 34000), ROSS + Vector3(0, -400, 0)],
			[Vector3(-10500, 2500, 28500), ROSS + Vector3(0, -300, 0)],
		],
	},
	{   # la mer près de l'île Longue : vagues, écume, ressac. Lent : en rase-mottes, le
		# relief proche défile vite, et à 15 images/s un pas de plus de ~10 px par image
		# se voit comme des sauts (le relief et ses ombres semblent avancer et reculer)
		"duration": 9.0,
		"keys": [
			[LONGUE + Vector3(-700, 360, 850), LONGUE + Vector3(-200, 0, -300)],
			[LONGUE + Vector3(-250, 320, 650), LONGUE + Vector3(200, 0, -350)],
			[LONGUE + Vector3(200, 300, 540), LONGUE + Vector3(600, 0, -400)],
		],
	},
	{   # le golfe du Morbihan et ses îles, avec leurs noms
		"duration": 7.0,
		"keys": [
			[Vector3(46000, 5200, 34000), Vector3(40000, 0, 8000)],
			[Vector3(42000, 4200, 24000), Vector3(36000, 0, 0)],
			[Vector3(38000, 3600, 15000), Vector3(30000, 0, -8000)],
		],
	},
]

var main: Node
var cam: Camera3D
var frame := 0
var drop: Array[int] = []


func _initialize() -> void:
	main = load("res://main.tscn").instantiate()
	root.add_child(main)
	_run.call_deferred()


func _run() -> void:
	for n in ["HUD", "Help", "LegendBar", "MiniMap"]:
		main.get_node(n).visible = false
	cam = main.get_node("FlyCamera")
	cam.controls_enabled = false
	for shot in SHOTS:
		await hold(shot["keys"][0])
		var n := int(shot["duration"] * FPS)
		for i in n + 1:
			place(sample(shot["keys"], float(i) / n))
			await next_frame(false)
	var out := ProjectSettings.globalize_path("res://").path_join("../output/doc_renders/video/keep.json")
	var f := FileAccess.open(out, FileAccess.WRITE)
	f.store_string(JSON.stringify({"fps": FPS, "frames": frame, "drop": drop}))
	f.close()
	print("images : ", frame, ", à retirer : ", drop.size())
	quit()


# Une image ; `dropped` : image d'attente, à retirer de l'animation.
func next_frame(dropped: bool) -> void:
	if dropped:
		drop.append(frame)
	frame += 1
	await process_frame


# Caméra immobile au début du plan jusqu'à ce que les tuiles soient chargées.
func hold(key: Array) -> void:
	var tiles: Node = main.get_node("TerrainTiles")
	var idle := 0
	var count := 0
	while (idle < 20 or count < 15) and count < 600:
		place(key)
		await next_frame(true)
		count += 1
		idle = idle + 1 if tiles._queue.is_empty() and tiles._loading.is_empty() else 0


func place(key: Array) -> void:
	cam.global_position = key[0]
	cam.look_at(key[1], Vector3.UP)


# Catmull-Rom sur les clés (positions et points visés), t de 0 à 1, adouci aux deux
# bouts (smoothstep) pour que la caméra démarre et s'arrête sans à-coup.
func sample(keys: Array, t: float) -> Array:
	t = smoothstep(0.0, 1.0, t)
	var segs := keys.size() - 1
	var s := minf(t * segs, segs - 0.0001)
	var i := int(s)
	var u := s - i
	var out := []
	for c in 2:
		var p0: Vector3 = keys[maxi(i - 1, 0)][c]
		var p1: Vector3 = keys[i][c]
		var p2: Vector3 = keys[i + 1][c]
		var p3: Vector3 = keys[mini(i + 2, segs)][c]
		out.append(p1.cubic_interpolate(p2, p0, p3, u))
	return out
