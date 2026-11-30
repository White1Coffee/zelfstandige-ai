extends CharacterBody3D

const Geo = preload("res://geometry.gd")
const INITIAL := {"hunger": 0.45, "thirst": 0.45, "fatigue": 0.28, "health": 1.0, "social": 0.55}
const RADIUS := 0.30
const HEIGHT := 1.76

var id := 0
var kind := "evo"
var title := ""
var label: Label3D
var needs := INITIAL.duplicate()
var yaw := 0.0
var contact := false
var action := ""
var remaining := 0.0
var busy := false
var trace := {}
var recent := []
var age := 0
var events: Array[String] = []
var limbs: Array[Node3D] = []
var rig := Node3D.new()
var stride := 0.0
var flinch := 0.0
var gesture := 0.0
var feedback := ""
var recoil := Vector3.ZERO


static func capsule() -> CapsuleShape3D:
	var result := CapsuleShape3D.new()
	result.radius = RADIUS
	result.height = HEIGHT
	return result


func initialize(character_id: int, character_kind: String) -> void:
	id = character_id
	kind = character_kind
	var robot := kind == "atlas"
	title = "%s %02d" % ["Atlas" if robot else "EVO", id + 1]
	var collision := CollisionShape3D.new()
	collision.shape = capsule()
	collision.position.y = HEIGHT / 2.0 + 0.01
	add_child(collision)
	add_child(rig)
	var base := Color("#ebb479") if not robot else Color("#47d5cb")
	var accent := Color("#425986") if not robot else Color("#22314d")
	Geo.box(rig, Vector3(0, 1.08, 0), Vector3(0.51, 0.52, 0.30), base)
	if robot:
		Geo.box(rig, Vector3(0, 1.56, 0), Vector3(0.46, 0.34, 0.34), accent)
		Geo.box(rig, Vector3(0, 1.57, -0.178), Vector3(0.33, 0.10, 0.028), base)
		Geo.box(rig, Vector3(0.15, 1.78, 0), Vector3(0.04, 0.19, 0.04), accent)
		Geo.sphere(rig, Vector3(0.15, 1.88, 0), 0.055, base)
	else:
		Geo.sphere(rig, Vector3(0, 1.57, 0), 0.225, base)
		for side in [-1, 1]:
			Geo.sphere(rig, Vector3(side * 0.08, 1.61, -0.192), 0.046, accent)
	for side in [-1, 1]:
		var hip := Node3D.new()
		rig.add_child(hip)
		hip.position = Vector3(side * 0.15, 0.84, 0)
		Geo.box(hip, Vector3(0, -0.34, 0), Vector3(0.17, 0.67, 0.18), accent)
		Geo.box(hip, Vector3(0, -0.72, -0.06), Vector3(0.19, 0.15, 0.29), base)
		limbs.append(hip)
		var shoulder := Node3D.new()
		rig.add_child(shoulder)
		shoulder.position = Vector3(side * 0.34, 1.27, 0)
		Geo.box(shoulder, Vector3(0, -0.22, 0), Vector3(0.14, 0.47, 0.15), accent)
		if robot:
			Geo.box(shoulder, Vector3(0, -0.48, 0), Vector3(0.18, 0.15, 0.18), base)
		else:
			Geo.sphere(shoulder, Vector3(0, -0.48, 0), 0.084, base)
		limbs.append(shoulder)
	label = Geo.caption(self, Vector3.UP * 2.14, title)


func restore(state: Dictionary) -> void:
	position = Vector3(state.x, 0, state.z)
	yaw = state.yaw
	rotation.y = -yaw
	needs = INITIAL.duplicate()
	needs.merge(state.needs, true)
	contact = state.contact
	action = ""
	recoil = Vector3.ZERO
	flinch = 0.0
	gesture = 0.0
	events.clear()


func state() -> Dictionary:
	return {"x": position.x, "z": position.z, "yaw": yaw, "needs": needs,
		"contact": contact, "kind": kind}


func register(text: String) -> void:
	if events.size() < 12:
		events.append(text)
	feedback = text


func react(direction: Vector3, text: String) -> void:
	contact = true
	recoil = direction * 1.3
	flinch = 0.32
	register(text)


func greet(other: String) -> void:
	needs.social = maxf(0.0, needs.social - 0.32)
	gesture = 0.70
	register("Groet aan " + other)


func animate(dt: float) -> void:
	flinch = maxf(0.0, flinch - dt)
	gesture = maxf(0.0, gesture - dt)
	rig.rotation.x = -0.32 * flinch / 0.32
	if action == "forward" and flinch <= 0:
		stride += dt * 10.0
	for index in range(limbs.size()):
		var sway := sin(stride) * 0.36 if action == "forward" and flinch <= 0 else 0.0
		limbs[index].rotation.x = sway * (1 if index in [0, 3] else -1)
	if gesture > 0:
		limbs[3].rotation.x = -1.45 + 0.25 * sin(gesture * 24.0)
	label.text = title if flinch <= 0 and gesture <= 0 else title + " · " + feedback

