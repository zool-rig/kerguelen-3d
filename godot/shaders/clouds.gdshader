// Nuages : couche transparente horizontale (stratocumulus), éclairage simulé.
// Non éclairée par Godot (unshaded) : sur un plan, l'éclairage serait uniforme. On
// calcule à la place un relief à partir de la densité. Le brouillard s'applique quand même.
shader_type spatial;
render_mode unshaded, cull_disabled, depth_draw_never, shadows_disabled;

#include "res://shaders/clouds.gdshaderinc"

// Direction vers le soleil (axe +Z du nœud Sun de main.tscn, à recopier s'il bouge).
uniform vec3 sun_direction = vec3(-0.641, 0.423, -0.641);
uniform vec3 lit_color : source_color = vec3(1.0, 0.99, 0.96);
uniform vec3 shade_color : source_color = vec3(0.52, 0.56, 0.62);
uniform float brightness = 1.3;        // compense le tonemapping (non éclairé = brut)
uniform float relief_offset = 500.0;   // m : distance du second échantillon vers le soleil
uniform float relief_strength = 2.5;
uniform float max_alpha : hint_range(0.0, 1.0) = 0.92;
// Fondus : quand la caméra traverse la couche, et au loin (bord du plan, horizon).
uniform float near_fade = 250.0;       // m d'écart vertical caméra ↔ couche
uniform float far_fade_start = 60000.0;
uniform float far_fade_end = 140000.0;   // < demi-côté du plan (150 km)

void fragment() {
	float dens = cloud_density(world_pos.xz);

	// Relief : si la densité augmente vers le soleil, ce point est du côté ombragé
	// d'une masse plus épaisse ; si elle diminue, c'est un bord tourné vers le soleil.
	vec2 to_sun = normalize(sun_direction.xz);
	float dens_sun = cloud_density(world_pos.xz + to_sun * relief_offset);
	float light = clamp(0.75 + (dens - dens_sun) * relief_strength, 0.0, 1.0);
	// Vu de dessous, la lumière traverse le nuage : plus il est épais, plus il est gris.
	if (CAMERA_POSITION_WORLD.y < world_pos.y) {
		light *= mix(0.9, 0.35, dens);
	}
	ALBEDO = brightness * mix(shade_color, lit_color, light);

	float dy = abs(CAMERA_POSITION_WORLD.y - world_pos.y);
	float dist = length(world_pos.xz - CAMERA_POSITION_WORLD.xz);
	ALPHA = max_alpha * dens
		* smoothstep(0.0, near_fade, dy)
		* (1.0 - smoothstep(far_fade_start, far_fade_end, dist));
}
