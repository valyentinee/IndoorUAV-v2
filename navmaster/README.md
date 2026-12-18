# NavMaster

NavMaster plans one visually grounded subtask at a time. The Route Planner
(RP) maintains the route history. A new Execution Supervisor (ES) works
with a continuous waypoint policy on each subtask.

## Trace an episode

Run from the repository root with Python 3.10+ and NumPy:

```bash
python -B -m unittest navmaster.test_navmaster -v
```

[The first example](test_navmaster.py) uses scripted replies and synthetic
images. It accepts a proposal, refines another, replaces a third with a
discrete action, then starts a new subtask from the previous endpoint.
The tests also cover early completion, the decision limit and tilted poses.
No training data, model service or GPU is needed for these checks.

## Connect the models

[NavMaster](policy.py) takes a VLN instruction, a policy with an `infer`
method and a session factory. Use one controller per episode.

```python
from navmaster import NavMaster

def run(instruction, policy, open_session, initial, move_and_observe):
    nav = NavMaster(instruction, policy, open_session)
    pose, rgb = initial
    step = 0
    try:
        while True:
            reply = nav.predict(step, pose, rgb)
            if reply.get("stop"):
                return nav.history
            pose, rgb = move_and_observe(reply["pose"])
            step += 1
    finally:
        nav.close()
```

**Vision-language sessions.** Implement `open_session(role, prompt, read_task)`
to create an independent conversation. Use the supplied prompt as its
initial instructions. The experiment used GPT-6 Astra (Max) for `RP` and
GPT-6.1 Sol (Medium) for `ES`. Each session implements:

- `ask(text, images) -> str`: append the text, then each nonempty label and
  its RGB image in order. Return the final text. Preserve the conversation
  across calls, including text-only format retries.
- `close()`: release this conversation. Never share history between ES
  instances or expose the RP conversation to an ES.

The optional read-only `read_task()` callback supplies the session's
`./task.md` in memory. RP can recover the instruction, assignments and
reports. Each ES can read only its assignment. The [prompts](prompts/)
and turn templates contain the exact response formats. The wire token
for completion is `stop` in both roles. Only RP ends the episode.

**Waypoint policy.** Supply a trained π₀.₅ policy or a compatible adapter.
`policy.infer(observation)["actions"]` returns a finite `(10, 6)` array of
denormalized, incremental body-frame actions. The input dictionary contains:

| Key | Value |
| --- | --- |
| `prompt` | Current subtask instruction |
| `observation/ref_image` | First RGB image of the subtask |
| `observation/image` | Latest RGB image |
| `observation/state` | Subtask-relative float32 vector in policy coordinates: right, down, forward (m), roll, pitch (°), sin(yaw), cos(yaw) |

Both images are H × W × 3 uint8 RGB (400 × 400 in the experiment).
The fine-tuned policy weights, training pipeline and model hosting are
outside this release.

## Execution and feedback

1. RP receives the original instruction and frame zero. It assigns one
   subtask. ES sees only that subtask, the current image and the proposal
   on each turn.
2. Each policy increment is ordered **right, down, forward, roll, pitch,
   yaw-left** (metres and degrees). [Motion conversion](motion.py) ignores
   the roll and pitch increments and composes the first four in sequence,
   updating the heading between increments. ES receives one resulting
   displacement in **forward, right, up, yaw-right** coordinates.
3. ES can accept, refine, replace or finish. Refinement changes each nonzero
   component by at most 40% of its original magnitude. A zero component
   permits a change of up to 0.10 m or 6°. Replacements are the seven
   discrete movements in the [ES prompt](prompts/execution_supervisor.txt).
   A movement produces one absolute target. A local stop produces no move.
4. After a local stop or 16 decisions, RP receives the status and observations
   at subtask-local indices 0, 2, 4, … plus the last frame exactly once.
   Labels retain global frame numbers. RP can issue another subtask from
   that last frame or end the episode. There is no global subtask limit.

**Simulator boundary.** Use the [UE evaluation pose format](../ue5/evaluation/):
world north/east/down in metres and a body-to-world xyzw quaternion.
With the existing HTTP example, decode the PNG to RGB before calling
`predict`, keep the controller alive between requests and return its
dictionary directly. Responses include `decision` and `motion` for tracing.
The simulator checks the swept path, records collisions, executes the target
even on contact and returns the measured pose and fresh image. The example
client's `--limit` is an external episode budget, independent of ES's
16-decision limit. Choose it and the request timeout for your backend.
