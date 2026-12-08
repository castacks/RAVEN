"""Load AirStack's scene generator and preserve the authored USD spawn pose."""

import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import sys
from xml.etree import ElementTree as ET


def xyz(values):
    return " ".join(f"{value:.9g}" for value in values)


def frd(flu):
    x, y, z = flu
    return xyz((x, -y, -z))


def configure_iris(config, rig):
    def mesh(part):
        name = f"Iris{part}"
        return {"type": "unreal_mesh", "name": f"/Game/Iris/{name}/StaticMeshes/SM_{name}.SM_{name}"}

    for link in config["links"]:
        if link["name"] == "Frame":
            link["visual"]["geometry"] = mesh("Body")
        elif link["name"].startswith("Prop_"):
            rotor = link["name"].removeprefix("Prop_")
            link["visual"] = {
                "geometry": mesh(rotor),
                "origin": {"xyz": frd(rig["rotor_centers_flu_m"][rotor]), "rpy-deg": "0 0 0"},
            }
    for sensor in config["sensors"]:
        name = sensor["id"]
        if name in ("front_left", "front_right"):
            sensor["origin"]["xyz"] = frd(rig["camera_centers_flu_m"][name.removeprefix("front_")])
        elif name == "ouster":
            sensor["origin"] = {
                "xyz": frd(rig["lidar_center_flu_m"]),
                "rpy-deg": xyz((0, 0, -rig["lidar_yaw_flu_deg"])),
            }


def write_iris_description(airstack, output, rig, model_path):
    urdf = (airstack / "common/ros_packages/robot_descriptions/iris_with_sensors_description"
            / "urdf/iris_with_sensors.pegasus.robot.urdf")
    description = ET.parse(urdf)
    for joint in description.findall("joint"):
        frame = joint.find("child").get("link")
        if frame in ("camera_left", "camera_right"):
            translation = rig["camera_centers_flu_m"][frame.removeprefix("camera_")]
            rotation = (-math.pi / 2, 0, -math.pi / 2)
        elif frame == "lidar":
            translation = rig["lidar_center_flu_m"]
            rotation = (0, 0, math.radians(rig["lidar_yaw_flu_deg"]))
        else:
            continue
        joint.find("parent").set("link", "base_link")
        origin = joint.find("origin")
        origin.set("xyz", xyz(translation))
        origin.set("rpy", xyz(rotation))
    description.write(output / "iris.urdf", encoding="utf-8", xml_declaration=True)

    index = output / "share/ament_index/resource_index/packages"
    index.mkdir(parents=True, exist_ok=True)
    (index / "raven_iris").touch()
    share = output / "share/raven_iris"
    share.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(model_path, share / "iris.glb")


def main():
    state = Path(sys.argv[1])
    package = Path(sys.argv[2])
    rig = json.loads((package / "iris-rig.json").read_text())
    spec = importlib.util.spec_from_file_location(
        "airstack_generate_scene", state / "support/config/generate_scene.py"
    )
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)
    x, y, z = (float(os.environ[f"DRONE_{axis}"]) for axis in "XYZ")
    qx, qy, qz, qw = (float(os.environ[f"DRONE_Q{axis}"]) for axis in "XYZW")
    length = math.sqrt(qx*qx + qy*qy + qz*qz + qw*qw)
    if not math.isfinite(length) or length <= 0 or not all(map(math.isfinite, (x, y, z))):
        raise ValueError("The spawn pose must be finite and have a nonzero quaternion.")
    qx, qy, qz, qw = (value / length for value in (qx, qy, qz, qw))
    roll = math.atan2(2 * (qw*qx + qy*qz), 1 - 2 * (qx*qx + qy*qy))
    pitch = math.asin(max(-1, min(1, 2 * (qw*qy - qz*qx))))
    yaw = math.atan2(2 * (qw*qz + qx*qy), 1 - 2 * (qy*qy + qz*qz))

    # USD Z-up -> Unreal reflects Y; the AirSim world then points Z down.
    scene_name = os.environ.get("RAVEN_AIRSIM_SCENE", "ConstructionSite")
    env = dict(os.environ, PROJECT_AIRSIM_ENV=scene_name, NUM_ROBOTS="1",
               PROJECT_AIRSIM_SPAWN_ORIGIN=f"{x},{-y},{-z}", PROJECT_AIRSIM_CHASE_CAM="true")
    # Use the ZED lens intrinsics and the Ouster model's scan envelope.
    for key, value in {
        "CAM_FOV": str(rig["camera_horizontal_fov_deg"]),
        "CAM_Y": str(rig["camera_centers_flu_m"]["left"][1]),
        "LIDAR_RANGE": "120",
        "LIDAR_VFOV_UPPER": "20.93",
        "LIDAR_VFOV_LOWER": "-21.48",
        "CHASE_WIDTH": "640",
        "CHASE_HEIGHT": "360",
        "CHASE_RATE": "15",
    }.items():
        env.setdefault(f"PROJECT_AIRSIM_{key}", value)
    output = state / "generated"
    airstack = Path(os.environ["AIRSTACK_DIR"])
    generator.generate(env, output, airstack)
    scene_file = output / "scene_airstack.jsonc"
    scene = json.loads(scene_file.read_text())
    scene["actors"][0]["origin"]["rpy-deg"] = " ".join(
        str(math.degrees(value)) for value in (roll, -pitch, -yaw)
    )
    configure_iris(scene["actors"][0]["robot-config"], rig)
    scene_file.write_text(json.dumps(scene, indent=2) + "\n")
    metadata_file = output / "airstack_meta.json"
    metadata = json.loads(metadata_file.read_text())
    for stream in metadata["robots"][0]["streams"]:
        if stream["kind"] == "lidar":
            stream["frame_id"] = "lidar"
    metadata_file.write_text(json.dumps(metadata, indent=2) + "\n")
    write_iris_description(airstack, output, rig, package / "iris.glb")


if __name__ == "__main__":
    main()
