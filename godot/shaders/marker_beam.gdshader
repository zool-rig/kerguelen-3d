// Colonne de lumière du marqueur : translucide, fondu vers le haut, bords lumineux,
// anneaux qui montent et légère pulsation.
// Le maillage est un CylinderMesh centré sur son origine, de hauteur `height`.
shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, fog_disabled;

instance uniform vec4 color : source_color = vec4(1.0, 0.75, 0.2, 1.0);
uniform float height = 3000.0;          // m, = hauteur du CylinderMesh
uniform float intensity = 1.3;
uniform float whiten = 0.5;           // éclaircit la couleur (les couleurs sombres se voient mal)
uniform float rim_power = 2.0;
uniform float band_spacing = 250.0;     // m entre deux anneaux
uniform float band_speed = 0.5;         // anneaux par seconde
uniform float pulse_speed = 2.5;        // rad/s

varying float h;                        // hauteur depuis la base, en m

void vertex() {
	h = VERTEX.y + 0.5 * height;
}

void fragment() {
	float t = clamp(h / height, 0.0, 1.0);
	float fade = pow(1.0 - t, 1.5);
	float rim = pow(1.0 - abs(dot(NORMAL, VIEW)), rim_power);
	float band = smoothstep(0.75, 1.0, fract(h / band_spacing - TIME * band_speed));
	float pulse = 0.8 + 0.2 * sin(TIME * pulse_speed);

	ALBEDO = mix(color.rgb, vec3(1.0), whiten + 0.4 * band);
	ALPHA = clamp(intensity * fade * pulse * (0.45 + 0.55 * rim + 0.5 * band), 0.0, 1.0);
}
