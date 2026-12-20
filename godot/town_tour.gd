extends SceneTree
## A camera tour over the towns, for scripts/record_tour.py.
## Run with Godot's movie writer and a fixed frame rate: every frame is one step of
## the timeline in res://tour.json, so the film comes out the same on any machine.
##
## tour.json: {"fps": 30, "total": seconds, "size": [w, h], "shots": [{
##     "town": id, "scene": "res://...", "start": s, "end": s,
##     "from": [x, y, zoom], "to": [x, y, zoom],          camera, in scene pixels
##     "night": bool, "jump": bool,                        jump = no gradual change of light
##     "title": "", "sub": "", "fade_in": s, "fade_out": s}]}

var _plan: Dictionary
var _shots: Array
var _scenes := {}
var _town: Node2D
var _town_id := ""
var _cam: Camera2D
var _title: Label
var _sub: Label
var _fade: ColorRect
var _frame := 0
var _shot := -1
var _sharp := true


func _initialize() -> void:
	_plan = JSON.parse_string(FileAccess.get_file_as_string("res://tour.json"))
	_shots = _plan["shots"]
	var size := Vector2(_plan["size"][0], _plan["size"][1])
	RenderingServer.set_default_clear_color(Color(0.87, 0.91, 0.97))
	var layer := CanvasLayer.new()
	layer.layer = 20
	root.add_child(layer)
	_title = _label(layer, int(size.y * 0.085), size, 0.74)
	_sub = _label(layer, int(size.y * 0.04), size, 0.86)
	_fade = ColorRect.new()
	_fade.color = Color(0.02, 0.03, 0.07, 1.0)
	_fade.size = size
	layer.add_child(_fade)
	for shot in _shots:
		if not _scenes.has(shot["town"]):
			_scenes[shot["town"]] = _prepare(load(shot["scene"]).instantiate(), size)
	_apply(0.0)


func _label(layer: CanvasLayer, font_size: int, size: Vector2, at: float) -> Label:
	var label := Label.new()
	var look := LabelSettings.new()
	look.font_size = font_size
	look.font_color = Color(1, 1, 1)
	look.outline_size = maxi(font_size / 5, 4)
	look.outline_color = Color(0.09, 0.12, 0.27)
	look.shadow_size = maxi(font_size / 10, 2)
	look.shadow_color = Color(0, 0, 0, 0.45)
	look.shadow_offset = Vector2(0, font_size / 12.0)
	label.label_settings = look
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.position = Vector2(0, size.y * at)
	label.size = Vector2(size.x, font_size * 1.4)
	label.modulate.a = 0.0
	layer.add_child(label)
	return label


func _prepare(town: Node2D, size: Vector2) -> Node2D:
	# The scene's snow is laid out for the game's 640 x 360 view: spread it over the film frame.
	var k := size.x / 640.0
	var snow: CPUParticles2D = town.get_node("Weather/Snow")
	snow.position = Vector2(size.x * 0.5, -6.0 * k)
	snow.emission_rect_extents = Vector2(size.x * 0.66, 6.0)
	snow.amount = 420
	snow.initial_velocity_min *= k
	snow.initial_velocity_max *= k
	snow.scale_amount_min = k
	snow.scale_amount_max = 2.0 * k
	# The tour has its own camera; the player's would win, since it enters the tree first.
	town.get_node("Player/Camera").free()
	var cam := Camera2D.new()
	cam.name = "TourCamera"
	town.add_child(cam)
	return town


func _enter(shot: Dictionary) -> void:
	if shot["town"] != _town_id:
		if _town:
			root.remove_child(_town)
		_town_id = shot["town"]
		_town = _scenes[_town_id]
		_town.set("night", shot["night"])
		root.add_child(_town)
		_cam = _town.get_node("TourCamera")
		_sharp = true
	_town.set("night", shot["night"])
	if shot.get("jump", false):
		_town.set("night_amount", 1.0 if shot["night"] else 0.0)
	_title.text = shot.get("title", "")
	_sub.text = shot.get("sub", "")


func _filter(node: Node, sharp: bool) -> void:
	# Pixel art is drawn sharp up close, smoothed when the camera pulls back and shrinks it.
	if node is CanvasItem and not node is Control:
		(node as CanvasItem).texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST if sharp else CanvasItem.TEXTURE_FILTER_LINEAR
	for child in node.get_children():
		if not child is CanvasLayer:
			_filter(child, sharp)


func _apply(t: float) -> bool:
	if t >= float(_plan["total"]):
		for town in _scenes.values():
			if not town.is_inside_tree():
				town.free()
		return true
	var index := _shot
	while index + 1 < _shots.size() and t >= float(_shots[index + 1]["start"]):
		index += 1
	index = maxi(index, 0)
	var shot: Dictionary = _shots[index]
	if index != _shot:
		_shot = index
		_enter(shot)
	var start := float(shot["start"])
	var length := maxf(float(shot["end"]) - start, 0.001)
	var u := clampf((t - start) / length, 0.0, 1.0)
	var a: Array = shot["from"]
	var b: Array = shot["to"]
	var zoom := lerpf(a[2], b[2], u)
	_cam.position = Vector2(lerpf(a[0], b[0], u), lerpf(a[1], b[1], u))
	_cam.zoom = Vector2(zoom, zoom)
	var sharp := zoom >= 1.5
	if sharp != _sharp or u == 0.0:
		_sharp = sharp
		_filter(_town, sharp)
	var words := clampf(minf(t - start - 0.3, float(shot["end"]) - t - 0.2) / 0.45, 0.0, 1.0)
	_title.modulate.a = words
	_sub.modulate.a = words
	var dark := 0.0
	if float(shot.get("fade_in", 0.0)) > 0.0:
		dark = maxf(dark, 1.0 - (t - start) / float(shot["fade_in"]))
	if float(shot.get("fade_out", 0.0)) > 0.0:
		dark = maxf(dark, 1.0 - (float(shot["end"]) - t) / float(shot["fade_out"]))
	_fade.color.a = clampf(dark, 0.0, 1.0)
	return false


func _process(_delta: float) -> bool:
	_frame += 1
	return _apply(_frame / float(_plan["fps"]))
