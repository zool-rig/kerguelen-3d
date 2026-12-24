// Matériau d'une tuile du terrain (terrain_tiles.gd, make_tiles.py).
//
// L'éclairage ne vient pas des normales des sommets mais de la texture de normales de la
// tuile, en espace monde : le détail du relief ne dépend pas du pas du maillage (une tuile
// de 960 m de pas a des normales à 480 m, moyennes de celles à 30 m), et il n'y a pas
// d'espace tangent à construire. La tuile n'est que translatée : espace monde = espace
// objet, il suffit de passer la normale dans l'espace vue.
shader_type spatial;

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
// R = (nx + 1) / 2, G = (nz + 1) / 2 ; ny reconstruit (RGTC ne garde que R et G)
uniform sampler2D normal_tex : filter_linear_mipmap_anisotropic, repeat_disable;
uniform vec3 tint = vec3(1.0);       // F4 : couleur du niveau de la tuile
uniform float roughness = 0.9;

void fragment() {
	ALBEDO = texture(albedo_tex, UV).rgb * tint;
	vec2 nxz = texture(normal_tex, UV).rg * 2.0 - 1.0;
	vec3 n = vec3(nxz.x, sqrt(max(1.0 - dot(nxz, nxz), 0.0)), nxz.y);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ROUGHNESS = roughness;
}
