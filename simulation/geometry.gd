extends RefCounted


static func shape(parent: Node3D, model: Mesh, point: Vector3, color: Color) -> MeshInstance3D:
	var item := MeshInstance3D.new()
	item.mesh = model
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 0.75
	item.material_override = material
	parent.add_child(item)
	item.position = point
	return item


static func box(parent: Node3D, point: Vector3, dimensions: Vector3, color: Color) -> MeshInstance3D:
	var model := BoxMesh.new()
	model.size = dimensions
	return shape(parent, model, point, color)


static func sphere(parent: Node3D, point: Vector3, radius: float, color: Color) -> MeshInstance3D:
	var model := SphereMesh.new()
	model.radius = radius
	model.height = radius * 2.0
	return shape(parent, model, point, color)


static func caption(parent: Node3D, point: Vector3, words: String) -> Label3D:
	var label := Label3D.new()
	label.text = words
	label.font_size = 42
	label.pixel_size = 0.005
	label.modulate = Color("#e6f6ff")
	label.outline_modulate = Color("#162031")
	label.outline_size = 10
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	parent.add_child(label)
	label.position = point
	return label

