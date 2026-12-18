"""Bridge the UE evaluation API, the waypoint policy and the supervisor."""
from dataclasses import dataclass
import json
import math
from sys import float_info

import numpy as np


FIELDS = ("forward_m", "right_m", "up_m", "yaw_right_deg")
FALLBACK = {
    "forward0.15": (0.15, 0, 0, 0),
    "turnleft": (0, 0, 0, -15), "turnright": (0, 0, 0, 15),
    "left": (0, -0.25, 0, 0), "right": (0, 0.25, 0, 0),
    "up": (0, 0, 0.25, 0), "down": (0, 0, -0.25, 0),
}


def _ry(angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


@dataclass(frozen=True)
class Pose:
    """World north/east/down in metres and roll/pitch/yaw in radians."""
    north: float
    east: float
    down: float
    roll: float
    pitch: float
    yaw: float

    @classmethod
    def from_ned(cls, pose):
        p, q = pose["position"], pose["orientation"]
        xyz = [float(p[k]) for k in "xyz"]
        quat = [float(q[k]) for k in "xyzw"]
        norm = math.hypot(*quat)
        if not all(map(math.isfinite, (*xyz, norm))) or norm < 1e-9:
            raise ValueError("Invalid NED pose")
        x, y, z, w = (v / norm for v in quat)
        sin_pitch = 2 * (w*y - x*z)
        if abs(sin_pitch) > 0.999999:
            sign = math.copysign(1, sin_pitch)
            return cls(*xyz, 0, sign * math.pi / 2, -sign * 2 * math.atan2(x, w))
        return cls(*xyz, math.atan2(2*(w*x + y*z), 1 - 2*(x*x + y*y)),
                   math.asin(sin_pitch), math.atan2(2*(w*z + x*y), 1 - 2*(y*y + z*z)))

    def target(self, motion):
        """Apply one heading-relative endpoint, retaining the measured tilt."""
        f, r, up, turn = (motion[k] for k in FIELDS)
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        xyz = (self.north + c*f - s*r, self.east + s*f + c*r, self.down - up)
        half = (self.roll/2, self.pitch/2, (self.yaw + math.radians(turn))/2)
        cr, cp, cy = map(math.cos, half)
        sr, sp, sy = map(math.sin, half)
        q = (sr*cp*cy - cr*sp*sy, cr*sp*cy + sr*cp*sy,
             cr*cp*sy - sr*sp*cy, cr*cp*cy + sr*sp*sy)
        return {"position": dict(zip("xyz", xyz)), "orientation": dict(zip("xyzw", q))}

    def rotation(self, yaw):
        # Policy axes are right, down, forward. Keep the training Euler order.
        cr, sr = math.cos(-self.roll), math.sin(-self.roll)
        cp, sp = math.cos(-self.pitch), math.sin(-self.pitch)
        rx = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
        rz = np.array([[cr, -sr, 0], [sr, cr, 0], [0, 0, 1]])
        return _ry(yaw) @ rx @ rz

    def state_from(self, start):
        """Unnormalized seven-channel input relative to this subtask's start."""
        base = start.rotation(start.yaw).T
        xyz = base @ [self.east-start.east, self.down-start.down, self.north-start.north]
        rot = base @ self.rotation(self.yaw)
        pitch = math.asin(np.clip(-rot[1, 2], -1, 1))
        roll = math.atan2(rot[1, 0], rot[1, 1])
        yaw = -math.atan2(rot[0, 2], rot[2, 2])
        return np.array([*xyz, math.degrees(roll), math.degrees(pitch),
                         math.sin(yaw), math.cos(yaw)], dtype=np.float32)

    def propose(self, chunk):
        """Compose the first four increments, discarding roll/pitch at each step."""
        actions = np.asarray(chunk, dtype=np.float64)
        if actions.shape != (10, 6) or not np.isfinite(actions).all():
            raise ValueError("Expected ten finite 6-DoF increments in metres and degrees")
        shift = np.zeros(3)
        yaw = self.yaw
        for right, down, forward, _, _, yaw_left in actions[:4]:
            rotation = self.rotation(yaw)
            shift += rotation @ [right, down, forward]
            updated = rotation @ _ry(-math.radians(yaw_left))
            yaw = math.atan2(updated[0, 2], updated[2, 2])
        right, down, forward = _ry(-self.yaw) @ shift
        turn = (math.degrees(yaw - self.yaw) + 180) % 360 - 180
        return dict(zip(FIELDS, map(float, (forward, right, -down, turn))))


def _unique(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate correction field")
    return dict(pairs)


def review(reply, proposal):
    """Decode ES output into a decision label and the final local movement."""
    if reply == "stop":
        return "stop", None
    if reply == "agree":
        return "accept", proposal
    if reply in FALLBACK:
        return "replace", dict(zip(FIELDS, FALLBACK[reply]))

    correction = json.loads(reply, object_pairs_hook=_unique)
    if not isinstance(correction, dict) or set(correction) != set(FIELDS):
        raise ValueError("Supply exactly the four candidate fields")
    for key, old in proposal.items():
        new = correction[key]
        if type(new) not in (int, float) or not -float_info.max <= new <= float_info.max:
            raise ValueError(f"{key} must be a finite number")
        limit = 0.4 * abs(old) if old else (6.0 if key == "yaw_right_deg" else 0.10)
        if abs(new - old) > math.nextafter(limit, math.inf):
            raise ValueError(f"{key} may change by at most {limit:g}")
    if not -180 <= correction["yaw_right_deg"] <= 180:
        raise ValueError("Use the shortest turn in [-180, 180] degrees")
    return "refine", correction
