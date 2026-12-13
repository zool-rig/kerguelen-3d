// Mer : couleur selon la distance à la côte (étape 1).
// Donnée : assets/terrain/kerguelen_sea_dist.png (scripts/sea_to_godot.py), sur
// l'emprise exacte du terrain, 0 sur terre, encodée en racine carrée.
shader_type spatial;

// La donnée : pas de source_color (ce n'est pas une couleur, pas de décodage sRGB).
// repeat_disable : pas de répétition ; l'extérieur de l'emprise est traité à la main.
uniform sampler2D sea_dist : filter_linear_mipmap, repeat_disable;
// Couleurs (source_color : sélecteur de couleur dans l'inspecteur, saisie en sRGB).
uniform vec3 shore_color : source_color = vec3(0.10, 0.22, 0.22);  // vert-bleu froid
uniform vec3 deep_color : source_color = vec3(0.07, 0.12, 0.17);   // bleu ardoise
uniform float shore_width = 2500.0;   // m : largeur de la transition bord → large
uniform float roughness : hint_range(0.0, 1.0) = 0.15;
uniform bool debug_distance = false;  // affiche d / D_MAX en niveaux de gris

// Emprise de la texture (-te du pipeline), en coordonnées Godot : X est, Z sud.
const vec2 EXTENT_MIN = vec2(-90000.0, -110000.0);   // (X ouest, Z nord)
const vec2 EXTENT_SIZE = vec2(180000.0, 195000.0);
const float D_MAX = 10000.0;   // m, voir sea_to_godot.py

// Position monde du pixel : calculée par sommet, interpolée par pixel (plan plat).
varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

// Distance à la côte en mètres au point (x, z) ; D_MAX au large et hors emprise.
float shore_distance(vec2 xz) {
	vec2 uv = (xz - EXTENT_MIN) / EXTENT_SIZE;   // u vers l'est, v vers le sud
	if (any(lessThan(uv, vec2(0.0))) || any(greaterThan(uv, vec2(1.0)))) {
		return D_MAX;
	}
	float v = texture(sea_dist, uv).r;
	return D_MAX * v * v;   // décodage de v = sqrt(d / D_MAX)
}

void fragment() {
	float d = shore_distance(world_pos.xz);
	vec3 color = mix(shore_color, deep_color, smoothstep(0.0, shore_width, d));
	ALBEDO = debug_distance ? vec3(d / D_MAX) : color;
	ROUGHNESS = roughness;
	METALLIC = 0.0;
}
