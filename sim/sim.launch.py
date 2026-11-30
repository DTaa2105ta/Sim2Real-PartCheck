from math import pi
from pathlib import Path

from launch import LaunchDescription
from launch.actions import ExecuteProcess, Shutdown
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    """Start Gazebo's camera, the ROS bridge, and the camera transform."""
    sim_dir = Path(__file__).resolve().parent
    world = str(sim_dir / "worlds/layout00.sdf")
    bridge_config = {"config_file": str(sim_dir / "config/bridge.yaml")}
    sim_time = {"use_sim_time": True}
    # Optical +Z points down toward the table surface.
    tf_pose = ["--z", "0.45", "--roll", str(pi)]
    tf_frames = ["--frame-id", "table", "--child-frame-id", "camera_optical_frame"]
    return LaunchDescription(
        [
            ExecuteProcess(
                cmd=["gz", "sim", "-r", "-s", "--headless-rendering", world],
                output="screen",
                on_exit=[Shutdown(reason="Gazebo exited")],
            ),
            Node(
                package="ros_gz_bridge",
                executable="parameter_bridge",
                parameters=[sim_time, bridge_config],
            ),
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                parameters=[sim_time],
                arguments=tf_pose + tf_frames,
            ),
        ]
    )
