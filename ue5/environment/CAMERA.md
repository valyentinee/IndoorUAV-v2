# Camera reference

Both [pose replay](../trajectory/capture.py) and the [online client](../evaluation/online.py)
accept `--camera path/to/settings.json`. Start from [camera.json](camera.json).
Use plain JSON. The online script copies values into the generated
`robot.jsonc`, overriding the camera template. Replay sets UE properties
directly. Neither modifies the input poses.

| Setting | Example | Meaning and effect |
|---|---:|---|
| `width`, `height` | 400, 400 | Output pixels. Increasing resolution costs render time, memory and transfer bandwidth. Changing the aspect ratio also changes vertical coverage. |
| `fov_deg` | 90 | Horizontal perspective field of view in degrees. A larger angle sees more of the room; features appear smaller. Keep it fixed when comparing lighting. |
| `gamma` | 2.5 | UE render-target gamma (online: `target-gamma`). Try **1.0** for a darker view and **2.5** for a brighter view in this setup. This changes the mapping of midtones, not scene lights, exposure time or geometry. **No second correction** is applied to the PNG. |
| `warmup_frames` | 2 | Discard this many initial camera captures after positioning. Increase if the first frame is stale. These are not saved or counted as steps. |

The reference online setup used gamma 1.0; the public examples default to
2.5 for a bright preview. To make a paired set, replay the same pose file
twice with separate output directories and only `gamma` changed. Match
`source_index`, not capture wall time.

## Mount and stream settings

The [online robot](../evaluation/observer.jsonc) mounts `FirstPersonCamera` on
`Frame`. The script uses that ID and requests `ImageType.SCENE`.

| Field | Meaning |
|---|---|
| `enabled`, `capture-enabled` | Enable the sensor and the requested image stream, respectively. Both must be true. |
| `origin.xyz` | Body-relative forward/right/down offset in metres. Zero is co-located with the pose. |
| `origin.rpy-deg` | Mount roll/pitch/yaw in degrees. Zero follows the body axes. |
| `gimbal.lock-roll/pitch/yaw` | Per-axis stabilization switches. All false lets the camera follow the body. |
| `capture-interval` | Requested sensor interval in seconds; actual delivery depends on simulator ticks and rendering. It does not set the trajectory sampler or policy rate. |
| `image-type` | 0 = scene color. Depth needs another request, decoding and storage format. |
| `pixels-as-float`, `compress` | Both false select the byte color path used by `unpack_image`; change the decoder if changing the payload. OpenCV takes BGR and writes a normal color PNG. |

Offline replay uses a separate `SceneCapture2D` with final LDR color,
RGBA8 render target, no automatic tick/movement capture, no vehicle or mount
offset. The conversion is NED metres → UE centimetres `(100N,100E,-100D)`
and quaternion `(x,y,z,w) → (-x,-y,z,w)` before UE converts it to a rotator.
Each sample drives one explicit capture after warm-up. To reproduce a nonzero
mount offline, compose that same local transform before setting the camera pose;
editing the online robot alone does not change replay. Different render paths
are not guaranteed to be pixel-identical.

[Project AirSim camera manual](https://iamaisim.github.io/ProjectAirSim/sensors/camera_capture_settings.html)
· [Robot configuration](https://iamaisim.github.io/ProjectAirSim/config_robot.html)
