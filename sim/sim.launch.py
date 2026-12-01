from math import pi
from pathlib import Path

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    IncludeLaunchDescription,
    Shutdown,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description() -> LaunchDescription:
    """Start the simulated camera and optionally run YOLO on its images."""
    sim_dir = Path(__file__).resolve().parent
    world = PathJoinSubstitution(
        [str(sim_dir), "worlds", [LaunchConfiguration("world"), ".sdf"]]
    )
    bridge_config = {"config_file": str(sim_dir / "config/bridge.yaml")}
    sim_time = {"use_sim_time": True}
    # Optical +Z points down toward the table surface.
    tf_pose = ["--z", "0.45", "--roll", str(pi)]
    tf_frames = ["--frame-id", "table", "--child-frame-id", "camera_optical_frame"]
    return LaunchDescription(
        [
            DeclareLaunchArgument("world", default_value="layout00"),
            DeclareLaunchArgument("detect", default_value="false"),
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
            IncludeLaunchDescription(
                PythonLaunchDescriptionSource(
                    PathJoinSubstitution(
                        [FindPackageShare("yolo_bringup"), "launch", "yolo.launch.py"]
                    )
                ),
                launch_arguments={
                    "params_file": str(sim_dir / "config/yolo.yaml")
                }.items(),
                condition=IfCondition(LaunchConfiguration("detect")),
            ),
        ]
    )
