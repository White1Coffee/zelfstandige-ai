extends Control

var trace := {}
var focus: Variant = null
var zoom := 1.0
var cell_size := 10.0
var map_center := Vector2.ZERO


func _ready() -> void:
	custom_minimum_size.y = 218
	mouse_exited.connect(func(): tooltip_text = "")


func update_map(value: Dictionary) -> void:
	trace = value
	queue_redraw()


func coordinates(point: Array) -> Vector2:
	return Vector2(point[0], point[1])


func map_pixel(point: Array) -> Vector2:
	return size * 0.5 + (coordinates(point) - map_center) * cell_size


func _gui_input(event: InputEvent) -> void:
	if trace.is_empty():
		return
	if event is InputEventMouseButton and event.pressed:
		if event.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]:
			zoom = clampf(zoom * (1.24 if event.button_index == MOUSE_BUTTON_WHEEL_UP else 0.8), 0.7, 2.8)
		elif event.button_index == MOUSE_BUTTON_LEFT:
			focus = (map_center + (event.position - size * 0.5) / cell_size).round()
		elif event.button_index == MOUSE_BUTTON_RIGHT:
			focus = null
		queue_redraw()
		accept_event()
	elif event is InputEventMouseMotion:
		var point: Vector2 = (map_center + (event.position - size * 0.5) / cell_size).round()
		tooltip_text = "Onbekend (%d, %d)" % [point.x, point.y]
		for entry in trace.map:
			if coordinates(entry) == point:
				var kind := "obstakel" if entry[4] == "blocked" else "bekend"
				tooltip_text = "%s (%d, %d) · %d bezoeken" % [kind.capitalize(), point.x, point.y, entry[2]]
				break


func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color("#0b131e"))
	if trace.is_empty():
		return
	map_center = coordinates(trace.position) if focus == null else focus
	cell_size = maxf(1, minf(size.x, size.y) / 17.0) * zoom
	for entry in trace.map:
		var point := map_pixel(entry)
		var tint := Color("#aa735c") if entry[4] == "blocked" else (Color("#416a69") if entry[2] > 0 else Color("#283e50"))
		draw_rect(Rect2(point - Vector2.ONE * cell_size * 0.46, Vector2.ONE * cell_size * 0.92), tint)
	var origin := map_pixel(trace.position)
	var previous := origin
	for point in trace.path:
		var destination := map_pixel(point)
		draw_line(previous, destination, Color("#65c8ef"), 2, true)
		previous = destination
	if trace.goal != null:
		draw_arc(map_pixel(trace.goal.point), 8, 0, TAU, 18, Color("#ffe394"), 2)
	var colors := {"red": Color("#f17d72"), "blue": Color("#6fbdee"), "green": Color("#89d39b"), "ochre": Color("#c09370")}
	for item in trace.objects:
		draw_circle(map_pixel(item.point), 3.5, colors.get(item.color, Color.WHITE))
	draw_circle(origin, 5, Color.WHITE)
	draw_line(origin, origin + Vector2(sin(trace.yaw), -cos(trace.yaw)) * 12, Color.WHITE, 2)

