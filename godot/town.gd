extends Node2D
## Town scene helper for scenes written by build_town.py.
## N turns night on and off (it falls gradually), the number keys switch between towns.
## Snow falls on its own layer.

@export var town_scenes: PackedStringArray = []
@export var night: bool = true
## Seconds for day to turn into night and back.
@export var fade_seconds: float = 1.2

## 0 = day, 1 = night. Follows `night`; set both to jump straight to one or the other.
var night_amount: float = 1.0

@onready var _dusk: CanvasModulate = $Dusk
@onready var _lights: Node2D = $Lights

var _base_energy: Array[float] = []
var _dusk_color := Color.WHITE
var _clock := 0.0


func _ready() -> void:
	for light in _lights.get_children():
		_base_energy.append((light as PointLight2D).energy)
	_dusk_color = _dusk.color
	_dusk.visible = true
	night_amount = 1.0 if night else 0.0
	_show()


func _show() -> void:
	_dusk.color = Color.WHITE.lerp(_dusk_color, night_amount)
	_lights.visible = night_amount > 0.01
	# A slow, stepped flicker so lamps and windows feel alive.
	var beat := floorf(_clock / 0.18)
	var i := 0
	for light in _lights.get_children():
		(light as PointLight2D).energy = _base_energy[i] * (0.93 + 0.07 * sin(beat * 0.9 + i * 1.7)) * night_amount
		i += 1


func _process(delta: float) -> void:
	_clock += delta
	night_amount = move_toward(night_amount, 1.0 if night else 0.0, delta / maxf(fade_seconds, 0.01))
	_show()


func _unhandled_input(event: InputEvent) -> void:
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	if event.keycode == KEY_N:
		night = not night
		return
	var index: int = event.keycode - KEY_1
	if index >= 0 and index < town_scenes.size():
		get_tree().change_scene_to_file(town_scenes[index])
