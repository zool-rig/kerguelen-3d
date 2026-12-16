class_name CameraUtils
## Fonctions communes aux caméras (vol, marche, 4×4).


## Altitude minimale en `pos` : `margin` mètres au-dessus du sol, ou de la mer (0) là où
## le MNT est plus bas. Seuls x et z de `pos` comptent.
static func min_altitude(terrain: Terrain, pos: Vector3, margin: float) -> float:
	return maxf(terrain.ground_height(pos.x, pos.z), 0.0) + margin
