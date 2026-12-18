"""Shared wire format: absolute world NED metres and body-to-world xyzw."""
import json
import math
from pathlib import Path

CAMERA = Path(__file__).resolve().with_name("camera.json")
QUERIES = CAMERA.parent / "Saved" / "IndoorQueries"


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(obj, f, indent=2, allow_nan=False)


def camera_config(path):
    c = read(path)
    for key in ("width", "height", "warmup_frames"):
        if type(c[key]) is not int or c[key] < (0 if key == "warmup_frames" else 1):
            raise ValueError(key)
    if not (0 < c["fov_deg"] < 180 and 0 < c["gamma"] < math.inf):
        raise ValueError("Invalid horizontal FOV or gamma")
    return c


def unpack(pose):
    p = pose.get("position") or pose["translation"]
    q = pose.get("orientation") or pose["rotation"]
    xyz = tuple(float(p[k]) for k in "xyz")
    quat = tuple(float(q[k]) for k in "xyzw")
    norm = math.hypot(*quat)
    if not all(map(math.isfinite, (*xyz, norm))) or norm < 1e-9:
        raise ValueError("Invalid pose")
    return xyz, tuple(v / norm for v in quat)


def record(xyz, quat):
    return {"position": dict(zip("xyz", xyz)), "orientation": dict(zip("xyzw", quat))}


def yaw(q):
    x, y, z, w = q
    return math.atan2(2 * (w*z + x*y), 1 - 2 * (y*y + z*z))


def ue_transform(pose):
    """Reflect world Z and the quaternion's axial components; UE lengths are cm."""
    (n, e, d), (x, y, z, w) = unpack(pose)
    return (100*n, 100*e, -100*d), (-x, -y, z, w)


def path_samples(rows):
    for i, row in enumerate(rows):
        if row["phase"] == "path":
            yield i, row, ue_transform(row["ground_truth_pose"])


def scene_config(start, physics):
    """The CLI loads the UE map. This config only describes the robot and clock."""
    n, e, d, heading = start
    return {
        "id": "indoor_flight" if physics else "indoor_pose",
        "actors": [{
            "type": "robot", "name": "Drone1", "start-landed": physics,
            "origin": {"xyz": f"{n} {e} {d}", "rpy-deg": f"0 0 {heading}"},
            "robot-config": "robot.jsonc",
        }],
        "clock": {"type": "steppable", "step-ns": 5000000,
                  "real-time-update-rate": 5000000, "pause-on-start": physics},
        # Geographic reference for the simulator, not a world-space map offset.
        "home-geo-point": {"latitude": 47.641468, "longitude": -122.140165, "altitude": 122.0},
    }


def connect_args(parser):
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--topic", type=int, default=8989)
    parser.add_argument("--service", type=int, default=8990)


def connect(args, start, robot, physics):
    from projectairsim.client import ProjectAirSimClient
    from projectairsim.drone import Drone
    from projectairsim.world import World

    save(args.out / "robot.jsonc", robot)
    save(args.out / "scene.jsonc", scene_config(start, physics))
    client = ProjectAirSimClient(args.host, args.topic, args.service)
    client.connect()
    try:
        world = World(client, "scene.jsonc", delay_after_load_sec=2,
                      sim_config_path=str(args.out.resolve()))
        return client, world, Drone(client, world, "Drone1")
    except BaseException:
        client.disconnect()
        raise
