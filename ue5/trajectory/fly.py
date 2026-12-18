"""Fly a single example with Project AirSim; never interpolate recorded poses."""
import argparse
import asyncio
import inspect
import math
from pathlib import Path
from time import monotonic

from environment.common import connect, connect_args, read, record, save, unpack, yaw
from .route import commands, load_route


HERE = Path(__file__).resolve().parent


class Collision(Exception):
    pass


async def fly(client, world, drone, start, cfg, plan, samples, events):
    n, e, d, heading = start
    heading = math.radians(heading)
    period = 1 / cfg["sample_hz"]
    # Gate recording independently of physics ticks and velocity commands.
    epoch = None
    due = 0

    def pose_callback(_, pose):
        nonlocal due
        start_time = epoch
        if start_time is None or events:
            return
        elapsed = monotonic() - start_time
        if elapsed >= due:
            samples.append({"phase": "path", "elapsed_s": elapsed,
                            "ground_truth_pose": record(*unpack(pose))})
            due = (math.floor(elapsed / period) + 1) * period

    def collision_callback(_, info):
        if not events and (not isinstance(info, dict) or info.get("has_collided", True)):
            events.append(info if isinstance(info, dict) else {"message": str(info)})

    def check():
        if events:
            raise Collision

    async def send(resume=False, **kw):
        check()
        task = await drone.move_by_velocity_z_async(**kw)
        if resume and world.is_paused():
            world.resume()
        result = await task if inspect.isawaitable(task) else task
        check()
        if result is False:
            raise RuntimeError("Velocity command rejected")

    client.subscribe(drone.robot_info["actual_pose"], pose_callback)
    client.subscribe(drone.robot_info["collision_info"], collision_callback)
    if drone.enable_api_control() is False or drone.arm() is False:
        raise RuntimeError("Could not arm Drone1")
    # Queue a 5 cm lift before resuming the paused clock; negative D is up.
    await send(resume=True, v_north=0, v_east=0, z=d-0.05, duration=0.3,
               yaw_is_rate=False, yaw=heading)

    deadline = monotonic() + cfg["settle_timeout_s"]
    stable = None
    prev = None
    while monotonic() < deadline:
        check()
        pos, quat = unpack(drone.get_ground_truth_pose())
        h, now = yaw(quat), monotonic()
        close = (math.dist(pos, start[:3]) <= cfg["position_tol_m"] and
                 abs(math.degrees(math.remainder(heading-h, math.tau))) <= cfg["yaw_tol_deg"])
        # Require low measured drift (0.25 m/s, 15 deg/s), not just proximity.
        if prev and close and math.dist(pos, prev[0]) <= 0.25*(now-prev[2]) and (
                abs(math.degrees(math.remainder(h-prev[1], math.tau))) <= 15*(now-prev[2])):
            stable = stable or now
            if now - stable >= cfg["stable_s"]:
                break
        else:
            stable = None
        prev = pos, h, now
        vn, ve = 2*(n-pos[0]), 2*(e-pos[1])
        cap = cfg["settle_max_mps"]
        factor = cap / max(cap, math.hypot(vn, ve))
        await send(v_north=vn*factor, v_east=ve*factor, z=d,
                   duration=cfg["command_s"], yaw_is_rate=False, yaw=heading)
    else:
        raise TimeoutError("Unstable start; check clearance, coordinates and vehicle settings")

    epoch = monotonic()
    try:
        for cmd in plan:
            await send(**cmd)
    finally:
        epoch = None  # do not record shutdown or a post-path hover
    check()
    if not samples:
        raise RuntimeError("No actual_pose messages received")


async def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--config", type=Path, default=HERE / "flight.json")
    p.add_argument("--robot", type=Path, default=HERE / "quad.jsonc")
    p.add_argument("--merge", action="store_true")
    p.add_argument("--plan-only", action="store_true")
    connect_args(p)
    args = p.parse_args()
    cfg = read(args.config)
    points = load_route(args.csv, args.merge)
    plan = list(commands(points, cfg))
    if not plan:
        p.error("No motion")
    args.out.mkdir(parents=True, exist_ok=False)
    save(args.out / "flight_plan.json", dict(config=cfg, ned_deg=points, commands=plan))
    if args.plan_only:
        print(f"{len(points)} points -> {len(plan)} commands; no simulation")
        return
    samples, events = [], []
    client, world, drone = connect(args, points[0], read(args.robot), True)
    status = "failed"
    try:
        await fly(client, world, drone, points[0], cfg, plan, samples, events)
        status = "completed"
    except Collision:
        status = "collision"
    finally:
        try:
            world.pause()
        finally:
            client.disconnect()
            if events:
                status = "collision"
            save(args.out / "pose_samples.json", samples)
            save(args.out / "collision_events.json", events)
            elapsed = samples[-1]["elapsed_s"] - samples[0]["elapsed_s"] if samples else 0
            summary = dict(status=status, samples=len(samples),
                           measured_hz=(len(samples)-1)/elapsed if elapsed else None)
            save(args.out / "route_summary.json", summary)
            print(summary)


if __name__ == "__main__":
    asyncio.run(main())
