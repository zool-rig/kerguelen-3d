class_name PlaceMarker
extends Node3D
## Marqueur d'un lieu : colonne de lumière (Beam) + pointe (Pin) de taille
## constante à l'écran, qui tombe du ciel puis flotte en tournant.
##
## Pin (Node3D) porte l'échelle liée à la distance ; PinMesh, son enfant, porte
## l'animation : ses déplacements, en unités de la pointe, suivent donc l'échelle.

# « pixels » du viewport = pixels logiques : base 1280 × 720 (stretch canvas_items,
# project.godot), donc une taille fixe en proportion de l'écran
const PIN_PIXELS := 28.0        # hauteur de la pointe à l'écran
const BEAM_PIXELS := 3.0        # rayon de la colonne à l'écran…
const BEAM_MIN_RADIUS := 8.0    # …mais jamais moins que ça, en m
const BEAM_HEIGHT := 3000.0     # m, = hauteur du CylinderMesh de Beam…
const BEAM_MIN_PINS := 8.0      # …étirée pour toujours dépasser 8 hauteurs de pointe
const MESH_HALF_HEIGHT := 0.5   # PinMesh : cône de hauteur 1 centré → pointe à y - 0.5
const HOVER := 0.3              # en hauteurs de pointe, entre le sol et la pointe
const BOB := 0.25               # amplitude du flottement
const BOB_TIME := 1.2           # s, montée (et autant pour la descente)
const SPIN_TIME := 4.0          # s par tour
const DROP_HEIGHT := 10.0       # d'où tombe la pointe
const DROP_TIME := 1.5          # s
const VISIBILITY_RANGE_END := 3000.0  # m, distance horizontale où l'on considère être arrivé

@onready var pin: Node3D = $Pin
@onready var pin_mesh: MeshInstance3D = $Pin/PinMesh
@onready var beam: MeshInstance3D = $Beam

@export var minimap: MiniMap

var _tweens: Array[Tween] = []
# armé une fois la caméra sortie de VISIBILITY_RANGE_END : un lieu marqué alors
# qu'on est déjà dessus reste affiché tant qu'on ne s'en est pas éloigné
var _armed := false


func _ready() -> void:
	assert(minimap != null, "Marker : assigner Minimap dans l'inspecteur")
	
	unmark()


## Pose le marqueur sur `pos` (position globale), à la couleur `color`.
func mark_at(pos: Vector3, color: Color) -> void:
	global_position = pos
	pin_mesh.set_instance_shader_parameter("color", color)
	beam.set_instance_shader_parameter("color", color)
	visible = true
	_armed = false
	set_process(true)
	_update()
	_animate()
	minimap.mark_at(pos, color)


func unmark() -> void:
	visible = false
	set_process(false)
	_kill_tweens()
	minimap.unmark()


func _process(_delta: float) -> void:
	_update()


func _update() -> void:
	var camera := get_viewport().get_camera_3d()
	if camera == null:
		return
	_update_visibility(camera)
	if visible:
		_update_scale(camera)


func _update_visibility(camera: Camera3D) -> void:
	var cam_pos := camera.global_position
	cam_pos.y = 0.0
	var target_pos := global_position
	target_pos.y = 0.0
	var d := cam_pos.distance_to(target_pos)
	if d > VISIBILITY_RANGE_END:
		_armed = true
	elif _armed:
		unmark()


func _update_scale(camera: Camera3D) -> void:
	# taille d'un pixel à la distance du marqueur (comme fixed_size des Label3D)
	var d := camera.global_position.distance_to(global_position)
	var world_per_px := 2.0 * d * tan(deg_to_rad(camera.fov) * 0.5) / get_viewport().get_visible_rect().size.y
	pin.scale = Vector3.ONE * PIN_PIXELS * world_per_px
	var r := maxf(BEAM_PIXELS * world_per_px, BEAM_MIN_RADIUS)
	var stretch := maxf(1.0, BEAM_MIN_PINS * pin.scale.y / BEAM_HEIGHT)
	beam.scale = Vector3(r, stretch, r)
	beam.position.y = 0.5 * BEAM_HEIGHT * stretch  # cylindre centré : base au sol


func _kill_tweens() -> void:
	for t in _tweens:
		t.kill()
	_tweens.clear()


func _animate() -> void:
	_kill_tweens()
	var rest := MESH_HALF_HEIGHT + HOVER
	pin_mesh.position.y = rest + DROP_HEIGHT
	pin_mesh.rotation.y = 0.0

	# chute avec rebonds, puis flottement en boucle
	var drop := create_tween()
	drop.tween_property(pin_mesh, "position:y", rest, DROP_TIME) \
		.set_trans(Tween.TRANS_BOUNCE).set_ease(Tween.EASE_OUT)
	drop.tween_callback(_start_bob.bind(rest))
	_tweens.append(drop)

	# rotation continue dès le début
	var spin := create_tween().set_loops()
	spin.tween_property(pin_mesh, "rotation:y", TAU, SPIN_TIME).from(0.0)
	_tweens.append(spin)


func _start_bob(rest: float) -> void:
	var bob := create_tween().set_loops() \
		.set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
	bob.tween_property(pin_mesh, "position:y", rest + BOB, BOB_TIME)
	bob.tween_property(pin_mesh, "position:y", rest, BOB_TIME)
	_tweens.append(bob)
