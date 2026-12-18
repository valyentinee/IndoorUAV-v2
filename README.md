# IndoorUAV-v2

## NavMaster

[NavMaster](navmaster/) implements closed-loop route planning, continuous
waypoint composition and execution supervision. Start with the
[scripted episode](navmaster/test_navmaster.py) to trace the interaction
without a simulator or trained weights. The controller accepts the pose
format used by [online evaluation](ue5/evaluation/).

## UE5 simulation

The [UE5 simulator](ue5/) runs physics-based flights in reconstructed
indoor scenes. Start with the [sample route](ue5/#quick-start) to turn
waypoints into flight commands without launching UE5. In UE5, you can
[record poses at 10 Hz and replay them](ue5/trajectory/) to render RGB
images, or [evaluate a policy online](ue5/evaluation/) with a new
observation after each move.
