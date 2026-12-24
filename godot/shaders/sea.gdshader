// Mer : couleur selon la distance à la côte, vagues, écume au rivage.
// Donnée : assets/terrain/kerguelen_sea_dist.png (scripts/sea_to_godot.py), sur
// l'emprise exacte du terrain, 0 sur terre, encodée en racine carrée.
// Textures de bruit : NoiseTexture2D générées par Godot (sub_resources de main.tscn).
shader_type spatial;

// --- Couleur selon la distance à la côte ---
// La donnée : pas de source_color (ce n'est pas une couleur, pas de décodage sRGB).
// repeat_disable : pas de répétition ; l'extérieur de l'emprise est traité à la main.
uniform sampler2D sea_dist : filter_linear_mipmap, repeat_disable;
// Couleurs (source_color : sélecteur de couleur dans l'inspecteur, saisie en sRGB).
uniform vec3 shore_color : source_color = vec3(0.10, 0.22, 0.22);  // vert-bleu froid
uniform vec3 deep_color : source_color = vec3(0.07, 0.12, 0.17);   // bleu ardoise
uniform float shore_width = 2500.0;   // m : largeur de la transition bord → large
uniform float roughness : hint_range(0.0, 1.0) = 0.08;
// Réflectance à incidence normale : 0,25 → F0 = 0,08 × 0,25 = 2 % (eau). Le BRDF de
// Godot applique Fresnel (Schlick) : la mer reflète de plus en plus le ciel en vue rasante.
uniform float specular : hint_range(0.0, 1.0) = 0.25;
uniform bool debug_distance = false;  // affiche d / D_MAX en niveaux de gris
// Masque terre / mer lissé (make_tiles.py) : la mer est éliminée là où il met de la terre,
// le terrain (terrain_tile.gdshader) là où il met de la mer, près du niveau de l'eau. Le
// rivage suit ainsi une courbe lisse, pas l'escalier des cellules de 30 m des tuiles.
uniform sampler2D coast_mask : filter_linear_mipmap, repeat_disable;

// --- Vagues : une normal map de bruit (répétable), lue deux fois ---
// Deux couches de tailles, directions et vitesses différentes : leur somme ne se répète
// pas visiblement. Le vent dominant vient de l'ouest : elles défilent vers l'est (+X).
// anisotropic : en vue rasante, la texture reste nette dans l'axe de la vue au lieu
// d'être floutée (ou de scintiller) par un mipmap choisi pour l'axe le plus écrasé.
uniform sampler2D wave_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform float wave_size_a = 220.0;   // m couverts par une répétition de la texture
uniform float wave_size_b = 61.0;    // nombres sans rapport simple : pas de motif commun
uniform vec2 wave_dir_a = vec2(1.0, 0.25);   // (est, sud)
uniform vec2 wave_dir_b = vec2(0.8, -0.6);
uniform float wave_speed_a = 4.0;    // m/s
uniform float wave_speed_b = 1.8;
uniform float wave_strength : hint_range(0.0, 2.0) = 0.6;
// Au loin, les vagues font du moiré et les mipmaps les aplanissent de toute façon :
// on les estompe entre ces deux distances à la caméra.
uniform float wave_fade_start = 1500.0;   // m
uniform float wave_fade_end = 25000.0;    // m

// --- Écume au rivage ---
// Une seule texture de bruit (répétable, 256 px), lue trois fois pour que la répétition
// ne se voie pas : deux couches de détail à des échelles sans rapport simple, tournées
// l'une par rapport à l'autre et dérivant différemment, et une couche « macro » à grande
// échelle qui déforme leurs coordonnées (domain warping), module la densité d'écume le
// long de la côte et décale l'arrivée des vagues d'un endroit à l'autre.
uniform sampler2D foam_noise : filter_linear_mipmap, repeat_enable;
uniform vec3 foam_color : source_color = vec3(0.85, 0.88, 0.88);
// Décroissance exponentielle : d = foam_width → 37 % de la couverture du bord.
uniform float foam_width = 45.0;     // m
uniform float foam_coverage : hint_range(0.0, 1.0) = 0.85;   // part couverte au bord
uniform float foam_size = 50.0;      // m couverts par une répétition du bruit (détail)
uniform float foam_macro_size = 900.0;   // m : échelle des variations le long de la côte
uniform float foam_warp = 0.35;      // déformation des coordonnées, en répétitions du détail
// 0 : densité uniforme le long de la côte ; 1 : de la mer calme à la côte couverte
uniform float foam_patchiness : hint_range(0.0, 1.0) = 0.6;
uniform float surge_period = 7.0;    // s entre deux vagues qui arrivent au rivage
uniform float surge_length = 60.0;   // m entre deux fronts de vague
// Ressac : un trait d'écume continu au contact de la côte, à la place d'un bord net.
uniform float swash_width = 8.0;     // m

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

// Rotation d'un angle a (radians) : les couches de bruit ne partagent pas les axes de
// répétition de la texture.
vec2 rot(vec2 p, float a) {
	float c = cos(a);
	float s = sin(a);
	return vec2(c * p.x - s * p.y, s * p.x + c * p.y);
}

// Une couche de vagues : normale dans [-1, 1]³ (espace tangent, z vers le haut).
// uv = position / taille + défilement ; vitesse / taille = répétitions par seconde.
vec3 wave_layer(vec2 xz, float size, vec2 dir, float speed) {
	vec2 uv = xz / size + normalize(dir) * (speed / size) * TIME;
	return texture(wave_normal, uv).rgb * 2.0 - 1.0;
}

void fragment() {
	vec2 extent_uv = (world_pos.xz - EXTENT_MIN) / EXTENT_SIZE;
	bool inside = all(greaterThanEqual(extent_uv, vec2(0.0)))
		&& all(lessThanEqual(extent_uv, vec2(1.0)));
	float mask = texture(coast_mask, extent_uv).r;
	float d = shore_distance(world_pos.xz);
	// Seulement près de la côte des pixels (sea_dist < 60 m) : ailleurs, le masque n'a rien
	// à dire, et ses mipmaps lus au bord de l'emprise éliminaient la mer en deux traits fins.
	bool near_coast = inside && d < 60.0;
	if (near_coast && mask > 0.5) {
		discard;
	}
	// sea_dist mesure la distance à la côte en escalier des pixels ; le rivage affiché est
	// celui du masque lissé (0,5). Près de lui, on estime la distance par le masque : un
	// bord flouté par une gaussienne d'un pixel descend d'environ 0,4 par pixel de 30 m,
	// soit (0,5 - masque) × 75 m. Le ressac colle ainsi au rivage affiché.
	if (near_coast && mask > 0.02) {
		d = min(d, (0.5 - mask) * 75.0);
	}
	float cam_dist = length(world_pos - CAMERA_POSITION_WORLD);

	// Couleur de l'eau
	vec3 color = mix(shore_color, deep_color, smoothstep(0.0, shore_width, d));

	// Vagues : somme « whiteout » des deux normales (pentes xy additionnées, z multiplié),
	// puis retour à l'encodage [0, 1] attendu par NORMAL_MAP.
	vec3 na = wave_layer(world_pos.xz, wave_size_a, wave_dir_a, wave_speed_a);
	vec3 nb = wave_layer(world_pos.xz, wave_size_b, wave_dir_b, wave_speed_b);
	vec3 n = normalize(vec3(na.xy + nb.xy, na.z * nb.z));
	float wave_fade = 1.0 - smoothstep(wave_fade_start, wave_fade_end, cam_dist);
	NORMAL_MAP = n * 0.5 + 0.5;
	NORMAL_MAP_DEPTH = wave_strength * wave_fade;

	// Écume : un seuil sur le bruit. La part de bruit au-dessus du seuil (la couverture)
	// décroît en exponentielle avec la distance à la côte, varie le long de la côte
	// (macro) et respire au passage de fronts de vague qui marchent vers la côte.
	vec2 p = world_pos.xz;
	// macro : deux lectures décalées → un vecteur de déformation, et une densité
	vec2 macro = vec2(
		texture(foam_noise, rot(p, 0.9) / foam_macro_size).r,
		texture(foam_noise, rot(p, 2.3) / foam_macro_size + vec2(0.37, 0.71)).r
	) * 2.0 - 1.0;
	float patch = smoothstep(-0.6, 0.6, macro.x + 0.5 * macro.y);   // 0 calme → 1 agité
	float density = mix(1.0, 0.4 + 0.6 * patch, foam_patchiness);

	// vagues : le front avance vers la côte, avec un retard qui varie le long de la côte
	float phase = TIME / surge_period + d / surge_length + 1.5 * macro.y;
	float surge = 0.5 + 0.5 * sin(TAU * phase);
	float near = exp(-d / foam_width);
	near *= 1.0 - smoothstep(3.0 * foam_width, 5.0 * foam_width, d);   // queue coupée
	float coverage = foam_coverage * near * density * (0.55 + 0.45 * surge);
	// ressac : forte couverture au contact de la côte (pas totale : le bruit y perce des
	// trous, sinon c'est un contour uniforme), sur une largeur qui varie le long de la côte
	float swash = swash_width * (0.5 + patch);
	coverage = max(coverage, 0.8 * (1.0 - smoothstep(0.3 * swash, swash, d)));

	// détail : deux couches tournées, d'échelles 1 et 0,43, coordonnées déformées
	vec2 warp = macro * foam_warp;
	float n1 = texture(foam_noise, rot(p, 0.35) / foam_size + warp
		+ vec2(0.010, 0.004) * TIME).r;
	float n2 = texture(foam_noise, rot(p, -1.1) / (0.43 * foam_size) - 1.7 * warp
		+ vec2(-0.006, 0.011) * TIME).r;
	// La moyenne de deux bruits indépendants resserre les valeurs autour de 0,5 (écart
	// type × ~0,73) : on rétablit le contraste d'un bruit seul, sinon le seuil n'est
	// presque plus dépassé et l'écume maigrit.
	float noise = clamp(0.5 + 1.37 * (0.62 * n1 + 0.38 * n2 - 0.5), 0.0, 1.0);
	float threshold = 1.0 - coverage;                            // 1 : pas d'écume
	// Antialiasing : fwidth = variation du bruit d'un pixel d'écran au voisin. Vu de loin,
	// la transition s'élargit d'autant : l'écume devient un voile de densité moyenne au
	// lieu d'un grésillement de points blancs.
	float aa = fwidth(noise);
	float foam = smoothstep(threshold - aa, threshold + 0.1 + aa, noise) * step(0.001, coverage);

	ALBEDO = debug_distance ? vec3(d / D_MAX) : mix(color, foam_color, foam);
	ROUGHNESS = mix(roughness, 0.9, foam);
	NORMAL_MAP_DEPTH *= 1.0 - 0.7 * foam;   // l'écume aplanit les vagues
	SPECULAR = specular;
	METALLIC = 0.0;
}
