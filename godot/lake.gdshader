shader_type canvas_item;
// Stepped pixel water for towns written by build_town.py.
// The sprite's texture is the water mask: red 1.0 = open water, about 0.5 = ice, 0 = land.
// Open water gets short drifting wavelets, ice an occasional glint. Everything moves in
// whole pixels a few times per second, so it stays pixel art.

uniform float fps = 5.0;

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

void fragment() {
	float kind = texture(TEXTURE, UV).r;
	vec2 px = floor(UV / TEXTURE_PIXEL_SIZE);
	float step_time = floor(TIME * fps);
	vec4 color = vec4(0.0);
	if (kind > 0.75) {
		float row = floor(px.y / 3.0);
		float drift = mod(row, 2.0) < 1.0 ? 1.0 : -1.0;
		float x = px.x + row * 7.0 + step_time * drift;
		float cell = floor(x / 11.0);
		float inside = mod(x, 11.0);
		float len = 3.0 + floor(3.0 * hash(vec2(row, cell)));
		float on = step(0.72, hash(vec2(cell, row))) * step(inside, len) * step(mod(px.y, 3.0), 0.5);
		color = vec4(0.84, 0.95, 1.0, 0.6 * on);
	} else if (kind > 0.25) {
		float glint = step(0.9982, hash(px + vec2(0.0, floor(TIME * 1.5))));
		color = vec4(1.0, 1.0, 1.0, 0.85 * glint);
	}
	COLOR = color;
}
