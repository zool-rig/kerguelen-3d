class_name Terrain
extends Node3D


const COLS := 1500
const ROWS := 1625

var heights_grid: PackedFloat32Array


func ground_height(x: float, z: float) -> float:
	var c := (x + 90000) / 120 - 0.5
	var r := (z + 110000) / 120 - 0.5
	var i := floori(c)
	if i < 0 or i > (COLS - 2):
		return 0.
	
	var j := floori(r)
	if j < 0 or j > (ROWS - 2):
		return 0.
	
	var u := c - i
	var v := r - j
	var h00: float = heights_grid[j * COLS + i]
	var h10: float = heights_grid[j * COLS + (i + 1)]
	var h01: float = heights_grid[(j + 1) * COLS + i]
	var h11: float = heights_grid[(j + 1) * COLS + (i + 1)]
	if u >= v:
		return h00 + u * (h10 - h00) + v * (h11 - h10)
	else:
		return h00 + u * (h11 - h01) + v * (h01 - h00)


func _ready() -> void:
	heights_grid = FileAccess.get_file_as_bytes(
		"res://assets/terrain/kerguelen_height_120.bin"
	).to_float32_array()
	assert(heights_grid.size() == COLS * ROWS, "grille d'altitudes : %d valeurs au lieu de %d" % [heights_grid.size(), COLS * ROWS])
