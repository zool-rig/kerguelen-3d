@tool
extends Node3D
## Couche de nuages : deux plans enfants qui partagent la densité de clouds.gdshaderinc.
##   Layer    la couche visible (clouds.gdshader), sans ombre
##   Shadows  la même couche, seulement dans la shadow map (cloud_shadows.gdshader)
## Ce script pose les réglages communs sur les deux matériaux, traduit la couverture
## voulue en seuil sur le bruit, et garde la couche au-dessus de la caméra (en jeu).

@export_range(0.0, 1.0) var coverage := 0.3:   ## part du ciel couverte
	set(v):
		coverage = v
		_update_threshold()
@export var altitude := 1500.0:                ## m
	set(v):
		altitude = v
		position.y = v
@export var wind := Vector2(9.0, 1.5):         ## m/s (est, sud) : vent d'ouest
	set(v):
		wind = v
		_set_param("wind", v)
@export var softness := 0.06:                  ## largeur du bord flou, en unités de bruit
	set(v):
		softness = v
		_update_threshold()

const SNAP := 10000.0   # m : pas des déplacements (taille des carrés du plan)
var _samples := PackedFloat32Array()   # bruit combiné, trié, pour la couverture


func _ready() -> void:
	position.y = altitude
	_set_param("wind", wind)
	var noise: NoiseTexture2D = _material("Layer").get_shader_parameter("cloud_noise")
	if noise.get_image() == null:   # générée dans un thread au chargement
		await noise.changed
	_sample_noise(noise.get_image())
	_update_threshold()


func _process(_delta: float) -> void:
	if Engine.is_editor_hint():
		return
	var cam := get_viewport().get_camera_3d()
	if cam:   # par pas de SNAP : le motif est calé sur le monde, il ne bouge pas
		position.x = snappedf(cam.global_position.x, SNAP)
		position.z = snappedf(cam.global_position.z, SNAP)


# Le bruit n'est pas uniforme (plutôt en cloche) : pour couvrir 30 % du ciel, le seuil
# est le quantile à 70 % de la valeur combinée, mesuré sur la texture.
# Mêmes poids que cloud_density ; chaque échelle prise en un point indépendant.
func _sample_noise(img: Image) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 1
	var w := img.get_width()
	var h := img.get_height()
	_samples.resize(8192)
	for k in _samples.size():
		var weather := img.get_pixel(rng.randi() % w, rng.randi() % h).r
		var big := img.get_pixel(rng.randi() % w, rng.randi() % h).r
		var detail := img.get_pixel(rng.randi() % w, rng.randi() % h).r
		_samples[k] = 0.45 * weather + 0.4 * big + 0.15 * detail
	_samples.sort()


func _update_threshold() -> void:
	if _samples.is_empty():
		return
	var i := clampi(int((1.0 - coverage) * _samples.size()), 0, _samples.size() - 1)
	# densité 0,5 (milieu du bord flou) au quantile : début du bord une demi-largeur avant
	_set_param("threshold", _samples[i] - softness * 0.5)
	_set_param("softness", softness)


func _material(child: String) -> ShaderMaterial:
	var mesh: MeshInstance3D = get_node_or_null(child)
	return mesh.material_override if mesh else null


func _set_param(param: String, value: Variant) -> void:
	for child in ["Layer", "Shadows"]:
		var mat := _material(child)
		if mat:
			mat.set_shader_parameter(param, value)
