class_name FlyCamera
extends Camera3D
## Caméra libre pour survoler l'île.
##
## Repère : X est, Y haut, -Z nord, 1 unité = 1 m. L'île fait ~180 km de large.

@export var speed := 500.0        ## m/s
@export var speed_multiplier := 1.0
@export var mouse_sensitivity := 0.002   ## radians par pixel

const SPEED_MULTIPLIER_FACTOR := 1.25
const MIN_SPEED_MULTIPLIER := 0.01
const MAX_SPEED_MULTIPLIER := 100.0

const MIN_ALTITUDE := 2.0
const MAX_ALTITUDE := 100000.0

## Faux quand un menu est ouvert : la caméra ignore clavier et souris.
var controls_enabled := true

func _ready() -> void:
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	speed_multiplier = 20.0


func _unhandled_input(event: InputEvent) -> void:
	if not controls_enabled:
		return
	if event.is_action_pressed("ui_cancel"):
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		
	if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		if event is InputEventMouseButton:
			if event.is_pressed():
				if event.button_index == MOUSE_BUTTON_WHEEL_UP:
					speed_multiplier *= SPEED_MULTIPLIER_FACTOR
				if event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
					speed_multiplier /= SPEED_MULTIPLIER_FACTOR
				speed_multiplier = clampf(
					speed_multiplier,
					MIN_SPEED_MULTIPLIER,
					MAX_SPEED_MULTIPLIER
				)
		if event is InputEventMouseMotion:
			rotation.y -= event.relative.x * mouse_sensitivity
			rotation.x -= event.relative.y * mouse_sensitivity
			rotation.x = clampf(rotation.x, deg_to_rad(-89), deg_to_rad(89))
	elif event is InputEventMouseButton:
		if event.is_pressed() and event.button_index == MOUSE_BUTTON_LEFT:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _process(delta: float) -> void:
	if not controls_enabled:
		return
	var input := Input.get_vector("fly_left", "fly_right", "fly_forward", "fly_backward")
	var vertical := Input.get_axis("fly_down", "fly_up")
	var local_dir := Vector3(input.x, 0, input.y)
	var world_dir := global_basis * local_dir + Vector3.UP * vertical
	world_dir = world_dir.limit_length(1.0)
	position += world_dir * speed * speed_multiplier * delta
	position.y = clampf(position.y, MIN_ALTITUDE, MAX_ALTITUDE)
