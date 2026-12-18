# Trajectory generation and offline rendering

[route.py](route.py) builds **control references**. [fly.py](fly.py) records
**measured poses**. [capture.py](capture.py) replays those poses without
flying the route a second time. The flight policy and airframe are examples;
change them independently of the image settings.

## From waypoints to measured poses

- [CSV](route.csv): `x,y,z,yaw_deg` are absolute dataset coordinates
  in metres/degrees. At zero scene offset, `(north,east,down)=(z,x,y)`
  and `yaw_NED=wrap(90°−yaw_deg)`. Positive down means negative D is above
  the origin. For a +90° NED yaw the nose points east.
- By default every row is a target. Optional `--merge` assumes the original
  `start` row followed by **incoming** action labels. It keeps the initial
  pose and last point of each same-action run, ignoring distance suffixes.
  Do not merge a shifted training CSV or a curved run with important intermediate points.
  The coordinates determine distance and yaw; the label is only a grouping key.
  Uniform heading changes whose sum exceeds 180° must remain separate because
  each segment uses the shortest signed turn.
- [Flight](fly.py) spawns Drone1 paused, arms it, issues a small lift,
  resumes, and stabilizes at the starting pose. [Profiles](route.py)
  accelerate, optionally cruise and decelerate for each segment and shortest
  yaw turn. Commands specify N/E velocity, absolute D and yaw rate. These are
  reference commands, not guaranteed waypoint hits. The first collision stops
  dispatch at a command boundary.
- Inspect `route_summary.json` for `completed`, `collision` or `failed` and
  `measured_hz`. `flight_plan.json` is the input plan; `scene.jsonc` and
  `robot.jsonc` are resolved settings. `pose_samples.json` records actual
  `actual_pose` topic measurements during the path, and `collision_events.json`
  records the first contact if any. Sampling uses monotonic receive time,
  nominally every 0.1 s. Gaps are not filled with synthetic poses.
  `completed` means the command sequence finished without a reported contact;
  it is not a waypoint accuracy test. Check the final measured pose against
  the last waypoint. A collision can leave a partial or empty pose file.

## Example flight policy: triangular and trapezoidal profiles

**The flight policy is developer-defined.** The profiles below are one way
to turn waypoints into control references, not a requirement of the simulator
or the 10 Hz recorder.

[Profile](route.py) starts and ends each retained segment at zero reference
speed. For distance `D`, speed limit `v` and acceleration magnitude `a`,
accelerating to the limit and braking to rest takes `v²/a` metres in total.

| Segment | Reference speed |
| --- | --- |
| Short: `D ≤ v²/a` | **Triangular**: accelerate to `sqrt(aD)`, then brake immediately. |
| Long: `D > v²/a` | **Trapezoidal**: reach `v`, cruise for `(D − v²/a)/v` seconds, then brake. |

For example, with `v = 2.7 m/s` and `a = 11 m/s²` the threshold is about
0.663 m. The first two 0.5 m moves in [route.csv](route.csv) each yield a
triangle. With `--merge` they form one 1 m trapezoid, with no intermediate
stop in the reference. Actual motion depends on the controller and vehicle.
Yaw uses the same rule independently with the shortest angular displacement,
angular speed and angular acceleration. The shorter profile holds its endpoint
until the longer one finishes.

### Replacing the policy

- **Change the speed law:** replace `Profile.at(t)` and the phase boundaries
  in `commands` together. For example, a jerk-limited S-curve needs different
  breakpoints. Return distance travelled and speed at time `t`.
- **Change the waypoint strategy:** replace `commands(points, cfg)` in
  [route.py](route.py). For a preplanned route, yield `v_north` and `v_east`
  (m/s), `z` (absolute NED down in metres), `duration` (s), `yaw_is_rate=True`
  and `yaw` (rad/s). This keeps the existing Project AirSim command interface.
- **Use feedback:** [fly.py](fly.py) currently prepares the plan before
  takeoff. For state-dependent control, compute each command inside the
  flight loop from `drone.get_ground_truth_pose()` instead. Keep the collision
  check and `pose_callback` independent of the control rate. Offline replay
  only needs the measured poses, not the policy that produced them.

## What can be tuned?

These are **example settings**, not mandatory vehicle or benchmark constants.
Pass `--config` and `--robot` to select your own versions. JSONC examples
are strict JSON; keep user copies free of comments.

| [flight.json](flight.json) | Meaning |
|---|---|
| `forward_mps`, `lateral_mps`, `vertical_mps` | Speed for predominantly longitudinal, lateral or vertical segments (2.7, 1.0, 0.5 m/s). |
| `max_mps`, `accel_mps2` | Global reference speed cap and ramp acceleration (2.9 m/s, 11 m/s²). Reduce both for gentler profiles. |
| `yaw_dps`, `yaw_accel_dps2` | Yaw rate and acceleration limits (100°/s, 320°/s²); the API receives radians/s. |
| `command_s`, `sample_hz` | Maximum command interval and independent recording rate. Shorter commands are used at ramp boundaries. |
| `position_tol_m`, `yaw_tol_deg` | Start position and heading error thresholds (0.1 m, 3°). |
| `stable_s`, `settle_timeout_s` | Required stable window and startup deadline (1 s, 10 s). Startup also checks speed and yaw rate in `fly.py`. |
| `settle_max_mps` | Horizontal correction speed cap (0.8 m/s) during startup only. |

[quad.jsonc](quad.jsonc) uses FastPhysics and Simple Flight in an X
layout. The frame and four rotors total 0.20 + 4 × 0.0125 = **0.25 kg**.
Only the frame collides. The scaled `/Drone/Quadrotor1` convex collider has
a 0.30 m horizontal diagonal; restitution is 0 and friction is 0.5.
Propellers use an 80 mm diameter, 27,000 rpm limit and 20 ms motor time constant.
Adjust link masses, inertia geometry, drag, collision restitution/friction
and visual mesh scales separately. Inertial dimensions alone do not resize
the UE collision mesh. Keep rotor positions, turning directions and controller
actuator order consistent. Rotor thrust/torque coefficients, diameter, maximum
RPM and smoothing time affect thrust and response; recheck hover after changes.
The 5 ms steppable physics clock is in [scene_config](../environment/common.py).
With the example settings there are nominally 20 physics steps per 0.1 s
command. Control intervals can be shorter at profile boundaries. The 10 Hz
pose recorder samples independently, after stabilization, so the number of
images need not equal the number of commands.

[Scene clock](https://iamaisim.github.io/ProjectAirSim/config_scene.html) ·
[Robot settings](https://iamaisim.github.io/ProjectAirSim/config_robot.html) ·
[Simple Flight](https://iamaisim.github.io/ProjectAirSim/controllers/simple_flight.html)

## Reference calls

Run from `ue5/` with the [environment](../environment/) configured. The
[example CSV](route.csv) illustrates the format; choose free coordinates in
your own map for physical flight. `--plan-only` needs no simulator.

```bash
# Terminal A: physics, no renderer
"$UE_EDITOR" "$PWD/environment/Indoor.uproject" "/Game/Maps/$SCENE" -game -nullrhi \
  -topicsport=8989 -servicesport=8990 -unattended -nosound -stdout

# Terminal B: after the map has loaded
python -m trajectory.fly trajectory/route.csv --merge --out runs/flight
```

## Offline capture

Use a completed run and the same `SCENE`. Stop the game before starting
the rendering editor. Run the host launcher below, not `capture.py` in
system Python: the latter imports UE's embedded `unreal` module.

```bash
python -m environment.editor capture "$SCENE" --poses runs/flight/pose_samples.json \
  --camera environment/camera.json --out runs/rgb
```

This starts an offscreen **rendering** Editor, not NullRHI. No policy or
Project AirSim client process is needed.
The input is an array of `phase: "path"` records with `ground_truth_pose`
containing `position/orientation` or `translation/rotation` dictionaries
(NED metres, quaternion keys x/y/z/w). Other phases are skipped.
Expect `img/00001.png` onwards, `capture_summary.json` and one
`capture_frames.json` row per path pose. The zero-based `source_index`
points into the original array; image numbering starts at one. To check
alignment, `capture_frames.json[0]` should reference `img/00001.png` and
its `source_ground_truth_pose` should equal the source record's
`ground_truth_pose`. The sample count in `route_summary.json` should
equal `frames` in `capture_summary.json` for this recorder.
See [camera settings](../environment/CAMERA.md) for bright/dark pairs.
