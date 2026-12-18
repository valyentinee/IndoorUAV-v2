# IndoorUAV-v2

## NavMaster

[NavMaster](navmaster/) implements closed-loop route planning, continuous
waypoint composition and execution supervision. Start with the
[scripted episode](navmaster/test_navmaster.py) to trace the interaction
without a simulator or trained weights. The controller accepts the pose
format used by [online evaluation](ue5/evaluation/).

## UE5 implementation notes

The UE examples cover loading a reconstructed room,
collecting physical flights, and exchanging poses and images with a policy.
Flight collection and online evaluation are **separate modes**. Neither a
trained model nor a previously recorded trajectory is required for the
online example.

| Section | What to inspect |
| --- | --- |
| [Environment and test examples](ue5/environment/) | UE 5.7.4 build adaptations, plugins, scene packages, map creation and a three-pose camera check |
| [Trajectory generation](ue5/trajectory/) | Discrete waypoints → FastPhysics and Simple Flight → 10 Hz pose samples → offline RGB replay |
| [Online evaluation](ue5/evaluation/) | Non-physics SetPose, RGB observations, action conventions and a weight-free example policy |

### Where to start

From the repository root, run the following with Python 3.10+:

```bash
cd ue5
python -B -m unittest environment.test_examples -v
python -m trajectory.fly trajectory/route.csv --merge --plan-only --out runs/plan
```

Expect four waypoints and 20 commands in `runs/plan/flight_plan.json`.
This checks the controller input without UE; it does **not** generate a
physical trajectory. All further commands assume `ue5/` as working directory.
Use a new output directory for each run.

For actual rendering or flight, supply Unreal Engine, the plugins and one
compatible **uncooked** splat/mesh pair, optionally with its map. These assets
and model weights are not in this repository. Follow [setup](ue5/environment/)
and check the three example views before choosing a path:

1. **Collect:** run physics on a map with a CSV in that map's coordinates.
   Replay the resulting `pose_samples.json` on the **same** map to produce
   one first-person PNG per measured pose.
2. **Evaluate:** start the rendering game on a map, supply a free start pose,
   and connect the example policy. The model receives a new observation
   after each move. No physics or replay job needs to be running.

For either mode see [camera settings](ue5/environment/CAMERA.md). For the
paper's scene integration, dynamics and recording details see Appendix C;
the online interface illustrates the simulator side of the policy loop,
not model training or benchmark scoring.
