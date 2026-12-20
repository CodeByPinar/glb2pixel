extends Node
## Makes the parent character (character_directional.gd) stroll around where it started.

@export var radius: float = 36.0

var _home: Vector2
var _direction: Vector2 = Vector2.ZERO
var _timer: float = 0.0
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	_home = get_parent().position
	_rng.seed = hash(String(get_parent().name))
	_timer = _rng.randf_range(0.2, 2.5)


func _physics_process(delta: float) -> void:
	_timer -= delta
	if _timer <= 0.0:
		if _direction == Vector2.ZERO:
			var back: Vector2 = _home - get_parent().position
			if back.length() > radius:
				_direction = back.normalized()
			else:
				_direction = Vector2.from_angle(_rng.randf_range(0.0, TAU))
			_timer = _rng.randf_range(0.7, 1.8)
		else:
			_direction = Vector2.ZERO
			_timer = _rng.randf_range(1.2, 4.0)
	get_parent().move(_direction)
