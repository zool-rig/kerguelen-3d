class_name TerrainTiles
extends Node3D
## Terrain à résolution dynamique : quadtree de tuiles (scripts/make_tiles.py), choisies
## selon leur erreur à l'écran et chargées en arrière-plan.
##
## Chaque tuile a 256 × 256 cellules et une texture de 1024 px ; chaque niveau divise sa
## taille par 2 (pas des sommets de 960 m au niveau 0 à 30 m aux feuilles, albedo 4 fois
## plus fin). À chaque image :
##   1. sélection : on descend depuis la racine tant que le pas d'une tuile, vu depuis la
##      caméra, dépasse pixel_error pixels à l'écran (et qu'elle a des enfants) ;
##   2. on n'affiche les enfants que quand ils sont tous chargés : sinon le parent reste ;
##   3. chargement : albedo et normales par ResourceLoader (thread), maillage construit
##      dans le WorkerThreadPool à partir du .rtin (sommets RTIN, altitudes, normales,
##      triangles), puis assemblé sur le thread principal ;
##   4. les tuiles inutilisées depuis UNLOAD_DELAY secondes sont libérées.
## Chaque tuile est un RTIN précalculé (make_tiles.py) : grands triangles dans la mer et
## sur les pentes régulières, petits dans le relief accidenté et sur la côte.
## Entre deux tuiles, les bords ne coïncident pas (un niveau plus grossier n'a qu'un sommet
## sur deux, et deux RTIN voisins ne gardent pas les mêmes sommets sur leur bord commun) :
## des jupes verticales autour de chaque tuile bouchent les fissures.

const TILES_DIR := "res://assets/tiles/"
const TILE_SHADER := preload("res://shaders/terrain_tile.gdshader")
const UNLOAD_DELAY := 5.0           ## s sans servir avant de libérer une tuile
const MAX_LOADS := 6                ## chargements simultanés
const LEVEL_COLORS: Array[Color] = [
	Color(0.9, 0.3, 0.3), Color(0.9, 0.6, 0.2), Color(0.9, 0.9, 0.3),
	Color(0.3, 0.8, 0.3), Color(0.3, 0.6, 0.9), Color(0.7, 0.4, 0.9),
]

@export var camera: Camera3D
## Erreur tolérée à l'écran, en pixels, pour le pas des sommets (le texel fait 1/4 du pas).
@export var pixel_error := 4.0
## Terrain glTF remplacé : ses maillages sont supprimés au démarrage (on garde ses nœuds
## de toponymes et le script terrain.gd).
@export var replaces: Node3D
## Normales des rides des lacs (main.tscn : la texture de vagues de la mer).
@export var wave_normal: Texture2D
## Teinte chaque tuile selon son niveau (touche F4).
@export var debug_levels := false:
	set(v):
		debug_levels = v
		for tile in _tiles.values():
			if tile.material:
				_apply_tint(tile)

enum State { NONE, QUEUED, LOADING, READY }


class Tile:
	var level: int
	var tx: int
	var ty: int
	var spacing: float
	var aabb: AABB
	var children: Array[Tile] = []
	var state := State.NONE
	var last_used := 0.0
	var task_id := -1
	var arrays: Array          # rempli par le thread : sommets, normales, UV, indices
	var texture_path: String
	var normal_path: String
	var material: ShaderMaterial
	var instance: MeshInstance3D


var _cells: int
var _coast_mask: Texture2D     # masque terre / mer lissé, commun à toutes les tuiles
var _lake_mask: Texture2D      # masque des lacs, commun à toutes les tuiles
var _tiles := {}               # Vector3i(niveau, tx, ty) → Tile
var _root: Tile
var _queue: Array[Tile] = []   # demandées, pas encore lancées
var _loading: Array[Tile] = []
var _shown := {}               # Tile → true, affichées à l'image précédente
var _now := 0.0
var _unload_timer := 0.0


func _ready() -> void:
	var index: Dictionary = JSON.parse_string(
		FileAccess.get_file_as_string(TILES_DIR + "tiles.json")
	)
	assert(index != null and index["version"] == 3, "tiles.json absent ou d'une autre version")
	_cells = index["tile_cells"]
	_coast_mask = load(TILES_DIR + index["coast_mask"])
	_lake_mask = load(TILES_DIR + index["lake_mask"])
	_build_tree(index)
	if replaces:
		for mi in replaces.find_children("*", "MeshInstance3D", true, false):
			mi.queue_free()


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("debug_tiles"):
		debug_levels = not debug_levels


func _process(delta: float) -> void:
	_now += delta
	var cam := camera if camera else get_viewport().get_camera_3d()
	if cam == null or _root == null:
		return
	# K : pixels à l'écran pour 1 m vu à 1 m (fov vertical, en degrés)
	var k := get_viewport().get_visible_rect().size.y / (2.0 * tan(deg_to_rad(cam.fov) / 2.0))
	var shown := {}
	_select(_root, cam.global_position, k, shown)
	for tile in _shown:
		if tile not in shown and tile.instance:
			tile.instance.visible = false
	for tile in shown:
		tile.instance.visible = true
	_shown = shown
	_pump_loads(cam.global_position)
	_unload_timer += delta
	if _unload_timer > 1.0:
		_unload_timer = 0.0
		_unload_unused()


# --- Arbre ----------------------------------------------------------------------

func _build_tree(index: Dictionary) -> void:
	var levels: int = index["levels"]
	var leaf_spacing: float = index["leaf_spacing"]
	var origin := Vector2(index["origin"][0], index["origin"][1])
	for key: String in index["tiles"]:
		var parts := key.split("/")
		var tile := Tile.new()
		tile.level = int(parts[0])
		tile.tx = int(parts[1])
		tile.ty = int(parts[2])
		tile.spacing = leaf_spacing * pow(2, levels - 1 - tile.level)
		var size := tile.spacing * _cells
		var min_max: Array = index["tiles"][key]
		var bottom: float = min_max[0] - _skirt_depth(tile.spacing)
		tile.aabb = AABB(
			Vector3(origin.x + tile.tx * size, bottom, origin.y + tile.ty * size),
			Vector3(size, min_max[1] - bottom, size)
		)
		tile.texture_path = TILES_DIR + "L%d/%d_%d.jpg" % [tile.level, tile.tx, tile.ty]
		tile.normal_path = TILES_DIR + "L%d/%d_%d_n.png" % [tile.level, tile.tx, tile.ty]
		_tiles[Vector3i(tile.level, tile.tx, tile.ty)] = tile
	for tile: Tile in _tiles.values():
		if tile.level == 0:
			_root = tile
			continue
		var parent: Tile = _tiles[Vector3i(tile.level - 1, tile.tx / 2, tile.ty / 2)]
		parent.children.append(tile)


## Profondeur des jupes : de quoi couvrir l'écart entre le bord d'une tuile et celui de
## sa voisine d'un niveau plus fin (ordre de grandeur : le relief sur un pas).
func _skirt_depth(spacing: float) -> float:
	return maxf(spacing, 20.0)


# --- Sélection ------------------------------------------------------------------

## Erreur à l'écran du pas de `tile`, en pixels, vu depuis `cam_pos`.
func _screen_error(tile: Tile, cam_pos: Vector3, k: float) -> float:
	var closest := cam_pos.clamp(tile.aabb.position, tile.aabb.end)
	var d := maxf(cam_pos.distance_to(closest), 1.0)
	return tile.spacing * k / d


func _select(tile: Tile, cam_pos: Vector3, k: float, shown: Dictionary) -> void:
	_request(tile)   # les ancêtres de ce qui est affiché restent chargés : repli immédiat
	if not tile.children.is_empty() and _screen_error(tile, cam_pos, k) > pixel_error:
		var all_ready := true
		for child in tile.children:
			_request(child)
			all_ready = all_ready and child.state == State.READY
		# Affichage des enfants si tous sont prêts, ou si le parent ne l'est pas encore
		# (au démarrage ou après un retour rapide : mieux vaut des enfants qu'un trou).
		if all_ready or tile.state != State.READY:
			for child in tile.children:
				_select(child, cam_pos, k, shown)
			return
	if tile.state == State.READY:
		shown[tile] = true


# --- Chargement -----------------------------------------------------------------

func _request(tile: Tile) -> void:
	tile.last_used = _now
	if tile.state == State.NONE:
		tile.state = State.QUEUED
		_queue.append(tile)


func _pump_loads(cam_pos: Vector3) -> void:
	# fin des chargements en cours : maillage construit, albedo et normales lus
	for tile in _loading.duplicate():
		if not WorkerThreadPool.is_task_completed(tile.task_id):
			continue
		if ResourceLoader.load_threaded_get_status(tile.texture_path) \
				== ResourceLoader.THREAD_LOAD_IN_PROGRESS \
			or ResourceLoader.load_threaded_get_status(tile.normal_path) \
				== ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			continue
		WorkerThreadPool.wait_for_task_completion(tile.task_id)
		_loading.erase(tile)
		_finish(
			tile,
			ResourceLoader.load_threaded_get(tile.texture_path) as Texture2D,
			ResourceLoader.load_threaded_get(tile.normal_path) as Texture2D
		)

	# lancement : les plus grossières d'abord, puis les plus proches
	_queue = _queue.filter(func(t: Tile): return _now - t.last_used < 0.5 or _drop(t))
	_queue.sort_custom(func(a: Tile, b: Tile):
		if a.level != b.level:
			return a.level < b.level
		return a.aabb.get_center().distance_squared_to(cam_pos) \
			< b.aabb.get_center().distance_squared_to(cam_pos))
	while _loading.size() < MAX_LOADS and not _queue.is_empty():
		var tile: Tile = _queue.pop_front()
		tile.state = State.LOADING
		ResourceLoader.load_threaded_request(tile.texture_path)
		ResourceLoader.load_threaded_request(tile.normal_path)
		tile.task_id = WorkerThreadPool.add_task(_build_arrays.bind(tile))
		_loading.append(tile)


## Une tuile demandée puis plus utile avant son lancement : retour à NONE.
func _drop(tile: Tile) -> bool:
	tile.state = State.NONE
	return false


## Thread de travail : lit le .rtin (make_tiles.py), calcule sommets, normales, UV et
## jupes (pas d'accès à la scène ici). Sommets en coordonnées locales à la tuile, pour la
## précision du float32.
func _build_arrays(tile: Tile) -> void:
	var path := TILES_DIR + "L%d/%d_%d.rtin" % [tile.level, tile.tx, tile.ty]
	var mesh := FileAccess.get_file_as_bytes(path)
	var nv := mesh.decode_u32(0)
	var nt := mesh.decode_u32(4)
	var np := mesh.decode_u32(8)
	var w := 2 if nv <= 65536 else 4                  # taille d'un indice (u16 ou u32)
	var h_at := 12 + 4 * nv                           # après les sommets (2 × u16 chacun)
	var n_at := h_at + 4 * nv                         # après les altitudes (f32)
	var tri_at := n_at + 2 * nv                       # après les normales (2 × i8)
	var per_at := tri_at + 3 * w * nt
	var h := mesh.slice(h_at, n_at).to_float32_array()
	var sp := tile.spacing
	var verts := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	verts.resize(nv + np)
	normals.resize(nv + np)
	uvs.resize(nv + np)
	for v in nv:
		var i := mesh.decode_u16(12 + 4 * v)
		var j := mesh.decode_u16(14 + 4 * v)
		verts[v] = Vector3(i * sp, h[v], j * sp)
		# L'éclairage vient de la texture de normales (terrain_tile.gdshader) ; celles-ci
		# servent au biais des ombres.
		var nx := mesh.decode_s8(n_at + 2 * v) / 127.0
		var nz := mesh.decode_s8(n_at + 2 * v + 1) / 127.0
		normals[v] = Vector3(nx, sqrt(maxf(1.0 - nx * nx - nz * nz, 0.0)), nz)
		uvs[v] = Vector2(i, j) / _cells
	var indices := _read_indices(mesh, tri_at, 3 * nt, w)
	# jupes : une copie abaissée de chaque sommet du tour, mêmes normale et UV, et deux
	# triangles par arête du tour
	var depth := _skirt_depth(sp)
	var per := _read_indices(mesh, per_at, np, w)
	for k in np:
		var g := per[k]
		verts[nv + k] = verts[g] - Vector3(0, depth, 0)
		normals[nv + k] = normals[g]
		uvs[nv + k] = uvs[g]
	indices.append_array(_skirt_indices(per, nv))
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = verts
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_INDEX] = indices
	tile.arrays = arrays


## `count` indices de `w` octets (2 ou 4) à partir de l'octet `at`.
static func _read_indices(bytes: PackedByteArray, at: int, count: int, w: int) -> PackedInt32Array:
	if w == 4:
		return bytes.slice(at, at + 4 * count).to_int32_array()
	var out := PackedInt32Array()
	out.resize(count)
	for k in count:
		out[k] = bytes.decode_u16(at + 2 * k)
	return out


## Thread principal : maillage, matériau et nœud de la tuile (caché jusqu'à sélection).
func _finish(tile: Tile, albedo: Texture2D, normals: Texture2D) -> void:
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, tile.arrays)
	tile.arrays = []
	tile.material = ShaderMaterial.new()
	tile.material.shader = TILE_SHADER
	tile.material.set_shader_parameter("albedo_tex", albedo)
	tile.material.set_shader_parameter("normal_tex", normals)
	tile.material.set_shader_parameter("coast_mask", _coast_mask)
	tile.material.set_shader_parameter("lake_mask", _lake_mask)
	tile.material.set_shader_parameter("wave_normal", wave_normal)
	# rivage tracé par le shader sous cette hauteur : de loin, les grands triangles
	# côtiers débordent davantage du rivage, et plus haut
	tile.material.set_shader_parameter("coast_cut_height", maxf(8.0, tile.spacing * 0.5))
	_apply_tint(tile)
	tile.instance = MeshInstance3D.new()
	tile.instance.mesh = mesh
	tile.instance.material_override = tile.material
	tile.instance.position = tile.aabb.position * Vector3(1, 0, 1)
	tile.instance.visible = false
	add_child(tile.instance)
	tile.state = State.READY


func _apply_tint(tile: Tile) -> void:
	var c := LEVEL_COLORS[tile.level % LEVEL_COLORS.size()] if debug_levels else Color.WHITE
	tile.material.set_shader_parameter("tint", Vector3(c.r, c.g, c.b))


func _unload_unused() -> void:
	for tile: Tile in _tiles.values():
		if tile.state == State.READY and _now - tile.last_used > UNLOAD_DELAY:
			tile.instance.queue_free()
			tile.instance = null
			tile.material = null
			tile.state = State.NONE


# --- Jupes ----------------------------------------------------------------------

## Triangles des jupes : per = sommets du tour (sens horaire vu de dessus), leurs copies
## abaissées sont numérotées first_skirt + k. Godot dessine les faces dont les sommets
## tournent dans le sens horaire vu de la caméra.
static func _skirt_indices(per: PackedInt32Array, first_skirt: int) -> PackedInt32Array:
	var idx := PackedInt32Array()
	var m := per.size()
	for k in m:
		var p0 := per[k]
		var p1 := per[(k + 1) % m]
		var s0 := first_skirt + k
		var s1 := first_skirt + (k + 1) % m
		# vu de l'extérieur : p1 en haut à gauche, p0 en haut à droite, s0, s1 en dessous
		idx.append_array([p1, p0, s0, p1, s0, s1])
	return idx
