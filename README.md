# IndoorUAV-v2

## UE5 implementation notes

These three references illustrate the interfaces used in IndoorUAV-v2. Each
section describes the relevant code and configuration, not a turnkey benchmark.
Examples assume the working directory is `ue5/`.

| Section | What to inspect |
| --- | --- |
| [Environment and test examples](ue5/environment/) | UE 5.7.4 build adaptations, plugins, scene packages, map creation and a three-pose camera check |
| [Trajectory generation](ue5/trajectory/) | Discrete waypoints → FastPhysics and Simple Flight → 10 Hz pose samples → offline RGB replay |
| [Online evaluation](ue5/evaluation/) | Non-physics SetPose, RGB observations, action conventions and a weight-free example policy |

[Camera settings](ue5/environment/CAMERA.md) are shared by replay and online
evaluation. The examples do not include scene assets, compiled plugins or weights.
