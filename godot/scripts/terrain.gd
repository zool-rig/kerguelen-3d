class_name Terrain
extends Node3D


## Grille d'altitudes du MNT 30 m (dem_to_collision_grid.py) : int16 en décimètres, ligne 0
## au nord, gardée telle quelle en octets (78 Mo) et décodée à la lecture : la convertir en
## PackedFloat32Array doublerait la mémoire, et coûterait 39 millions de tours de boucle.
const COLS := 6000
const ROWS := 6500
const SPACING := 30.0

var heights_grid: PackedByteArray


## Altitude (m) de la grille au sommet (i, j).
func _h(i: int, j: int) -> float:
	return heights_grid.decode_s16(2 * (j * COLS + i)) * 0.1


func ground_height(x: float, z: float) -> float:
	var c := (x + 90000) / SPACING - 0.5
	var r := (z + 110000) / SPACING - 0.5
	var i := floori(c)
	if i < 0 or i > (COLS - 2):
		return 0.

	var j := floori(r)
	if j < 0 or j > (ROWS - 2):
		return 0.

	var u := c - i
	var v := r - j
	var h00 := _h(i, j)
	var h10 := _h(i + 1, j)
	var h01 := _h(i, j + 1)
	var h11 := _h(i + 1, j + 1)
	if u >= v:
		return h00 + u * (h10 - h00) + v * (h11 - h10)
	else:
		return h00 + u * (h11 - h01) + v * (h01 - h00)


func _ready() -> void:
	heights_grid = FileAccess.get_file_as_bytes(
		"res://assets/terrain/kerguelen_height_30.bin"
	)
	assert(heights_grid.size() == 2 * COLS * ROWS, "grille d'altitudes : %d octets au lieu de %d" % [heights_grid.size(), 2 * COLS * ROWS])
