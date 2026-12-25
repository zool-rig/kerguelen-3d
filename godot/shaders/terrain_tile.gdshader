// Matériau d'une tuile du terrain (terrain_tiles.gd, make_tiles.py).
//
// L'éclairage ne vient pas des normales des sommets mais de la texture de normales de la
// tuile, en espace monde : le détail du relief ne dépend pas du pas du maillage (une tuile
// de 960 m de pas a des normales à 480 m, moyennes de celles à 30 m), et il n'y a pas
// d'espace tangent à construire. La tuile n'est que translatée : espace monde = espace
// objet, il suffit de passer la normale dans l'espace vue.
//
// Trait de côte : la mer des tuiles est à -20 m, chaque triangle côtier coupe le plan
// d'eau près de son sommet de terre, en escalier de 30 m. Le rivage est donc tracé ici :
// sous coast_cut_height, on élimine les pixels que le masque lissé (coast_mask.png,
// make_tiles.py) met en mer ; sea.gdshader élimine la mer là où il met de la terre.
// Le seuil de hauteur évite de trouer les falaises ; s'il ouvre quand même une fente au
// pied d'une paroi, cull_disabled y montre l'envers de la paroi plutôt que le ciel.
//
// Lacs : lake_mask.png (make_tiles.py, lacs 30 m du MNT ∪ OSM). Rugosité de l'eau, comme
// le matériau USD, et normale de l'eau : verticale, plus des rides (deux couches de la
// texture de vagues de la mer, plus petites et plus lentes, qui glissent dans deux
// directions). Les rides s'effacent avec la distance : au loin, le lac redevient un miroir
// du ciel, et la texture ne scintille pas. Le masque est resserré par un smoothstep : de
// près, la rive suit sa ligne 0,5 au lieu d'un dégradé de 30 m.
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
// R = (nx + 1) / 2, G = (nz + 1) / 2 ; ny reconstruit (RGTC ne garde que R et G)
uniform sampler2D normal_tex : filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tint = vec3(1.0);       // F4 : couleur du niveau de la tuile
uniform float roughness = 0.9;
uniform float water_roughness = 0.05;
uniform sampler2D lake_mask : filter_linear_mipmap, repeat_disable;
uniform sampler2D wave_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float ripple_size_a = 37.0;     // m couverts par une répétition de la texture
uniform float ripple_size_b = 11.0;     // sans rapport simple avec a : pas de motif commun
uniform vec2 ripple_dir_a = vec2(1.0, 0.3);   // (est, sud) : vent d'ouest
uniform vec2 ripple_dir_b = vec2(0.7, -0.7);
uniform float ripple_speed_a = 1.2;     // m/s
uniform float ripple_speed_b = 0.6;
uniform float ripple_strength = 0.35;   // pente des rides (1 : celle de la texture)
uniform float ripple_fade_start = 300.0;   // m
uniform float ripple_fade_end = 6000.0;    // m
uniform sampler2D coast_mask : filter_linear_mipmap, repeat_disable;
uniform float coast_cut_height = 8.0;   // m : au-dessus, jamais éliminé (par tuile)

// Emprise du masque (-te du pipeline), en coordonnées Godot : X est, Z sud.
const vec2 EXTENT_MIN = vec2(-90000.0, -110000.0);
const vec2 EXTENT_SIZE = vec2(180000.0, 195000.0);

varying vec3 world_pos;

// Pente (est, sud) d'une couche de rides qui glisse à `speed` m/s dans la direction `dir`.
vec2 ripple(vec2 xz, float size, vec2 dir, float speed) {
	vec2 uv = xz / size + normalize(dir) * (speed / size) * TIME;
	return texture(wave_normal, uv).xy * 2.0 - 1.0;
}

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 extent_uv = (world_pos.xz - EXTENT_MIN) / EXTENT_SIZE;
	// Masque lu pour tous les pixels, avant le test de hauteur : une lecture dans une
	// branche (le && n'évalue pas la suite) fausse les dérivées des blocs de 2 × 2 pixels
	// à cheval sur coast_cut_height, d'où une mipmap grossière, sous 0,5, et une ligne de
	// pointillés éliminés le long de cette courbe de niveau.
	float coast = texture(coast_mask, extent_uv).r;
	if (world_pos.y < coast_cut_height && coast < 0.5) {
		discard;
	}
	float lake = smoothstep(0.35, 0.65, texture(lake_mask, extent_uv).r);
	ALBEDO = texture(albedo_tex, UV).rgb * tint;
	vec2 nxz = texture(normal_tex, UV).rg * 2.0 - 1.0;
	vec3 n = vec3(nxz.x, sqrt(max(1.0 - dot(nxz, nxz), 0.0)), nxz.y);
	if (lake > 0.0) {
		float fade = 1.0 - smoothstep(ripple_fade_start, ripple_fade_end,
			length(world_pos - CAMERA_POSITION_WORLD));
		vec2 slope = ripple(world_pos.xz, ripple_size_a, ripple_dir_a, ripple_speed_a)
			+ ripple(world_pos.xz, ripple_size_b, ripple_dir_b, ripple_speed_b);
		vec3 water = normalize(vec3(slope.x, 1.0 / (ripple_strength * fade + 1e-4), slope.y));
		n = normalize(mix(n, water, lake));
	}
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ROUGHNESS = mix(roughness, water_roughness, lake);
}
