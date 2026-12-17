# Online evaluation: SetPose and RGB feedback

The evaluation interface uses a [non-physics robot](observer.jsonc).
The model supplies the next pose or relative action. There is no velocity
controller or interpolation between requests. In [online.py](online.py),
`episode` schedules observations, `infer` calls the policy, `apply_delta`
converts local actions, `move` verifies the pose, and `observe` retrieves
the image. [policy.py](policy.py) illustrates the interface without weights.

[Environment setup](../environment/) · [Camera and sensor parameters](../environment/CAMERA.md)

## Example exchange

Run from `ue5/` with an installed map, a valid start pose and the
environment variables set in terminal A. Use three terminals. Wait for the level and policy service to be
ready before running the client. No physical flight or CSV is required.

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
- `{"pose": ...}` — absolute NED pose in the same format as the request.
- `{"stop":true}` — finish without moving.

The procedure waits for each response, executes `Drone.set_pose`, checks
`World.get_object_pose` (2 mm / 0.25°), and calls `get_images` for a fresh
observation. No next action is queued on a rejected or blocked pose. On a
clear path the example gives three PNG/JSON pairs numbered 00000 to 00002:
start, after translation, after rotation. The last response is stop.
Both clients accept `--host`, `--topic` and `--service`. Keep the example
policy service on loopback. Give concurrent UE instances separate projects,
port pairs and output directories.
