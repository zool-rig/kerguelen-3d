class_name Terrain
extends Node3D


## Grille d'altitudes du MNT (dem_to_collision_grid.py) : int16 en décimètres, ligne 0
## au nord, gardée telle quelle en octets (78 Mo en 30 m) et décodée à la lecture : la
## convertir en PackedFloat32Array doublerait la mémoire, et coûterait 39 millions de tours
## de boucle. La première grille présente est chargée : 30 m sur bureau, 60 m (un sommet
## sur deux, comme les tuiles du niveau 4) dans la version web (build_web.sh).
const GRIDS := [
	# fichier, pas (m), colonnes, lignes
	["res://assets/terrain/kerguelen_height_30.bin", 30.0, 6000, 6500],
	["res://assets/terrain/kerguelen_height_60.bin", 60.0, 3000, 3250],
]
## Centre du premier pixel 30 m (nord-ouest), en coordonnées Godot (x est, z = −nord).
const ORIGIN := Vector2(-89985.0, -109985.0)

var cols: int
var rows: int
var spacing: float
var heights_grid: PackedByteArray


## Altitude (m) de la grille au sommet (i, j).
func _h(i: int, j: int) -> float:
	return heights_grid.decode_s16(2 * (j * cols + i)) * 0.1


func ground_height(x: float, z: float) -> float:
	var c := (x - ORIGIN.x) / spacing
	var r := (z - ORIGIN.y) / spacing
	var i := floori(c)
	if i < 0 or i > (cols - 2):
		return 0.

	var j := floori(r)
	if j < 0 or j > (rows - 2):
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
	for grid in GRIDS:
		if FileAccess.file_exists(grid[0]):
			spacing = grid[1]
			cols = grid[2]
			rows = grid[3]
			heights_grid = FileAccess.get_file_as_bytes(grid[0])
			break
	assert(heights_grid.size() == 2 * cols * rows, "grille d'altitudes : %d octets au lieu de %d" % [heights_grid.size(), 2 * cols * rows])
