// Ombres des nuages : même couche, rendue seulement dans la shadow map du soleil
// (MeshInstance3D en cast_shadow = Shadows Only). Une shadow map ne connaît pas la
// transparence : un seuil alpha (alpha scissor) dit où il y a nuage ou pas ; le
// filtrage des ombres de Godot adoucit le bord.
shader_type spatial;
render_mode unshaded, cull_disabled;

#include "res://shaders/clouds.gdshaderinc"

uniform float shadow_threshold : hint_range(0.0, 1.0) = 0.45;

void fragment() {
	ALBEDO = vec3(0.0);
	ALPHA = cloud_density(world_pos.xz);
	ALPHA_SCISSOR_THRESHOLD = shadow_threshold;
}
