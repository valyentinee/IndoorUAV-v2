"""One online Route Planner (RP) and a fresh Execution Supervisor (ES) per subtask."""
import json
from pathlib import Path
import re
from string import Template
from typing import Callable, Protocol

import numpy as np

from .motion import Pose, review


class Session(Protocol):
    def ask(self, text: str, images: list[tuple[str, np.ndarray]]) -> str:
        """Append one turn, attaching ordered (label, RGB) pairs. Keep history."""
        ...

    def close(self) -> None: ...


class Policy(Protocol):
    def infer(self, observation: dict) -> dict:
        """Return {'actions': physical increments of shape (10, 6)}."""
        ...


OpenSession = Callable[[str, str, Callable[[], str]], Session]
PROMPTS = Path(__file__).with_name("prompts")
MESSAGES = json.loads((PROMPTS / "messages.json").read_text(encoding="utf-8"))


def prompt(role, instruction):
    template = (PROMPTS / f"{role}.txt").read_text(encoding="utf-8")
    return template.replace("<instruction>", instruction)


def message(name, **fields):
    return Template(MESSAGES[name]).substitute(**fields)


def ask(session, text, images, parse, retry, **fields):
    """Format retries stay in the same conversation and never repeat a movement."""
    for attempt in range(3):
        reply = session.ask(text, images).strip()
        try:
            return parse(reply)
        except ValueError as error:
            if attempt == 2:
                raise
            text = message(retry, error=str(error), **fields)
            images = []


def feedback(frames):
    sampled = frames[::2]
    if len(frames) % 2 == 0:
        sampled.append(frames[-1])
    return [(message("image_label", frame=f"{i:05d}"), rgb) for i, rgb in sampled]


class NavMaster:
    """Create one instance per episode. Call predict once per measured observation."""

    def __init__(self, instruction: str, policy: Policy, open_session: OpenSession):
        if not instruction.strip():
            raise ValueError("Empty navigation instruction")
        self.instruction = instruction
        self.policy = policy
        self.open_session = open_session
        self.history = []
        self.frames = []
        self.step = 0
        self.es = None
        self.rp = open_session("RP", prompt("route_planner", instruction), self._document)

    def _document(self):
        text = f"# Navigation task\n\n## Original instruction\n\n{self.instruction}\n"
        for i, (task, status) in enumerate(self.history, 1):
            text += f"\n## Sub task {i}\n\n{task}\n"
            if status:
                text += f"\nExecution status: {status}\n"
        return text

    def _plan(self, status):
        number = len(self.history) + 1
        fields = dict(instruction=self.instruction, frame=f"{self.step:05d}")
        if status is None:
            text = message("master_start", **fields)
        else:
            self.history[-1] = (self.task, status)
            text = message("master_return", **fields, subtask=number-1,
                           status=status, next=number)

        def parse(reply):
            if reply == "stop":
                return None
            match = re.fullmatch(rf"sub task {number}:\s*(\S.*)", reply, re.DOTALL)
            if not match:
                raise ValueError(f"Expected sub task {number}: <instruction> or stop")
            return match[1]

        return ask(self.rp, text, feedback(self.frames), parse, "master_retry", next=number)

    def _review(self, pose):
        rgb = self.frames[-1][1]
        result = self.policy.infer({
            "observation/image": rgb,
            "observation/ref_image": self.frames[0][1],
            "observation/state": pose.state_from(self.origin),
            "prompt": self.task,
        })
        proposal = pose.propose(result["actions"])
        candidate = json.dumps(proposal, allow_nan=False)
        self.round += 1
        text = message("child_start" if self.round == 1 else "child_step",
                       instruction=self.task, round=self.round,
                       frame=f"{self.step:05d}", candidate=candidate)
        return ask(self.es, text, [("", rgb)], lambda reply: review(reply, proposal),
                   "child_retry", candidate=candidate)

    def predict(self, step: int, pose: dict, rgb: np.ndarray) -> dict:
        """Return an absolute NED target or an episode stop for the UE evaluator."""
        if self.rp is None or step != self.step:
            raise ValueError("Expected the next frame of a live episode")
        if rgb.dtype != np.uint8 or rgb.ndim != 3 or rgb.shape[-1] != 3:
            raise ValueError("Expected an H x W x 3 uint8 RGB image")
        current = Pose.from_ned(pose)
        self.frames.append((step, rgb.copy()))
        # The 16th movement's result must be observed before reporting the limit.
        status = "limit" if self.es is not None and self.round == 16 else None
        while True:
            if self.es is None or status:
                self._close_es()
                task = self._plan(status)
                if task is None:
                    self.close()
                    return {"stop": True}
                self.task = task
                self.history.append((task, None))
                self.origin = current
                self.frames = self.frames[-1:]
                self.round = 0
                document = f"# Navigation task\n\n{task}\n"
                self.es = self.open_session("ES", prompt("execution_supervisor", task),
                                            lambda doc=document: doc)
            decision, motion = self._review(current)
            if decision == "stop":
                # Local completion consumes no frame. Replan on the same observation.
                status = "stop"
                continue
            self.step += 1
            return {"pose": current.target(motion), "decision": decision, "motion": motion}

    def _close_es(self):
        if self.es is not None:
            self.es.close()
            self.es = None

    def close(self):
        """Also call on external cancellation, errors or a simulator step limit."""
        try:
            self._close_es()
        finally:
            if self.rp is not None:
                self.rp.close()
                self.rp = None
