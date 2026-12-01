"""Measure visible CAD geometry and export it with Blender's OBJ exporter."""

import json
import sys
from hashlib import sha256
from pathlib import Path

import bpy


def main() -> None:
    """Export evaluated mesh geometry in meters with its original materials."""
    (destination,) = sys.argv[sys.argv.index("--") + 1 :]
    destination = Path(destination)
    scene = bpy.context.scene
    scale = scene.unit_settings.scale_length
    if scene.unit_settings.system != "METRIC" or scale <= 0:
        raise ValueError(f"{bpy.data.filepath}: expected explicit metric units")

    objects = [
        obj
        for obj in bpy.context.view_layer.objects
        if obj.type == "MESH" and obj.visible_get() and not obj.hide_render
    ]
    if not objects:
        raise ValueError(f"{bpy.data.filepath}: no visible renderable mesh")
    depsgraph = bpy.context.evaluated_depsgraph_get()
    lower, upper = [float("inf")] * 3, [float("-inf")] * 3
    bpy.ops.object.select_all(action="DESELECT")
    for original in objects:
        original.select_set(True)
        obj = original.evaluated_get(depsgraph)
        mesh = obj.to_mesh()
        try:
            for vertex in mesh.vertices:
                for axis, value in enumerate(obj.matrix_world @ vertex.co * scale):
                    lower[axis] = min(lower[axis], value)
                    upper[axis] = max(upper[axis], value)
        finally:
            obj.to_mesh_clear()

    # OBJ references disk textures. Material images bundled into the .blend
    # need files alongside the exported mesh.
    for image in bpy.data.images:
        if image.packed_file is None or not image.filepath:
            continue
        suffix = Path(image.filepath.replace("\\", "/")).suffix
        data = image.packed_file.data
        texture = destination.parent / f"{sha256(data).hexdigest()[:12]}{suffix}"
        texture.write_bytes(data)
        image.filepath = str(texture)

    bpy.ops.wm.obj_export(
        filepath=str(destination),
        export_selected_objects=True,
        global_scale=scale,
        forward_axis="Y",
        up_axis="Z",
        export_triangulated_mesh=True,
        path_mode="STRIP",
    )
    destination.with_suffix(".json").write_text(json.dumps([lower, upper]))


if __name__ == "__main__":
    main()
