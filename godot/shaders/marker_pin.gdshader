// Pointe du marqueur : éclairée par le soleil, plus une émission qui pulse
// (lisible à l'ombre) et un liseré clair sur les bords.
shader_type spatial;

instance uniform vec4 color : source_color = vec4(1.0, 0.75, 0.2, 1.0);
uniform float glow = 0.4;
uniform float rim_power = 3.0;
uniform float rim_strength = 0.3;
uniform float pulse_speed = 3.0;        // rad/s

void fragment() {
	float pulse = 0.5 + 0.5 * sin(TIME * pulse_speed);
	float rim = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), rim_power);

	ALBEDO = color.rgb;
	ROUGHNESS = 0.4;
	EMISSION = color.rgb * glow * (0.6 + 0.4 * pulse) + vec3(rim * rim_strength);
}
