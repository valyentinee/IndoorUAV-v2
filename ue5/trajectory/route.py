"""Example policy: triangular or trapezoidal speed and yaw-rate references."""
import csv
from itertools import groupby
import math
import re


def load_route(path, merge=False):
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 2:
        raise ValueError("Need at least two poses")
    if merge:
        if rows[0].get("action") != "start":
            raise ValueError("--merge requires start followed by incoming action labels")

        def kind(row):
            action = row["action"].strip().lower()
            if not action or action in ("start", "stop"):
                raise ValueError("Use the original, not shifted annotation CSV")
            # Dataset and paper spellings: forward0.15, forward_0.50m.
            if re.fullmatch(r"forward_?[0-9]+(?:\.[0-9]+)?m?", action):
                return "forward"
            return action

        rows = [rows[0]] + [list(run)[-1] for _, run in groupby(rows[1:], kind)]
    points = []
    for row in rows:
        x, y, z, heading = (float(row[k]) for k in ("x", "y", "z", "yaw_deg"))
        if not all(map(math.isfinite, (x, y, z, heading))):
            raise ValueError("Non-finite waypoint")
        points.append((z, x, y, math.remainder(90 - heading, 360)))
    return points


class Profile:
    """Rest-to-rest reference. No cruise when distance <= limit**2 / accel."""

    def __init__(self, distance, limit, accel):
        self.accel, self.distance = accel, distance
        self.ramp = min(limit / accel, math.sqrt(distance / accel))
        self.peak = accel * self.ramp
        self.brake = max(self.ramp, distance / self.peak) if distance else 0
        self.end = self.ramp + self.brake

    def at(self, t):
        if t <= self.ramp:
            return 0.5*self.accel*t*t, self.accel*t
        if t <= self.brake:
            return self.peak*(t - self.ramp/2), self.peak
        remaining = max(0, self.end - t)
        return self.distance - 0.5*self.accel*remaining**2, self.accel*remaining


def commands(points, cfg):
    """Replace this policy to change how waypoints are flown, not how poses are logged."""
    for key, value in cfg.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(key)
    for a, b in zip(points, points[1:]):
        dn, de, dd = (b[i]-a[i] for i in range(3))
        distance = math.hypot(dn, de, dd)
        h = math.radians(a[3])
        # Classify displacement in the starting body frame. Commands below
        # remain in world NED; a lateral move need not be east or west.
        forward = dn*math.cos(h) + de*math.sin(h)
        lateral = de*math.cos(h) - dn*math.sin(h)
        speed = cfg["lateral_mps"] if abs(lateral) > abs(forward) else cfg["forward_mps"]
        if abs(dd) > max(abs(forward), abs(lateral)):
            speed = cfg["vertical_mps"]
        angle = math.radians(math.remainder(b[3] - a[3], 360))
        line = Profile(distance, min(speed, cfg["max_mps"]), cfg["accel_mps2"])
        turn = Profile(abs(angle), math.radians(cfg["yaw_dps"]),
                       math.radians(cfg["yaw_accel_dps2"]))
        # Split at profile corners so midpoint integration is exact for velocities.
        t = 0
        for boundary in sorted({p for s in (line, turn) for p in (s.ramp, s.brake, s.end)}):
            while boundary - t > 1e-9:
                dt = min(cfg["command_s"], boundary-t)
                progress, v = line.at(t + dt/2)
                _, rate = turn.at(t + dt/2)
                scale = 1 / distance if distance else 0
                yield dict(v_north=dn*v*scale, v_east=de*v*scale, z=a[2]+dd*progress*scale,
                           duration=dt, yaw_is_rate=True, yaw=math.copysign(rate, angle))
                t += dt
            t = boundary
