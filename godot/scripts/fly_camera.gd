class_name FlyCamera
extends Camera3D
## Caméra libre pour survoler l'île.
##
## Repère : X est, Y haut, -Z nord, 1 unité = 1 m. L'île fait ~180 km de large.

@export var speed := 500.0        ## m/s
@export var speed_multiplier := 1.0
@export var mouse_sensitivity := 0.002   ## radians par pixel
@export var terrain: Terrain

const SPEED_MULTIPLIER_FACTOR := 1.25
const MIN_SPEED_MULTIPLIER := 0.01
const MAX_SPEED_MULTIPLIER := 100.0

const MIN_ALTITUDE_OFFSET := 5.0
const MAX_ALTITUDE := 100000.0

## fly_to : distance horizontale d'arrêt avant le lieu, en m. Doit rester supérieure à
## PlaceMarker.VISIBILITY_RANGE_END, sinon le marqueur disparaît à l'arrivée.
const STOP_DISTANCE := 4000.0
const STOP_HEIGHT := 1500.0   ## m au-dessus du lieu
## fly_to : durée = distance / FLY_SPEED, bornée entre FLY_MIN_TIME et FLY_MAX_TIME.
const FLY_SPEED := 15000.0    ## m/s en moyenne
const FLY_MIN_TIME := 2.0     ## s
const FLY_MAX_TIME := 7.0     ## s
## Bosse de la trajectoire : FLY_BUMP_RATIO × distance, et assez pour passer FLY_MIN_PEAK
## au milieu du vol (Mont Ross : 1 850 m), sans dépasser la moitié de la distance.
const FLY_BUMP_RATIO := 0.15
const FLY_MIN_PEAK := 2500.0  ## m

## Faux quand un menu est ouvert : la caméra ignore clavier et souris.
var controls_enabled := true

# vol en cours (fly_to) : départ et arrivée, figés au lancement
var _flight: Tween
var _from_pos: Vector3
var _to_pos: Vector3
var _from_heading := 0.0
var _to_heading := 0.0
var _from_pitch := 0.0
var _to_pitch := 0.0
var _bump := 0.0


func _ready() -> void:
	# navigateur : capture refusée sans geste de l'utilisateur (clic gauche, plus bas)
	if not OS.has_feature("web"):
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
		if event is InputEventMouseMotion and not is_flying():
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
	if is_flying():
		if input.is_zero_approx() and is_zero_approx(vertical):
			return
		stop_flight()  # une touche de déplacement reprend la main
	var local_dir := Vector3(input.x, 0, input.y)
	var world_dir := global_basis * local_dir + Vector3.UP * vertical
	world_dir = world_dir.limit_length(1.0)
	position += world_dir * speed * speed_multiplier * delta
	var floor_y := CameraUtils.min_altitude(terrain, position, MIN_ALTITUDE_OFFSET)
	position.y = clampf(position.y, floor_y, MAX_ALTITUDE)


## Vole jusqu'à un point d'observation de `target` (STOP_DISTANCE avant, STOP_HEIGHT
## au-dessus) et finit en le regardant. Une touche de déplacement interrompt le vol.
func fly_to(target: Vector3) -> void:
	var h_dir := Vector3(
		target.x - global_position.x,
		0,
		target.z - global_position.z
	)
	if h_dir.is_zero_approx():
		# pile au-dessus du lieu : garder le cap actuel
		h_dir = Vector3(-global_basis.z.x, 0, -global_basis.z.z)
	h_dir = h_dir.normalized()
	var arrival := target - h_dir * STOP_DISTANCE + Vector3.UP * STOP_HEIGHT
	var v := target - arrival
	var heading := atan2(-v.x, -v.z)
	var pitch := atan2(v.y, Vector2(v.x, v.z).length())

	stop_flight()
	_from_pos = global_position
	_to_pos = arrival
	_from_heading = rotation.y
	_to_heading = heading
	_from_pitch = rotation.x
	_to_pitch = pitch
	var dist := Vector2(arrival.x - _from_pos.x, arrival.z - _from_pos.z).length()
	var climb := FLY_MIN_PEAK - 0.5 * (_from_pos.y + arrival.y)
	_bump = maxf(FLY_BUMP_RATIO * dist, minf(climb, 0.5 * dist))
	var duration := clampf(dist / FLY_SPEED, FLY_MIN_TIME, FLY_MAX_TIME)

	_flight = create_tween().set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN_OUT)
	_flight.tween_method(_fly_step, 0.0, 1.0, duration)


func is_flying() -> bool:
	return _flight != null and _flight.is_running()


func stop_flight() -> void:
	if _flight:
		_flight.kill()
		_flight = null


# t de 0 à 1 (déjà adouci par le tween)
func _fly_step(t: float) -> void:
	var pos := _from_pos.lerp(_to_pos, t)
	pos.y += 4.0 * t * (1.0 - t) * _bump
	# au départ d'une vallée, la trajectoire peut traverser une pente raide
	pos.y = maxf(pos.y, CameraUtils.min_altitude(terrain, pos, MIN_ALTITUDE_OFFSET))
	global_position = pos
	# cap : vers la cible dès le début ; tangage : rejoint la plongée finale en fin de vol
	rotation.y = lerp_angle(_from_heading, _to_heading, smoothstep(0.0, 0.5, t))
	rotation.x = lerpf(_from_pitch, _to_pitch, smoothstep(0.3, 1.0, t))
