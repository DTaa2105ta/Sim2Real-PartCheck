"""Run one generated scene in the existing Jazzy container."""

import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from .config import Common

ROS_SETUP = "source /root/ros2_ws/install/setup.bash && exec"


def docker_args(config: Common) -> list[str]:
    """Use the same read-only asset mount for SDF checks and live runs."""
    return [
        "docker",
        "run",
        "--rm",
        "--init",
        "--mount",
        f"type=bind,src={config.workspace.resolve()},dst=/demo,readonly",
    ]


def validate(config: Common, name: str) -> None:
    """Validate the SDF with the renderer's SDFormat version."""
    subprocess.run(
        [
            *docker_args(config),
            config.image,
            "bash",
            "-c",
            f"{ROS_SETUP} gz sdf -k /demo/{name}/world.sdf",
        ],
        check=True,
    )


def run(config: Common, name: str, *, live: bool) -> None:
    """Launch a live GUI or capture one RGB image from an isolated simulator."""
    container = f"partcheck-{name.replace('_', '-')}"
    args = [
        *docker_args(config),
        "--name",
        container,
        "--env",
        "ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST",
        "--mount",
        f"type=bind,src={Path('sim/demo').resolve()},dst=/launcher,readonly",
    ]
    if live:
        if not os.environ.get("DISPLAY"):
            raise ValueError("DISPLAY is required for the Gazebo and RViz windows")
        args.extend(
            [
                "--env",
                "DISPLAY",
                "--mount",
                "type=bind,src=/tmp/.X11-unix,dst=/tmp/.X11-unix,readonly",
                "--mount",
                f"type=bind,src={config.model.resolve()},dst=/models/best.onnx,readonly",
            ]
        )
    else:
        args.append("--detach")

    command = [
        *args,
        config.image,
        "bash",
        "-c",
        (
            f"{ROS_SETUP} ros2 launch /launcher/launch_demo.py directory:=/demo/{name} "
            f"live:={str(live).lower()}"
        ),
    ]
    subprocess.run(command, check=True)
    if live:
        return

    try:
        _capture(config, name, container)
    finally:
        subprocess.run(["docker", "stop", "--signal", "SIGINT", container], check=True)


def _capture(config: Common, name: str, container: str) -> None:
    # image_saver writes on each received frame. Wait for a completed file
    # and copy it out before shutting down the temporary container.
    command = (
        f'{ROS_SETUP} ros2 run image_view image_saver --ros-args -r image:="$1" '
        "-p save_all_image:=true -p filename_format:=/tmp/demo-%04i.png"
    )
    subprocess.run(
        ["docker", "exec", "-d", container, "bash", "-ec", command, "_", config.rgb],
        check=True,
    )
    sample = f"/tmp/demo-{config.sample_frame:04d}.png"
    following = f"/tmp/demo-{config.sample_frame + 1:04d}.png"
    subprocess.run(
        [
            "docker",
            "exec",
            container,
            "timeout",
            str(config.timeout),
            "bash",
            "-ec",
            'until test -s "$1"; do sleep 0.2; done',
            "_",
            following,
        ],
        check=True,
    )
    with TemporaryDirectory(dir=config.workspace / name) as temporary:
        image = Path(temporary) / "rgb.png"
        subprocess.run(["docker", "cp", f"{container}:{sample}", image], check=True)
        with Image.open(image) as captured:
            captured.load()
            if captured.size != (config.camera.width, config.camera.height):
                raise ValueError(
                    f"{name}: RGB sample does not match configured resolution"
                )
            if all(low == high for low, high in captured.convert("RGB").getextrema()):
                raise ValueError(f"{name}: Gazebo returned a uniform RGB frame")
        image.replace(config.workspace / name / "rgb.png")
