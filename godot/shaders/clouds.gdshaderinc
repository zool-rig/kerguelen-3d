// Nuages : densité commune à la couche visible (clouds.gdshader) et à son ombre
// (cloud_shadows.gdshader). Réglages communs posés par scripts/clouds.gd.

// Bruit répétable (NoiseTexture2D seamless), lu à deux échelles.
uniform sampler2D cloud_noise : filter_linear_mipmap, repeat_enable;
// Trois échelles, de tailles sans rapport simple (pas de motif commun) :
uniform float weather_size = 170000.0; // m : zones nuageuses et zones claires
uniform float cloud_size = 41000.0;    // m : les masses de nuages
uniform float detail_size = 9300.0;    // m : déchiquetage des bords
uniform vec2 wind = vec2(9.0, 1.5);    // m/s (est, sud) : vent d'ouest
// Seuils sur le bruit, calculés par clouds.gd depuis la couverture voulue.
uniform float threshold = 0.55;        // en dessous : ciel clair
uniform float softness = 0.12;         // largeur du bord flou

varying vec3 world_pos;

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

// Densité 0 (ciel clair) → 1 (cœur du nuage) au point (x, z).
// Les détails dérivent un peu plus vite : les bords « bouillonnent ».
float cloud_density(vec2 xz) {
	vec2 drift = wind * TIME;
	float weather = texture(cloud_noise, (xz - 0.7 * drift) / weather_size + vec2(0.52, 0.13)).r;
	float big = texture(cloud_noise, (xz - drift) / cloud_size).r;
	float detail = texture(cloud_noise, (xz - 1.3 * drift) / detail_size + vec2(0.37, 0.71)).r;
	float n = 0.45 * weather + 0.4 * big + 0.15 * detail;
	return smoothstep(threshold, threshold + softness, n);
}
