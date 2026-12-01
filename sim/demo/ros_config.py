"""Write the bridge, YOLO, TF and RViz settings for a generated world."""

from math import pi
from pathlib import Path

import yaml

from .config import Common


def write_ros(directory: Path, config: Common) -> None:
    """Keep the demo's frame and topic settings consistent across packages."""
    entries = [
        (config.rgb, "image", "sensor_msgs/msg/Image", "Image", config.optical_frame),
        (
            config.depth,
            "depth_image",
            "sensor_msgs/msg/Image",
            "Image",
            config.optical_frame,
        ),
        (
            config.camera_info,
            "camera_info",
            "sensor_msgs/msg/CameraInfo",
            "CameraInfo",
            config.optical_frame,
        ),
        (
            config.points,
            "points",
            "sensor_msgs/msg/PointCloud2",
            "PointCloudPacked",
            config.camera_frame,
        ),
    ]
    bridge = [
        {
            "ros_topic_name": ros,
            "gz_topic_name": f"{config.gz_camera}/{suffix}",
            "ros_type_name": ros_type,
            "gz_type_name": f"gz.msgs.{gz_type}",
            "direction": "GZ_TO_ROS",
            "frame_id": frame,
        }
        for ros, suffix, ros_type, gz_type, frame in entries
    ]
    bridge[-1].update(lazy=True, qos_profile="SENSOR_DATA")
    bridge.append(
        {
            "ros_topic_name": config.clock,
            "gz_topic_name": config.clock,
            "ros_type_name": "rosgraph_msgs/msg/Clock",
            "gz_type_name": "gz.msgs.Clock",
            "direction": "GZ_TO_ROS",
            "qos_profile": "CLOCK",
        }
    )
    namespace = config.yolo_namespace
    camera = config.yolo_camera
    yolo = {
        f"/{namespace}/yolo_node": {
            "ros__parameters": {
                "use_sim_time": True,
                "plugins": ["detection", "detection3d", "debug"],
                "cameras": [camera],
                camera: {
                    "rgb": {"topic": config.rgb, "reliability": 1},
                    "depth": {
                        "topic": config.depth,
                        "info_topic": config.camera_info,
                        "reliability": 1,
                    },
                },
                "detection": {
                    "plugin": "yolo_ros/DetectionPlugin",
                    "provider": "cpu",
                    "device": "cpu",
                    "model": {"path": "/models/best.onnx"},
                    "inference": {"threshold": config.confidence, "iou": config.iou},
                },
                "detection3d": {
                    "plugin": "yolo_ros/Detect3DPlugin",
                    "target_frame": config.table_frame,
                },
                "debug": {
                    "plugin": "yolo_ros/DebugPlugin",
                    "marker_lifetime": config.marker_lifetime,
                },
            }
        }
    }
    rviz = yaml.safe_load(
        (Path(__file__).parents[1] / "config/demos/inspection.rviz").read_text()
    )
    manager = rviz["Visualization Manager"]
    manager["Global Options"]["Fixed Frame"] = config.table_frame
    manager["Views"]["Current"]["Target Frame"] = config.table_frame
    for display, topic in zip(
        manager["Displays"][2:],
        (config.rgb, config.points, f"/{namespace}/{camera}/debug_bb_markers"),
        strict=True,
    ):
        display["Topic"]["Value"] = topic

    transforms = [
        [
            *config.camera.xyz,
            *config.camera.rpy,
            config.table_frame,
            config.camera_frame,
        ],
        [0, 0, 0, -pi / 2, 0, -pi / 2, config.camera_frame, config.optical_frame],
    ]
    for name, value in (
        ("bridge.yaml", bridge),
        ("yolo.yaml", yolo),
        ("inspection.rviz", rviz),
        ("runtime.yaml", {"transforms": transforms, "namespace": namespace}),
    ):
        (directory / name).write_text(yaml.safe_dump(value, sort_keys=False))
