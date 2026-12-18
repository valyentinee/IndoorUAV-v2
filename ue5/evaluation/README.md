# Online evaluation: SetPose and RGB feedback

The evaluation interface uses a [non-physics robot](observer.jsonc).
The model supplies the next pose or relative action. There is no velocity
controller between requests. In [online.py](online.py),
`episode` schedules observations, `infer` calls the policy, `apply_delta`
converts local actions, `move` verifies the pose, and `observe` retrieves
the image. [policy.py](policy.py) illustrates the interface without weights.

[Environment setup](../environment/) · [Camera and sensor parameters](../environment/CAMERA.md)

## Example exchange

Run from `ue5/` with an installed map, a valid start pose and the
environment variables set in terminal A. Start A and B before C. The UE
game and the client share a local directory for collision queries; the
policy only needs HTTP. No physical flight or CSV is required.

```bash
# A: rendering game process
"$UE_EDITOR" "$PWD/environment/Indoor.uproject" "/Game/Maps/$SCENE" -game -RenderOffscreen \
  -IndoorPose -topicsport=8989 -servicesport=8990 -unattended -nosound -stdout

# B: example inference service
python -m evaluation.policy --port 8080

# C: choose a free start (N E D metres, yaw degrees) in the loaded map
python -m evaluation.online --start 0 0 -1.5 0 --out runs/episode \
  --policy http://127.0.0.1:8080/step --limit 16
```

[The client](online.py) teleports once to reset, checks the pose,
warms up the camera, then sends a POST per observation. Replace `predict`
in [policy.py](policy.py) or implement this small example API:

```json
{
  "step": 0,
  "instruction": "Fly forward 15 cm, turn right 15 degrees and stop.",
  "pose": {"position":{"x":0,"y":0,"z":-1.5},"orientation":{"x":0,"y":0,"z":0,"w":1}},
  "png": "<base64 PNG without a data URI prefix>"
}
```

Return one of:

- `{"delta":[0.15,0,0,0,0,0]}` — local forward/right/down metres then
  roll/pitch/yaw degrees. Translation uses the current orientation; rotation
  is postmultiplied by Rz Ry Rx.
- `{"pose": ...}` — absolute NED pose in the same format as the request:
  position x/y/z = north/east/down in metres, orientation = normalized
  body-to-world quaternion with keys x/y/z/w.
- `{"stop":true}` — finish without moving.

## Mapping paper actions to the example API

Keep the policy's action representation separate from the simulator's.
For a continuous four-axis action return
`{"delta": [forward_m, right_m, -up_m, 0, 0, yaw_right_deg]}` (substitute
numbers). Positive yaw turns right; **positive down is negative up**.
For discrete commands, populate just one component of an otherwise zero
delta:

| Action | Component |
| --- | --- |
| Forward 0.15 / 0.50 | forward = 0.15 / 0.50 m |
| Left / right | right = −0.25 / +0.25 m |
| Up / down | down = −0.25 / +0.25 m |
| Turn left / right | yaw = −15 / +15° |
| Stop | return `{"stop":true}`, not a zero motion |

The local displacement is rotated by the **previous measured orientation**.
At yaw +90° a level UAV moving forward travels east. An adapter with quantities
in centimetres or another angle order must convert them before forming `delta`.

## Per-step collision and observation order

1. From the measured pose and policy reply, form the target. Before moving,
   `query_collision` sends both endpoints in UE centimetres and quaternions
   to [the game thread](../environment/Source/Indoor/IndoorCollision.cpp).
   The observer is an invisible 0.212132 × 0.212132 × 0.063312 m box.
   The query checks overlaps at intervals of at most 1 cm and 1°, and sweeps
   between them at the midpoint orientation with a 1.5 mm margin per side.
2. Unlike physical flight collection, **a hit is recorded but does not end
   the episode**. Call `Drone.set_pose`. If the built-in sweep stopped
   short, finish the requested pose via teleport. Check `World.get_object_pose`
   within 2 mm and 0.25° before requesting a fresh image. A rejected command,
   missing query response or failed readback is an execution error, not a hit.
3. Observation `k` and its outgoing reply share the same zero-based stem.
   `collision` in `00000.json` describes the move from `00000.png` to
   `00001.png`. A stop has no outgoing motion. At `--limit` the last image
   is saved without querying the policy again. For the supplied policy expect
   three PNG/JSON pairs: start, 0.15 m forward, then 15° right and stop.

UE polls `environment/Saved/IndoorQueries/request.json` and returns
`reply.json` with the matching ID. The query is capped at 4,096 subdivisions
(40.96 m per move) and times out after 30 s. Each game needs its own project and
ports. If using a shared filesystem, set `--queries` to the client-side
mount of that same directory. Keep the demo policy on loopback.

The example illustrates one action loop. For NavMaster, treat it as a
subtask: after a local stop or 16 decisions return control to the planner,
select observations 0, 2, 4, … and append the final observation if missing.
Continue from the current pose, not a new reset. Only a planner stop ends
the whole navigation task.
