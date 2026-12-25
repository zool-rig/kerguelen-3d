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
// le matériau USD, et normale verticale : le lac reflète le ciel et le soleil. Le masque
// est resserré par un smoothstep : de près, la rive suit sa ligne 0,5 au lieu d'un dégradé
// de 30 m.
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
// R = (nx + 1) / 2, G = (nz + 1) / 2 ; ny reconstruit (RGTC ne garde que R et G)
uniform sampler2D normal_tex : filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tint = vec3(1.0);       // F4 : couleur du niveau de la tuile
uniform float roughness = 0.9;
uniform float water_roughness = 0.05;
uniform sampler2D lake_mask : filter_linear_mipmap, repeat_disable;
uniform sampler2D coast_mask : filter_linear_mipmap, repeat_disable;
uniform float coast_cut_height = 8.0;   // m : au-dessus, jamais éliminé (par tuile)

// Emprise du masque (-te du pipeline), en coordonnées Godot : X est, Z sud.
const vec2 EXTENT_MIN = vec2(-90000.0, -110000.0);
const vec2 EXTENT_SIZE = vec2(180000.0, 195000.0);

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	vec2 extent_uv = (world_pos.xz - EXTENT_MIN) / EXTENT_SIZE;
	if (world_pos.y < coast_cut_height && texture(coast_mask, extent_uv).r < 0.5) {
		discard;
	}
	float lake = smoothstep(0.35, 0.65, texture(lake_mask, extent_uv).r);
	ALBEDO = texture(albedo_tex, UV).rgb * tint;
	vec2 nxz = texture(normal_tex, UV).rg * 2.0 - 1.0;
	vec3 n = vec3(nxz.x, sqrt(max(1.0 - dot(nxz, nxz), 0.0)), nxz.y);
	n = normalize(mix(n, vec3(0.0, 1.0, 0.0), lake));
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ROUGHNESS = mix(roughness, water_roughness, lake);
}
