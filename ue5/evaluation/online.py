"""Synchronous observe -> infer -> SetPose loop for one episode."""
import argparse
import base64
import json
import math
from pathlib import Path
import time
from urllib.request import Request, urlopen

from environment.common import CAMERA, camera_config, connect, connect_args, read, record, save, unpack


def multiply(a, b):
    x, y, z, w = a
    i, j, k, r = b
    return (w*i+x*r+y*k-z*j, w*j-x*k+y*r+z*i, w*k+x*j-y*i+z*r, w*r-x*i-y*j-z*k)


def apply_delta(pose, action):
    if len(action) != 6 or not all(map(math.isfinite, action)):
        raise ValueError("Expected [forward,right,down,roll,pitch,yaw]")
    p, q = unpack(pose)
    shift = multiply(multiply(q, (*action[:3], 0)), (-q[0], -q[1], -q[2], q[3]))
    # Postmultiply by Rz(yaw) Ry(pitch) Rx(roll) in the current body frame.
    for axis in (2, 1, 0):
        half = math.radians(action[3+axis]) / 2
        v = [0, 0, 0, math.cos(half)]
        v[axis] = math.sin(half)
        q = multiply(q, v)
    return record([p[i]+shift[i] for i in range(3)], q)


def observer(cfg):
    robot = read(Path(__file__).with_name("observer.jsonc"))
    settings = robot["sensors"][0]["capture-settings"][0]
    settings.update(width=cfg["width"], height=cfg["height"])
    settings["fov-degrees"] = cfg["fov_deg"]
    settings["target-gamma"] = cfg["gamma"]
    return robot


def move(world, drone, target, reset=False):
    from projectairsim.types import Pose
    p, q = unpack(target)
    pose = Pose({"translation": dict(zip("xyz", p)), "rotation": dict(zip("xyzw", q))})
    if reset:
        world.set_object_pose("Drone1", pose, teleport=True)
    elif not drone.set_pose(pose):
        raise RuntimeError("SetPose rejected")
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        actual, rot = unpack(world.get_object_pose("Drone1"))
        dot = abs(sum(a*b for a, b in zip(q, rot)))
        if math.dist(p, actual) < 0.002 and dot >= math.cos(math.radians(0.25)/2):
            return
        time.sleep(0.02)
    raise RuntimeError(f"Pose blocked or not reached: target={p}, actual={actual}")


def observe(drone, cfg):
    import cv2
    from projectairsim.types import ImageType
    from projectairsim.utils import unpack_image
    images = drone.get_images("FirstPersonCamera", [ImageType.SCENE])
    bgr = unpack_image(images[ImageType.SCENE])
    if bgr.shape != (cfg["height"], cfg["width"], 3):
        raise ValueError(f"Unexpected camera shape {bgr.shape}")
    ok, data = cv2.imencode(".png", bgr)
    if not ok:
        raise RuntimeError("PNG encoding failed")
    return data.tobytes(), bool(bgr.any())


def infer(url, step, instruction, pose, png):
    msg = dict(step=step, instruction=instruction, pose=pose,
               png=base64.b64encode(png).decode("ascii"))
    req = Request(url, data=json.dumps(msg, allow_nan=False).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def episode(args, world, drone, cfg, start):
    move(world, drone, start, reset=True)
    for _ in range(cfg["warmup_frames"]):
        observe(drone, cfg)
    for step in range(args.limit + 1):
        png, nonblack = observe(drone, cfg)
        if step == 0 and not nonblack:
            raise RuntimeError("Black first frame; check -IndoorPose, RHI and camera location")
        actual = record(*unpack(world.get_object_pose("Drone1")))
        stem = f"{step:05d}"
        with (args.out / (stem + ".png")).open("xb") as f:
            f.write(png)
        if step == args.limit:
            save(args.out / (stem + ".json"), dict(pose=actual, limit=True))
            return "limit"
        reply = infer(args.policy, step, args.instruction, actual, png)
        save(args.out / (stem + ".json"), dict(pose=actual, reply=reply))
        if reply.get("stop") is True:
            return "stop"
        target = reply["pose"] if "pose" in reply else apply_delta(actual, reply["delta"])
        move(world, drone, target)


def main():
    p = argparse.ArgumentParser()
    connect_args(p)
    p.add_argument("--start", type=float, nargs=4, required=True, metavar=("N","E","D","YAW"))
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--policy", default="http://127.0.0.1:8080/step")
    p.add_argument("--limit", type=int, default=16)
    p.add_argument("--camera", type=Path, default=CAMERA)
    p.add_argument("--instruction", default="Fly forward 15 cm, turn right 15 degrees and stop.")
    a = p.parse_args()
    if a.limit < 1 or not all(map(math.isfinite, a.start)):
        p.error("Invalid step limit or start pose")
    cfg = camera_config(a.camera)
    start = apply_delta(record(a.start[:3], [0, 0, 0, 1]), [0]*5 + [a.start[3]])
    a.out.mkdir(parents=True, exist_ok=False)
    client, world, drone = connect(a, a.start, observer(cfg), False)
    try:
        print(episode(a, world, drone, cfg, start))
    finally:
        client.disconnect()


if __name__ == "__main__":
    main()
