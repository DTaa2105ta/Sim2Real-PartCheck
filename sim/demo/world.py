"""Write the rig and placed assets as SDFormat 1.10."""

from pathlib import Path
from xml.etree import ElementTree as ET

from .config import Common
from .scene import Placement


def node(
    parent: ET.Element, tag: str, value: object = None, **attrs: str
) -> ET.Element:
    """Append an SDF element with optional scalar or vector content."""
    element = ET.SubElement(parent, tag, attrs)
    if isinstance(value, (tuple, list)):
        element.text = " ".join(str(item) for item in value)
    elif value is not None:
        element.text = str(value)
    return element


def _rig_box(model: ET.Element, name: str, xyz: tuple, size: tuple) -> None:
    link = node(model, "link", name=name)
    node(link, "pose", (*xyz, 0, 0, 0))
    for tag in ("collision", "visual"):
        box = node(node(node(link, tag, name=tag), "geometry"), "box")
        node(box, "size", size)


def _rig(world: ET.Element, config: Common) -> None:
    model = node(world, "model", name=config.table_frame)
    node(model, "static", "true")
    top = node(model, "link", name="surface")
    node(top, "pose", (0, 0, -config.table[2] / 2, 0, 0, 0))
    visual = node(top, "visual", name="tabletop")
    node(node(node(visual, "geometry"), "box"), "size", config.table)
    material = node(visual, "material")
    surface = config.table_material
    node(material, "ambient", surface.ambient)
    node(material, "diffuse", surface.diffuse)
    node(material, "specular", surface.specular)
    metal = node(node(material, "pbr"), "metal")
    node(metal, "metalness", surface.metalness)
    node(metal, "roughness", surface.roughness)
    for piece in config.rig:
        _rig_box(model, piece.name, piece.xyz, piece.size)

    spec = config.camera
    link = node(model, "link", name=config.camera_frame)
    sensor = node(link, "sensor", name="rgbd", type="rgbd_camera")
    node(sensor, "pose", (*spec.xyz, *spec.rpy))
    node(sensor, "topic", config.gz_camera)
    node(sensor, "always_on", "true")
    node(sensor, "update_rate", spec.rate)
    camera = node(sensor, "camera")
    node(camera, "horizontal_fov", spec.hfov)
    image = node(camera, "image")
    node(image, "width", spec.width)
    node(image, "height", spec.height)
    clip = node(camera, "clip")
    node(clip, "near", spec.near)
    node(clip, "far", spec.far)


def write_world(
    path: Path, name: str, config: Common, placements: list[Placement], records: dict
) -> None:
    """Write one standalone world with mesh URIs relative to Gazebo's resource path."""
    sdf = ET.Element("sdf", version="1.10")
    world = node(sdf, "world", name=name)
    for plugin in ("Physics", "SceneBroadcaster", "Sensors"):
        filename = {
            "Physics": "physics",
            "SceneBroadcaster": "scene-broadcaster",
            "Sensors": "sensors",
        }
        system = node(
            world,
            "plugin",
            filename=f"gz-sim-{filename[plugin]}-system",
            name=f"gz::sim::systems::{plugin}",
        )
        if plugin == "Sensors":
            node(system, "render_engine", "ogre2")
    gui = node(world, "gui")
    scene = node(gui, "plugin", filename="MinimalScene", name="3D View")
    properties = node(scene, "gz-gui")
    node(properties, "property", "docked", key="state", type="string")
    node(properties, "property", "false", key="showTitleBar", type="bool")
    node(scene, "engine", "ogre2")
    node(scene, "scene", "scene")
    node(scene, "camera_pose", config.gui_pose)
    for plugin in ("GzSceneManager", "InteractiveViewControl"):
        gui_plugin = node(gui, "plugin", filename=plugin, name=plugin)
        properties = node(gui_plugin, "gz-gui")
        node(properties, "property", "floating", key="state", type="string")
        node(properties, "property", 5, key="width", type="double")
        node(properties, "property", 5, key="height", type="double")
        node(properties, "property", "false", key="showTitleBar", type="bool")

    if config.environment is not None:
        scene = node(world, "scene")
        node(scene, "ambient", config.environment.ambient)
        node(scene, "background", config.environment.background)
        node(scene, "shadows", str(config.environment.shadows).lower())
    for source in config.lights:
        light = node(world, "light", name=source.name, type="directional")
        node(light, "direction", source.direction)
        node(light, "intensity", source.intensity)
        node(light, "specular", source.specular)
        node(light, "cast_shadows", str(source.cast_shadows).lower())
    _rig(world, config)

    for placement in placements:
        part = placement.part
        model = node(world, "model", name=part.name)
        node(model, "static", "true")
        node(
            model,
            "pose",
            (placement.x, placement.y, part.size[2] / 2, 0, 0, placement.yaw),
        )
        link = node(model, "link", name="body")
        visual = node(link, "visual", name="mesh")
        node(visual, "pose", (*records[part.name]["offset"], 0, 0, 0))
        mesh = node(node(visual, "geometry"), "mesh")
        node(mesh, "uri", f"file:///demo/meshes/{part.name}/{part.name}.obj")

    ET.indent(sdf)
    ET.ElementTree(sdf).write(path, encoding="utf-8", xml_declaration=True)
