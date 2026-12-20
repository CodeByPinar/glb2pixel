extends Node2D
## Pastel checker floor for the glb2pixel demo scene.

## true: 2:1 diamond tiles for isometric characters. false: square tiles.
@export var isometric: bool = true
@export var tile: Vector2 = Vector2(32, 16)
@export var color_a: Color = Color("a8dcae")
@export var color_b: Color = Color("9bd3a3")
@export var backdrop: Color = Color("8cc79a")
@export var area: Vector2 = Vector2(320, 180)


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, area), backdrop)
	if isometric:
		var half := tile * 0.5
		for gy in range(-24, 24):
			for gx in range(-24, 24):
				var centre := Vector2((gx - gy) * half.x, (gx + gy) * half.y) + area * 0.5
				if centre.x < -tile.x or centre.x > area.x + tile.x or centre.y < -tile.y or centre.y > area.y + tile.y:
					continue
				var points := PackedVector2Array([
					centre + Vector2(0, -half.y), centre + Vector2(half.x, 0),
					centre + Vector2(0, half.y), centre + Vector2(-half.x, 0),
				])
				draw_colored_polygon(points, color_a if posmod(gx + gy, 2) == 0 else color_b)
	else:
		var side := tile.x
		for gy in range(int(area.y / side) + 1):
			for gx in range(int(area.x / side) + 1):
				draw_rect(Rect2(gx * side, gy * side, side, side), color_a if (gx + gy) % 2 == 0 else color_b)
