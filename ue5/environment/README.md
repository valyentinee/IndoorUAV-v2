# Environment, scene setup and test examples

[Camera settings](CAMERA.md) · [Dynamics](../trajectory/) · [Evaluation](../evaluation/)

## Ingredients

The reference platform used Linux x86-64, Unreal Engine **5.7.4** (installed
Editor build), a C++ Development Editor target and a Python 3.10 host client.
Use a matching engine/plugin combination, not the legacy Microsoft AirSim
Python package. UE's embedded Python runs only the map and replay jobs.

1. Install [Unreal Engine for Linux](https://dev.epicgames.com/documentation/en-us/unreal-engine/linux-development-quickstart-for-unreal-engine)
   and the matching Linux toolchain. Use a Vulkan-capable GPU for RGB.
2. From [Project AirSim v0.2.0](https://github.com/iamaisim/ProjectAirSim/releases/tag/v0.2.0)
   use the Linux **UE5.7** package (`ProjectAirsim_plugin-Linux-UE5.7-PAS_v0.2.0.zip`).
   Put both `ProjectAirSim` (including SimLibs) and `Drone` in `ue5/environment/Plugins/`.
   Keep the package layout; do not mix headers and libraries from different releases.
3. Add the **UE5.7** source variant of [NanoGS](https://github.com/bgofish/NanoGS)
   under `ue5/environment/Plugins/NanoGS/`. The serialized splat assets require a compatible
   `GaussianSplatAsset` class. Keep the plugin shaders and editor module.
4. Install the matching [Python client](https://github.com/iamaisim/ProjectAirSim/tree/v0.2.0/client/python/projectairsim)
   in an isolated host environment. If using an extracted source archive,
   `PAS_SRC` is the directory containing `client/`. The observer uses OpenCV
   from the client's dependencies. UE Editor Python does not need this package.

Run from `ue5/`. Substitute your own paths; `UE_ROOT` contains `Engine/`,
and `PAS_SRC` contains `client/`. Use the same client and plugin release.

```bash
export UE_ROOT=/path/to/UE_5.7
export PAS_SRC=/path/to/ProjectAirSim
python3.10 -m venv ../.venv
source ../.venv/bin/activate
python -m pip install "$PAS_SRC/client/python/projectairsim"
export UE_EDITOR="$UE_ROOT/Engine/Binaries/Linux/UnrealEditor"
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" IndoorEditor Linux Development \
  -Project="$PWD/environment/Indoor.uproject" -WaitMutex -NoHotReloadFromIDE
```

`environment/Plugins/` should contain `ProjectAirSim/ProjectAirSim.uplugin`,
`Drone/Drone.uplugin` and `NanoGS/NanoGS.uplugin`, without an extra archive
directory. Check for `environment/Binaries/Linux/libUnrealEditor-Indoor.so`
after building. If a library cannot load, run `ldd` on the failing module
and check the package's `SimLibs/shared_libs` and UE/plugin `Binaries/Linux`
directories for the missing dependency. Keep library-path changes local to
the launching shell.

In each new host terminal, return to `ue5/`, activate `../.venv/bin/activate`
with `source` and set `UE_EDITOR` and `SCENE` as needed. UE loads the map from
the command line; [common.py](common.py) generates the Project AirSim robot
and clock configuration inside the output directory. The scene JSON is **not**
a map. Default ports are 8989 (topics) and 8990 (services); if changed, match
UE `-topicsport`/`-servicesport` to Python `--topic`/`--service`. Stop the
previous game before reusing its ports.

## What changed relative to a blank project

- [Targets and module](Source/) use UE 5.7 BuildSettings V6 and current include
  order, without a unique build environment. [Indoor.uproject](Indoor.uproject)
  enables Project AirSim's mesh, SunPosition and PixelStreaming dependencies,
  NanoGS, Editor Scripting Utilities and Python. [DefaultEngine.ini](Config/DefaultEngine.ini)
  selects ProjectAirSimGameMode, an empty startup map and a 1 cm near clip.
- [IndoorGameInstance.cpp](Source/Indoor/IndoorGameInstance.cpp) includes the
  small direct-spawn helper used instead of the internal SceneMapTools plugin.
  It bypasses editor actor factories and selection in NullRHI. With `-IndoorPose`
  only, it hides the Drone1 cube without hiding its camera and keeps query
  collision. Do not use that flag for physical flight.
- [IndoorCollision.cpp](Source/Indoor/IndoorCollision.cpp) checks the moving
  box separately from SetPose during online evaluation. It uses the Json and
  PhysicsCore modules. A fresh game process opens a single level; no external
  scene queue, cache service or scheduler is needed.
- **Version-specific source compatibility** (only if your plugin exhibits these
  build errors): for the NanoGS `FGaussianClusterBuilder` nested default argument
  error under Clang, remove the redundant defaulted `FBuildSettings` constructor,
  replace the default argument with a two-argument `BuildClusterHierarchy` overload
  and forward it to the three-argument implementation with `FBuildSettings{}`
  in the .cpp. For the Project AirSim circular include variant, remove the unused
  `UnrealScene.h` include in `WorldSimApi.h`, include `World/WorldSimApi.h`
  in `UnrealScene.h`, and ensure `Sensors/UnrealCamera.h` is available before
  use in `UnrealScene.cpp` and `UnrealRobot.cpp`. The worker uses
  `Containers/Ticker.h` and `FTSTicker::FDelegateHandle`. These are build
  adaptations, not changes to the physics engine. No engine fork is required.

## One scene, two entry points

The paper's visual branch converts a 2DGS reconstruction into a 3DGS
representation imported by NanoGS. This example starts **after** import:
one `GaussianSplatAsset` and its aligned `StaticMesh`, not a raw point cloud.
The mesh needs blocking collision on the interior surfaces; a convex hull
enclosing an entire room would also block free space. Inspect the collision
view in UE before flying.

A scene name `S` is a bare identifier such as `scene_00001`. Copy **uncooked**
packages into the following layout with the editor closed:

```text
ue5/environment/Content/
  SceneAssets/S_splat.uasset       -> /Game/SceneAssets/S_splat
  SceneAssets/S_collision.uasset   -> /Game/SceneAssets/S_collision
  Maps/S.umap                      -> /Game/Maps/S
```

Keep any same-stem bulk/export sidecars and referenced dependencies. The map
stores package references, not embedded assets. If authored at different
package paths, migrate the dependencies in the editor or regenerate the map;
renaming files alone does not rewrite references.

**Existing triplet:** set `SCENE` to the level name, skip generation and open `/Game/Maps/S` directly.

**Asset pair only:** generate the map once:

```bash
export SCENE=scene_00001
python -m environment.editor map "$SCENE"
```

The [host launcher](editor.py) runs the [commandlet](build_map.py) in UE's
embedded Python. It creates a non-partitioned level, places
both actors at the origin, assigns the splat with zero rotation and sets the
mesh to **roll −90°, pitch 0°, yaw +90°** for the supplied asset convention.
It uses BlockAll / QueryAndPhysics, no shadows, hidden in game. If your mesh
is already in UE axes, change the wall rotator in `build()`. Check overlay in
the editor and collision visualization: a visible mesh alone does not imply
usable collision geometry. The script refuses to overwrite an existing map.
If creation fails after `new_level`, inspect the level before retrying.

For a smoke check, open the map and verify both actor bindings. For an
externally authored map, tag the mesh actor `GeneratedSceneCollision` so
offline replay also hides it. In Play the
mesh must disappear but keep collision; the splat must remain visible. If
preview works but a capture is blank, verify the camera is inside free space,
the NanoGS build renders scene captures, and the process is not using NullRHI.

## Test examples

**Host only.** The [tests](test_examples.py) need only Python 3.10+.
They cover waypoint conversion, motion profiles, sampling,
pose conversion, camera settings and a local policy exchange. The HTTP
transport is real; UE and drone callbacks are simulated.

```bash
python -B -m unittest environment.test_examples -v
```

**Choose a start.** Pick a clear point in UE, away from walls and furniture.
For example, UE `(0,0,150)` cm at zero rotation corresponds to NED `(0,0,-1.5)` m
and yaw 0°, i.e. online `--start 0 0 -1.5 0` or the first CSV row
`0,-1.5,0,90,start`. More generally, UE location `(X,Y,Z)` cm and yaw `H`
give CSV `(Y/100,-Z/100,X/100,90-H)`. Translate the **whole** example path
to your free location, checking its heading and clearance along the way.

**Camera check in UE.** [poses.json](poses.json) contains three illustrative
NED poses, 0.1 s apart, with the camera facing north at a height of 1.5 m.
Adjust the positions to clear space in your scene. Use an unused output path.

```bash
export SCENE=scene_00001
python -m environment.editor capture "$SCENE" --poses environment/poses.json \
  --camera environment/camera.json --out runs/camera_check
```

Inspect `img/00001.png` through `img/00003.png` in the output directory.
The example should show a small forward motion, no collision mesh, and
three entries with source indices 0, 1, 2 in `capture_frames.json`.
This isolates the renderer from flight control and model inference.
