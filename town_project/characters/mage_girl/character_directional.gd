extends CharacterBody2D
## Directional sprite controller for characters exported by glb2pixel.
##
## Animations are named "<clip>_<DIR>", for example "walk_SE". The node origin
## is the foot pivot, so Y-sorting by position works out of the box.

@export var speed: float = 60.0
## Directions present in the SpriteFrames (set by the exporter).
@export var directions: PackedStringArray = ["S", "SE", "E", "NE", "N", "NW", "W", "SW"]
## Halve vertical movement so the character follows a 2:1 isometric floor.
@export var isometric_movement: bool = true
@export var idle_clip: StringName = &"idle"
@export var walk_clip: StringName = &"walk"
## Set to false to drive the character from your own code with `move(direction)`.
@export var use_keyboard: bool = true

@onready var sprite: AnimatedSprite2D = $Sprite

var facing: String = "S"

const _DIR_VECTORS := {
	"S": Vector2(0, 1), "SE": Vector2(1, 1), "E": Vector2(1, 0), "NE": Vector2(1, -1),
	"N": Vector2(0, -1), "NW": Vector2(-1, -1), "W": Vector2(-1, 0), "SW": Vector2(-1, 1),
}


func _ready() -> void:
	if directions.size() > 0 and not directions.has(facing):
		facing = directions[0]
	play_clip(idle_clip)


func _physics_process(_delta: float) -> void:
	if use_keyboard:
		move(Input.get_vector("ui_left", "ui_right", "ui_up", "ui_down"))


## Move in a screen-space direction (zero vector = stand still).
func move(direction: Vector2) -> void:
	if direction.length() < 0.01:
		velocity = Vector2.ZERO
		play_clip(idle_clip)
		return
	facing = direction_name(direction)
	var step := direction.normalized()
	if isometric_movement:
		step.y *= 0.5
	velocity = step * speed
	move_and_slide()
	play_clip(walk_clip)


## Closest available direction name for a screen-space vector.
func direction_name(vector: Vector2) -> String:
	var best := facing
	var best_dot := -INF
	var unit := vector.normalized()
	for dir_name in directions:
		var dot := unit.dot((_DIR_VECTORS[dir_name] as Vector2).normalized())
		if dot > best_dot:
			best_dot = dot
			best = dir_name
	return best


## Play "<clip>_<facing>" if it exists. Returns false when the clip is missing.
func play_clip(clip: StringName) -> bool:
	var anim := StringName("%s_%s" % [clip, facing])
	if not sprite.sprite_frames.has_animation(anim):
		return false
	if sprite.animation != anim or not sprite.is_playing():
		sprite.play(anim)
	return true
