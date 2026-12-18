# IndoorUAV-v2

## NavMaster

[NavMaster](navmaster/) implements closed-loop route planning, continuous
waypoint composition and execution supervision. Start with the
[scripted episode](navmaster/test_navmaster.py) to trace the interaction
without a simulator or trained weights. The controller accepts the pose
format used by [online evaluation](ue5/evaluation/).

## UE5 simulation

The [UE5 guide](ue5/) covers scene setup, physics-based flight recording
at 10 Hz, RGB replay and online policy evaluation.
