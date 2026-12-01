"""Start Gazebo and ROS processes for a generated demo directory."""

from pathlib import Path

import yaml
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    ExecuteProcess,
    IncludeLaunchDescription,
    OpaqueFunction,
    Shutdown,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def _launch(context) -> list:
    directory = Path(LaunchConfiguration("directory").perform(context))
    live = LaunchConfiguration("live").perform(context) == "true"
    settings = yaml.safe_load((directory / "runtime.yaml").read_text())
    sim_time = {"use_sim_time": True}
    actions = [
        ExecuteProcess(
            cmd=[
                "gz",
                "sim",
                "-r",
                "-s",
                "--headless-rendering",
                str(directory / "world.sdf"),
            ],
            output="screen",
            on_exit=[Shutdown(reason="Gazebo server exited")],
        ),
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            parameters=[sim_time, {"config_file": str(directory / "bridge.yaml")}],
        ),
    ]
    pose_flags = (
        "--x",
        "--y",
        "--z",
        "--roll",
        "--pitch",
        "--yaw",
        "--frame-id",
        "--child-frame-id",
    )
    for transform in settings["transforms"]:
        tf_args = [
            item
            for flag, value in zip(pose_flags, transform, strict=True)
            for item in (flag, str(value))
        ]
        actions.append(
            Node(
                package="tf2_ros",
                executable="static_transform_publisher",
                arguments=tf_args,
            )
        )

    if live:
        share = Path(FindPackageShare("yolo_bringup").perform(context))
        actions.extend(
            [
                IncludeLaunchDescription(
                    PythonLaunchDescriptionSource(str(share / "launch/yolo.launch.py")),
                    launch_arguments={
                        "params_file": str(directory / "yolo.yaml"),
                        "namespace": settings["namespace"],
                    }.items(),
                ),
                ExecuteProcess(cmd=["gz", "sim", "-g"], output="screen"),
                Node(
                    package="rviz2",
                    executable="rviz2",
                    arguments=["-d", str(directory / "inspection.rviz")],
                    parameters=[sim_time],
                    output="screen",
                ),
            ]
        )
    return actions


def generate_launch_description() -> LaunchDescription:
    """Load resolved per-demo parameters and launch the requested mode."""
    return LaunchDescription(
        [
            DeclareLaunchArgument("directory"),
            DeclareLaunchArgument("live", default_value="true"),
            OpaqueFunction(function=_launch),
        ]
    )
