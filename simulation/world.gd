extends Node3D

const Geo = preload("res://geometry.gd")
const Actor = preload("res://character.gd")
const MemoryMap = preload("res://memory_map.gd")
const MAX_AGENTS := 32
const DASHBOARD_WIDTH := 388.0
const USE_RANGE := 1.30
const LIMIT := 8.0
const ITEMS := {
	"red": ["Voedsel", "hunger", 0.55, Color("#ed7867")],
	"blue": ["Water", "thirst", 0.65, Color("#58bded")],
	"green": ["Rustplek", "fatigue", 0.45, Color("#8acb9b")],
	"ochre": ["Krat", "", 0.0, Color("#c39b71")],
}
var camera := Camera3D.new()
var peer := StreamPeerTCP.new()
var agents := {}
var resources: Array[StaticBody3D] = []
var last_bump := {}
var last_greeting := {}
var elapsed := 0.0
var next_id := 1
var selected := -1
var selection := OptionButton.new()
var dashboard := PanelContainer.new()
var delete_dialog := ConfirmationDialog.new()
var delete_target := -1
var removing := -1
var pending_placement := ""
var placement: Variant
var placement_origin := Vector3.ZERO
var status := Label.new()
var details := RichTextLabel.new()
var graph := Control.new()
var memory_map := MemoryMap.new()
var awareness_details := RichTextLabel.new()
var tabs := TabContainer.new()
var hovered := -1
var speed := 1.0
var interval := 0.25
var rate := 0.014
var paused := false
var ready_for_agents := false
var packet := PackedByteArray()
var smoke_steps := 0
var interaction_smoke := false
var smoke_party := false
var smoke_deadline := 0.0
var smoke_origin := Vector3.ZERO


func _ready() -> void:
	get_window().min_size = Vector2i(640, 400)
	build_world()
	build_dashboard()
	get_viewport().size_changed.connect(fit_camera)
	fit_camera()
	var port := 38475
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--port="):
			port = int(argument.get_slice("=", 1))
		elif argument.begins_with("--smoke="):
			smoke_steps = int(argument.get_slice("=", 1))
			smoke_deadline = 15.0
		elif argument == "--interaction-smoke":
			interaction_smoke = true
		elif argument == "--smoke-party":
			smoke_party = true
	if interaction_smoke:
		return
	if peer.connect_to_host("127.0.0.1", port) != OK:
		status.text = "Verbinding met het brein mislukt"


func solid(point: Vector3, size: Vector3, tint: Color) -> StaticBody3D:
	var node := StaticBody3D.new()
	add_child(node)
	node.position = point
	var collision := CollisionShape3D.new()
	var shape := BoxShape3D.new()
	shape.size = size
	collision.shape = shape
	node.add_child(collision)
	Geo.box(node, Vector3.ZERO, size, tint)
	return node


func build_world() -> void:
	var environment := WorldEnvironment.new()
	environment.environment = Environment.new()
	environment.environment.background_mode = Environment.BG_COLOR
	environment.environment.background_color = Color("#151e2d")
	environment.environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.environment.ambient_light_color = Color("#d9e8ff")
	environment.environment.ambient_light_energy = 0.62
	add_child(environment)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52, -28, 0)
	sun.shadow_enabled = true
	add_child(sun)
	solid(Vector3(0, -0.22, 0), Vector3(16.8, 0.4, 16.8), Color("#304538"))
	for offset in range(-7, 8):
		var tint := Color("#42594a")
		Geo.box(self, Vector3(offset, -0.014, 0), Vector3(0.018, 0.005, 16), tint)
		Geo.box(self, Vector3(0, -0.014, offset), Vector3(16, 0.005, 0.018), tint)
	for side in [-1, 1]:
		solid(Vector3(side * 8.25, 0.26, 0), Vector3(0.5, 0.52, 16.6), Color("#647578"))
		solid(Vector3(0, 0.26, side * 8.25), Vector3(16.6, 0.52, 0.5), Color("#647578"))
	add_item("red", Vector3(-3, 0, -4), Vector3(0.72, 0.55, 0.72))
	add_item("blue", Vector3(3, 0, -3), Vector3(1.02, 0.40, 0.78))
	add_item("green", Vector3(0, 0, 4), Vector3(1.20, 0.36, 0.74))
	add_item("ochre", Vector3(2, 0, 1), Vector3(0.86, 0.70, 0.86))
	add_item("ochre", Vector3(-2, 0, 1.5), Vector3(0.86, 0.70, 0.86))
	for point in [Vector3(-6, 0, -5), Vector3(6, 0, 2), Vector3(5, 0, 6)]:
		var trunk := solid(point + Vector3.UP * 0.7, Vector3(0.55, 1.4, 0.55), Color("#765f4b"))
		trunk.set_meta("title", "Boom")
		Geo.sphere(self, point + Vector3.UP * 1.75, 0.84, Color("#567e59"))
	add_child(camera)
	camera.position = Vector3(12, 15, 17)
	camera.look_at(Vector3.ZERO)
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = 20.0
	camera.current = true


func fit_camera() -> void:
	var viewport_size := get_viewport().get_visible_rect().size
	var panel_width := maxf(DASHBOARD_WIDTH, dashboard.get_combined_minimum_size().x)
	var world_width := maxf(1, viewport_size.x - panel_width)
	var right := camera.global_basis.x
	var up := camera.global_basis.y
	var center := Vector3.UP * 1.35
	var horizontal := 0.0
	var vertical := 0.0
	for x in [-8.55, 8.55]:
		for z in [-8.55, 8.55]:
			for y in [0.0, 2.7]:
				var relative := Vector3(x, y, z) - center
				horizontal = maxf(horizontal, absf(right.dot(relative)))
				vertical = maxf(vertical, absf(up.dot(relative)))
	var units_per_pixel := maxf(2.0 * horizontal / maxf(1, world_width - 40),
		2.0 * vertical / maxf(1, viewport_size.y - 40))
	camera.size = viewport_size.y * units_per_pixel
	camera.position = center + camera.global_basis.z * 28.0 + right * panel_width * units_per_pixel * 0.5


func layout_fits() -> bool:
	var viewport_size := get_viewport().get_visible_rect().size
	var panel_rect := dashboard.get_global_rect()
	var world_rect := Rect2(Vector2.ZERO, Vector2(panel_rect.position.x, viewport_size.y))
	for x in [-8.55, 8.55]:
		for z in [-8.55, 8.55]:
			for y in [0.0, 2.7]:
				if not world_rect.has_point(camera.unproject_position(Vector3(x, y, z))):
					return false
	return panel_rect.end.x <= viewport_size.x + 0.5 and panel_rect.end.y <= viewport_size.y + 0.5


func add_item(color: String, point: Vector3, size: Vector3) -> void:
	var spec: Array = ITEMS[color]
	var item := solid(point + Vector3.UP * size.y / 2.0, size, spec[3])
	item.set_meta("color", color)
	item.set_meta("title", spec[0])
	item.set_meta("footprint", Vector2(size.x, size.z) / 2.0)
	resources.append(item)
	match color:
		"red":
			for x in [-0.19, 0.0, 0.19]:
				Geo.sphere(item, Vector3(x, size.y / 2.0 + 0.08, 0), 0.11, Color("#ffbc70"))
		"blue":
			Geo.box(item, Vector3(0, size.y / 2.0 + 0.015, 0), Vector3(0.88, 0.04, 0.67), Color("#98e7ff"))
		"green":
			Geo.box(item, Vector3(0.34, size.y / 2.0 + 0.05, 0), Vector3(0.37, 0.11, 0.59), Color("#dfebd4"))
	if color != "ochre":
		Geo.caption(item, Vector3.UP * (size.y / 2.0 + 0.37), spec[0])


func create_actor(id: int, kind: String, point: Vector3, saved: Dictionary = {}) -> Actor:
	var actor := Actor.new()
	add_child(actor)
	actor.initialize(id, kind)
	actor.position = point
	if not saved.is_empty():
		actor.restore(saved)
	agents[id] = actor
	selection.add_item(actor.title, id)
	next_id = maxi(next_id, id + 1)
	return actor


func clear_for_actor(point: Vector3, excluded: Actor = null) -> bool:
	if maxf(absf(point.x), absf(point.z)) >= LIMIT - Actor.RADIUS:
		return false
	for actor: Actor in agents.values():
		if actor != excluded and actor.position.distance_to(point) < Actor.RADIUS * 2.0 + 0.06:
			return false
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = Actor.capsule()
	query.transform.origin = point + Vector3.UP * (Actor.HEIGHT / 2.0 + 0.03)
	if excluded != null:
		query.exclude = [excluded.get_rid()]
	return get_world_3d().direct_space_state.intersect_shape(query, 1).is_empty()


func place_saved(actor: Actor) -> void:
	var origin := actor.position
	if clear_for_actor(origin, actor):
		return
	for ring in range(1, 23):
		for step in range(16):
			var angle := TAU * step / 16.0
			var candidate := origin + Vector3(cos(angle), 0, sin(angle)) * ring * 0.58
			if clear_for_actor(candidate, actor):
				actor.position = candidate
				return


func _unhandled_input(event: InputEvent) -> void:
	if pending_placement.is_empty():
		return
	if event is InputEventKey and event.pressed and event.keycode == KEY_ESCAPE:
		pending_placement = ""
		status.text = "Plaatsing geannuleerd"
	elif event is InputEventMouseButton and event.pressed and event.button_index == MOUSE_BUTTON_LEFT:
		placement_origin = camera.project_ray_origin(event.position)
		var direction := camera.project_ray_normal(event.position)
		placement = Plane(Vector3.UP, 0.0).intersects_ray(placement_origin, direction)


func place_requested() -> void:
	if placement == null or pending_placement.is_empty():
		return
	var point: Vector3 = placement
	placement = null
	var click := PhysicsRayQueryParameters3D.create(placement_origin, point)
	if not get_world_3d().direct_space_state.intersect_ray(click).is_empty() or not clear_for_actor(point):
		status.text = "Kies een vrije plek op de vloer"
		return
	var actor := create_actor(next_id, pending_placement, point)
	pending_placement = ""
	selected = actor.id
	selection.select(selection.item_count - 1)
	status.text = actor.title + " geplaatst"
	send_observation(actor)


func build_dashboard() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	layer.add_child(dashboard)
	dashboard.set_anchors_and_offsets_preset(Control.PRESET_RIGHT_WIDE)
	dashboard.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	dashboard.offset_left = -DASHBOARD_WIDTH
	dashboard.minimum_size_changed.connect(fit_camera)
	var style := StyleBoxFlat.new()
	style.bg_color = Color("#121c2b")
	style.content_margin_left = 18
	style.content_margin_right = 18
	style.content_margin_top = 18
	style.content_margin_bottom = 16
	dashboard.add_theme_stylebox_override("panel", style)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 9)
	dashboard.add_child(column)
	var title := Label.new()
	title.text = "Project ANIMA"
	title.add_theme_font_size_override("font_size", 30)
	column.add_child(title)
	status.text = "Wachten op het lokale brein…"
	status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(status)
	var placement_controls := HBoxContainer.new()
	column.add_child(placement_controls)
	button(placement_controls, "+ EVO", func(_control: Button): choose_placement("evo"))
	button(placement_controls, "+ Atlas", func(_control: Button): choose_placement("atlas"))
	button(placement_controls, "Verwijderen", func(_control: Button): confirm_removal())
	column.add_child(selection)
	selection.item_selected.connect(func(index: int):
		selected = selection.get_item_id(index)
		refresh()
	)
	var controls := HBoxContainer.new()
	column.add_child(controls)
	button(controls, "Pauze", func(control: Button):
		paused = not paused
		control.text = "Hervat" if paused else "Pauze"
	)
	button(controls, "Opslaan", func(_control: Button):
		if ready_for_agents:
			send({"command": "save", "id": selected})
	)
	button(controls, "Laden", func(_control: Button):
		if ready_for_agents and agents.has(selected) and removing != selected:
			var actor: Actor = agents[selected]
			if not actor.busy:
				actor.busy = true
				send({"command": "load", "id": selected})
	)
	var speeds := OptionButton.new()
	for text in ["0,5×", "1×", "2×", "4×"]:
		speeds.add_item(text)
	speeds.select(1)
	speeds.item_selected.connect(func(index: int): speed = [0.5, 1.0, 2.0, 4.0][index])
	controls.add_child(speeds)
	tabs.size_flags_vertical = Control.SIZE_EXPAND_FILL
	column.add_child(tabs)
	var body_tab := VBoxContainer.new()
	body_tab.name = "Personage"
	tabs.add_child(body_tab)
	var awareness_tab := VBoxContainer.new()
	awareness_tab.name = "Awareness"
	tabs.add_child(awareness_tab)
	var legend := Label.new()
	legend.text = "Donker: onbekend · groen: bezocht · bruin: obstakel"
	legend.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	awareness_tab.add_child(legend)
	memory_map.clip_contents = true
	awareness_tab.add_child(memory_map)
	awareness_details.bbcode_enabled = true
	awareness_details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	awareness_details.size_flags_vertical = Control.SIZE_EXPAND_FILL
	awareness_tab.add_child(awareness_details)
	details.bbcode_enabled = true
	details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	details.size_flags_vertical = Control.SIZE_EXPAND_FILL
	body_tab.add_child(details)
	graph.custom_minimum_size.y = 111
	body_tab.add_child(graph)
	graph.draw.connect(draw_network)
	graph.mouse_exited.connect(func(): hovered = -1; graph.queue_redraw())
	graph.gui_input.connect(func(event: InputEvent):
		if event is InputEventMouseMotion:
			var actor: Actor = agents.get(selected)
			if actor != null:
				var count: int = actor.trace.get("neurons", []).size()
				hovered = clampi(roundi((event.position.x - 12.0) * (count - 1) / maxf(1, graph.size.x - 24)), 0, maxi(0, count - 1))
				graph.queue_redraw()
	)
	delete_dialog.title = "Personage verwijderen"
	delete_dialog.ok_button_text = "Verwijderen"
	add_child(delete_dialog)
	delete_dialog.confirmed.connect(func():
		if agents.has(delete_target) and removing < 0:
			removing = delete_target
			send({"command": "delete", "id": removing})
	)


func button(parent: Node, text: String, callback: Callable) -> void:
	var control := Button.new()
	control.text = text
	control.pressed.connect(callback.bind(control))
	parent.add_child(control)


func choose_placement(kind: String) -> void:
	if not ready_for_agents:
		return
	if agents.size() >= MAX_AGENTS:
		status.text = "Maximum van 32 personages bereikt"
		return
	pending_placement = kind
	status.text = "Klik op een vrije plek voor " + ("Atlas" if kind == "atlas" else "EVO")


func confirm_removal() -> void:
	if not ready_for_agents or not agents.has(selected) or removing >= 0:
		return
	delete_target = selected
	var actor: Actor = agents[selected]
	delete_dialog.dialog_text = "%s uit de habitat verwijderen?" % actor.title
	delete_dialog.popup_centered()


func remove_actor(id: int) -> void:
	var actor: Actor = agents.get(id)
	if actor == null:
		return
	var title := actor.title
	actor.collision_layer = 0
	actor.collision_mask = 0
	actor.hide()
	actor.queue_free()
	agents.erase(id)
	var index := selection.get_item_index(id)
	selection.remove_item(index)
	for history: Dictionary in [last_bump, last_greeting]:
		for pair: Vector2i in history.keys():
			if pair.x == id or pair.y == id:
				history.erase(pair)
	if selected == id:
		selected = -1
		if selection.item_count > 0:
			selection.select(mini(index, selection.item_count - 1))
			selected = selection.get_selected_id()
	refresh()
	status.text = title + " verwijderd"


func draw_network() -> void:
	var actor: Actor = agents.get(selected)
	if actor == null or actor.trace.is_empty():
		return
	var neurons: Array = actor.trace.neurons
	var weights: Array = actor.trace.weights
	var font := ThemeDB.fallback_font
	graph.draw_string(font, Vector2(0, 15), "Neurale activiteit → acties", HORIZONTAL_ALIGNMENT_LEFT, -1, 15)
	for index in range(neurons.size()):
		var x := lerpf(12, graph.size.x - 12, float(index) / maxf(1, neurons.size() - 1))
		var point := Vector2(x, 45)
		for target in range(weights.size()):
			var weight := float(weights[target][index])
			var tint := Color("#64dcca") if weight >= 0 else Color("#fa8f85")
			tint.a = clampf(absf(weight) * 4.0, 0.05, 0.85) if hovered in [-1, index] else 0.025
			graph.draw_line(point, Vector2(graph.size.x * (target + 0.5) / weights.size(), 80), tint, 1.0)
		var activation := float(neurons[index])
		var color := Color("#64dcca") if activation >= 0 else Color("#fa8f85")
		graph.draw_circle(point, 5 if hovered == index else 3.5, color.darkened(0.65 * (1 - absf(activation))))
		if hovered == index:
			graph.draw_string(font, Vector2(0, 32), "Neuron %d   %+.3f" % [index + 1, activation])
	var names := ["Loop", "Links", "Rechts", "Gebruik", "Wacht"]
	for index in range(names.size()):
		graph.draw_string(font, Vector2(graph.size.x * (index + 0.5) / names.size() - 20, 101), names[index], HORIZONTAL_ALIGNMENT_LEFT, -1, 13)


func _physics_process(delta: float) -> void:
	if interaction_smoke:
		interaction_smoke = false
		run_interaction_smoke()
		return
	if smoke_steps > 0:
		smoke_deadline -= delta
		if smoke_deadline <= 0:
			push_error("EVO smoke test timed out")
			get_tree().quit(1)
			return
	peer.poll()
	if peer.get_status() != StreamPeerTCP.STATUS_CONNECTED:
		if ready_for_agents or peer.get_status() == StreamPeerTCP.STATUS_ERROR:
			status.text = "Verbinding met het brein verbroken"
		return
	read_messages()
	if not ready_for_agents:
		return
	place_requested()
	if paused:
		return
	var dt := delta * speed
	elapsed += dt
	var completed: Array[Actor] = []
	for actor: Actor in agents.values():
		actor.animate(dt)
		if actor.id == removing or actor.busy or actor.action.is_empty():
			continue
		var step := minf(dt, actor.remaining)
		advance(actor, step)
		actor.remaining -= step
		if actor.remaining <= 0.00001:
			completed.append(actor)
	for actor in completed:
		finish_action(actor)
	for actor in completed:
		actor.action = ""
		send_observation(actor)


func move(actor: Actor, displacement: Vector3, report: bool) -> void:
	var hit := actor.move_and_collide(displacement)
	if hit == null or not report:
		return
	actor.contact = true
	var obstacle := hit.get_collider()
	var normal := hit.get_normal().slide(Vector3.UP).normalized()
	if normal.is_zero_approx():
		return
	if obstacle is Actor:
		var key := Vector2i(mini(actor.id, obstacle.id), maxi(actor.id, obstacle.id))
		if elapsed - last_bump.get(key, -1.0) >= 0.40:
			last_bump[key] = elapsed
			actor.react(normal, "Botsing met " + obstacle.title)
			obstacle.react(-normal, "Botsing met " + actor.title)
		else:
			obstacle.contact = true
	else:
		actor.react(normal, "Geblokkeerd door " + obstacle.get_meta("title", "wand"))


func advance(actor: Actor, dt: float) -> void:
	if not actor.recoil.is_zero_approx():
		move(actor, actor.recoil * dt, false)
		actor.recoil = actor.recoil.move_toward(Vector3.ZERO, 5.2 * dt)
	if actor.action in ["left", "right"]:
		actor.yaw += (-1.0 if actor.action == "left" else 1.0) * 2.8 * dt
		actor.rotation.y = -actor.yaw
	elif actor.action == "forward" and actor.flinch <= 0:
		var pace := 1.9 if actor.kind == "atlas" else 2.4
		move(actor, Vector3(sin(actor.yaw), 0, -cos(actor.yaw)) * pace * dt, true)


func finish_action(actor: Actor) -> void:
	for drive in ["hunger", "thirst", "fatigue", "social"]:
		var multiplier: float = {"hunger": 1.0, "thirst": 1.4, "fatigue": 0.8, "social": 0.6}[drive]
		actor.needs[drive] = minf(1.0, actor.needs[drive] + interval * rate * multiplier)
	if actor.action == "use":
		use_nearest(actor)
	if maxf(actor.needs.hunger, maxf(actor.needs.thirst, actor.needs.fatigue)) >= 0.98:
		actor.needs.health = maxf(0.0, actor.needs.health - interval * rate)


func use_nearest(actor: Actor) -> void:
	var nearest := USE_RANGE
	var target: Node3D
	for item in resources:
		var offset := (item.position - actor.position) * Vector3(1, 0, 1)
		var bounds: Vector2 = item.get_meta("footprint")
		var surface := Vector2(maxf(0, absf(offset.x) - bounds.x), maxf(0, absf(offset.z) - bounds.y)).length()
		if item.get_meta("color") != "ochre" and surface < nearest and absf(bearing_to(actor, offset)) <= 1.25 and visible_line(actor, item):
			nearest = surface
			target = item
	for other: Actor in agents.values():
		if other == actor:
			continue
		var offset := other.position - actor.position
		var gap := maxf(0, offset.length() - Actor.RADIUS)
		var pair := Vector2i(mini(actor.id, other.id), maxi(actor.id, other.id))
		if gap < nearest and absf(bearing_to(actor, offset)) <= 1.25 and visible_line(actor, other) and elapsed - last_greeting.get(pair, -5.0) >= 4.0:
			nearest = gap
			target = other
	if target is Actor:
		last_greeting[Vector2i(mini(actor.id, target.id), maxi(actor.id, target.id))] = elapsed
		actor.greet(target.title)
		target.greet(actor.title)
	elif target != null:
		var spec: Array = ITEMS[target.get_meta("color")]
		actor.needs[spec[1]] = maxf(0.0, actor.needs[spec[1]] - spec[2])
		actor.register("%s gebruikt" % spec[0])
	else:
		actor.register("Geen bereikbaar doel voor gebruik")


func bearing_to(actor: Actor, offset: Vector3) -> float:
	return wrapf(atan2(offset.x, -offset.z) - actor.yaw, -PI, PI)


func visible_line(actor: Actor, target: Node3D) -> bool:
	var end := target.position
	if target is Actor:
		end += Vector3.UP * 0.54
	var query := PhysicsRayQueryParameters3D.create(actor.position + Vector3.UP * 0.61, end, 1, [actor.get_rid()])
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	return hit.is_empty() or hit.collider == target


func add_visible(actor: Actor, target: Node3D, color: String, visible: Array[Dictionary]) -> void:
	var offset := (target.position - actor.position) * Vector3(1, 0, 1)
	var distance := offset.length()
	var bearing := bearing_to(actor, offset)
	if distance <= 8 and (absf(bearing) <= 1.15 or distance <= 1.3) and visible_line(actor, target):
		var observation := {"color": color, "distance": distance, "bearing": bearing}
		if target is Actor:
			observation["character"] = target.title
		visible.append(observation)


func send_observation(actor: Actor) -> void:
	var visible: Array[Dictionary] = []
	for item in resources:
		add_visible(actor, item, item.get_meta("color"), visible)
	for other: Actor in agents.values():
		if actor != other:
			add_visible(actor, other, "ochre", visible)
	var internal := actor.needs.duplicate()
	internal.energy = 1.0 - internal.fatigue
	var depth: Array[Dictionary] = []
	var eye := actor.position + Vector3.UP * 0.28
	for index in range(-8, 9):
		var bearing := index * 0.14
		var heading := actor.yaw + bearing
		var vector := Vector3(sin(heading), 0.0, -cos(heading))
		var query := PhysicsRayQueryParameters3D.create(eye, eye + vector * 8.0, 1, [actor.get_rid()])
		var ray := get_world_3d().direct_space_state.intersect_ray(query)
		var reading := {"bearing": bearing, "distance": 8.0, "hit": "clear"}
		if not ray.is_empty():
			var target: Object = ray.collider
			reading.distance = eye.distance_to(ray.position)
			reading.hit = "dynamic" if target is Actor else ("fixture" if target.get_meta("color", "ochre") != "ochre" else "solid")
		depth.append(reading)
	actor.busy = true
	send({"id": actor.id, "body": actor.state(), "observation": {
		"position": [actor.position.x, 0.0, actor.position.z], "needs": internal,
		"contact": actor.contact, "visible": visible, "interactions": actor.events,
		"yaw": actor.yaw, "depth": depth}})
	actor.events.clear()
	actor.contact = false


func send(message: Dictionary) -> void:
	if peer.put_data((JSON.stringify(message) + "\n").to_utf8_buffer()) != OK:
		status.text = "Versturen naar het brein mislukt"


func read_messages() -> void:
	if peer.get_available_bytes() > 0:
		var result := peer.get_data(peer.get_available_bytes())
		if result[0] == OK:
			packet.append_array(result[1])
	while true:
		var newline := packet.find(10)
		if newline < 0:
			break
		var parsed: Variant = JSON.parse_string(packet.slice(0, newline).get_string_from_utf8())
		packet = packet.slice(newline + 1)
		if parsed is Dictionary:
			receive(parsed)


func receive(message: Dictionary) -> void:
	if message.has("seconds"):
		interval = message.seconds
		rate = message.rate
		next_id = int(message.next_id)
		if not message.primary_retired:
			var primary: Actor = create_actor(0, "evo", Vector3.ZERO, {} if message.body == null else message.body)
			place_saved(primary)
			smoke_origin = primary.position
		for entry in message.roster:
			var actor := create_actor(int(entry.id), entry.body.get("kind", "evo"), Vector3.ZERO, entry.body)
			place_saved(actor)
		ready_for_agents = true
		selected = selection.get_item_id(0) if selection.item_count > 0 else -1
		for actor: Actor in agents.values():
			send_observation(actor)
		if smoke_party and message.roster.is_empty():
			for entry in [["evo", Vector3(-3, 0, 0)], ["atlas", Vector3(3, 0, 0)]]:
				choose_placement(entry[0])
				placement = entry[1]
				placement_origin = placement + Vector3.UP * 12
				place_requested()
		status.text = "Klik op + EVO of + Atlas om iemand te plaatsen."
		return
	if message.has("saved"):
		status.text = "Alle voltooide cycli opgeslagen"
		return
	if message.has("deleted"):
		remove_actor(int(message.id))
		removing = -1
		return
	var actor: Actor = agents[int(message.id)]
	actor.busy = false
	if message.has("loaded"):
		if message.body != null:
			actor.restore(message.body)
			place_saved(actor)
		send_observation(actor)
	elif message.has("action"):
		actor.trace = message.trace
		actor.recent = message.recent
		actor.age = int(message.age)
		actor.action = message.action
		actor.remaining = interval
		if actor.id == selected:
			refresh()
			if smoke_party and not actor.trace.get("awareness", {}).is_empty():
				tabs.current_tab = 1
		if smoke_steps > 0 and agents.has(0) and (not smoke_party or agents.size() == 3):
			for member: Actor in agents.values():
				if member.age < smoke_steps:
					return
			var primary: Actor = agents[0]
			var moved := primary.position.distance_to(smoke_origin) > 0.3
			print("EVO_SMOKE age=%d moved=%s characters=%d" % [primary.age, moved, agents.size()])
			var fits := layout_fits()
			print("EVO_LAYOUT visible=%s" % fits)
			get_tree().quit(0 if moved and fits else 1)


func refresh() -> void:
	var actor: Actor = agents.get(selected)
	if actor == null or actor.trace.is_empty():
		details.text = ""
		refresh_awareness({}, "")
		graph.queue_redraw()
		return
	var text := "[b]%s  ·  Cyclus %d  ·  %s[/b]\n" % [actor.title, actor.age, actor.action]
	for field in [["hunger", "Honger"], ["thirst", "Dorst"], ["fatigue", "Moeheid"], ["health", "Gezondheid"], ["social", "Sociaal tekort"]]:
		text += "%s   %3d%%\n" % [field[1], roundi(actor.needs[field[0]] * 100)]
	text += "Energie   %3d%%\n" % roundi((1.0 - actor.needs.fatigue) * 100)
	if not actor.feedback.is_empty():
		text += "[color=#8ee1ca]%s[/color]\n" % actor.feedback
	text += "\n[b]Leerwaarde + vaste motorische voorkeur[/b]\n"
	for name in ["forward", "left", "right", "use", "wait"]:
		text += "%s   %+.3f  +  %.2f\n" % [name, actor.trace.values[name], actor.trace.prior[name]]
	text += "Beslismarge %.3f · %s\n" % [actor.trace.margin, "verkenning" if actor.trace.exploratory else "waardeselectie"]
	if actor.trace.attention != null:
		var attention: Dictionary = actor.trace.attention
		text += "Dichtstbij   %s   %.1f m\n" % [attention.get("character", attention.color), attention.distance]
	text += "\n[b]Recente ervaringen[/b]\n"
	var events: Array = actor.recent.duplicate()
	events.reverse()
	for event in events.slice(0, 5):
		text += "#%d  %s  %+.3f" % [event.tick, event.action, event.reward]
		var interactions: Array = event.get("interactions", [])
		if not interactions.is_empty():
			text += "  ·  " + str(interactions[-1])
		text += "\n"
	details.text = text
	refresh_awareness(actor.trace.get("awareness", {}), actor.action)
	graph.queue_redraw()


func forecast_line(value: Dictionary) -> String:
	return "Δ zij %.2f m · Δ voor %.2f m · draai %+.2f rad · botsing %.2f\nVerlichting H %+.2f · D %+.2f · M %+.2f · S %+.2f · Δ gezondheid %+.2f\nZicht R %.2f · B %.2f · G %.2f · O %.2f · P %.2f · interactie %.2f" % [
		value.right, value.forward, value.yaw, value.collision, value.hunger, value.thirst, value.fatigue,
		value.social, value.health, value.red, value.blue, value.green, value.ochre, value.character, value.interaction]


func refresh_awareness(thought: Dictionary, action: String) -> void:
	memory_map.update_map(thought)
	if thought.is_empty():
		awareness_details.text = "Geen Awareness-gegevens beschikbaar"
		return
	var text := "[b]Doel en route[/b]\n"
	if thought.goal != null:
		text += "%s · %s · %s\n" % [thought.goal.type, thought.goal.get("cue", ""), thought.goal.point]
		text += "Subdoel %s · %d kaartstappen\n" % [thought.subgoal, thought.path.size()]
	else:
		text += "Geen actieve route\n"
	text += "Nieuwsgierigheid %.2f · herhalingen in rust %d\n" % [thought.curiosity, thought.replays]
	var best := ""
	for candidate in thought.scores:
		if best.is_empty() or thought.scores[candidate] > thought.scores[best]:
			best = candidate
	text += "\n[b]Actie-evaluatie[/b]\nHoogste score %s · gekozen %s\n" % [best, action]
	for candidate in thought.forecasts:
		text += "%s (score %+.2f)\n%s\n" % [candidate, thought.scores[candidate], forecast_line(thought.forecasts[candidate])]
	if not thought.last.is_empty():
		text += "\n[b]Vorige actie %s · fout %.4f[/b]\nVerwacht\n%s\nWerkelijk\n%s\n" % [
			thought.last.action, thought.last.error, forecast_line(thought.last.expected), forecast_line(thought.last.actual)]
	text += "\n[b]Opgehaalde objectherinneringen[/b]\n"
	for item in thought.recalled:
		text += "%s %s · gezien bij cyclus %d\n" % [item.color, item.point, item.last]
	text += "\n[b]Geleerde associaties[/b]\n"
	for entry in thought.associations:
		text += "%s · %d ervaringen · laatste cyclus %d · betrouwbaarheid %.2f\nH %+.2f · D %+.2f · M %+.2f · S %+.2f\n" % [
			entry.cue, entry.count, entry.last, entry.confidence, entry.effect[0], entry.effect[1], entry.effect[2], entry.effect[3]]
	awareness_details.text = text


func run_interaction_smoke() -> void:
	var first := create_actor(0, "evo", Vector3(-3, 0, -2.8))
	var second := create_actor(1, "atlas", Vector3(0, 0, -2))
	var third := create_actor(2, "evo", Vector3(0, 0, -3.15))
	# Let Godot register the new physics bodies before querying them.
	await get_tree().physics_frame
	await get_tree().physics_frame
	var blocked_spawn := not clear_for_actor(second.position) and not clear_for_actor(Vector3(-3, 0, -4))
	move(first, Vector3(0, 0, -2.4), true)
	var solid_item := first.contact and first.position.z > -3.7
	use_nearest(first)
	var used_item: bool = first.needs.hunger < Actor.INITIAL.hunger
	move(second, Vector3(0, 0, -2.0), true)
	var both_react := second.flinch > 0 and third.flinch > 0 and not second.recoil.is_zero_approx() and not third.recoil.is_zero_approx()
	var bodies_separated := second.position.distance_to(third.position) >= Actor.RADIUS * 2.0 - 0.02
	use_nearest(second)
	var greeted: bool = second.gesture > 0 and third.gesture > 0 and second.needs.social < Actor.INITIAL.social and third.needs.social < Actor.INITIAL.social
	selected = second.id
	remove_actor(second.id)
	var removed := not agents.has(second.id) and second.collision_layer == 0 and selection.item_count == 2 and selected != second.id
	var success: bool = blocked_spawn and solid_item and used_item and both_react and bodies_separated and greeted and removed
	print("EVO_INTERACTIONS placement=%s solid_item=%s used_item=%s both_react=%s separated=%s greeted=%s removed=%s" % [blocked_spawn, solid_item, used_item, both_react, bodies_separated, greeted, removed])
	get_tree().quit(0 if success else 1)

