"""Scripted sessions exercise the real controller without weights or a simulator."""
import json
import unittest

import numpy as np

from .motion import Pose, review
from .policy import NavMaster


START = {"position": dict(x=0, y=0, z=-1), "orientation": dict(x=0, y=0, z=0, w=1)}
CHUNK = np.zeros((10, 6))
CHUNK[:4, 2] = 0.05  # Four forward increments -> 0.20 m
CHUNK[4:, 2] = 1.0   # Must never be executed


class Session:
    def __init__(self, role, prompt, read_task, replies):
        self.role, self.prompt, self.read_task = role, prompt, read_task
        self.replies = iter(replies)
        self.turns = []
        self.closed = False

    def ask(self, text, images):
        if self.closed:
            raise AssertionError("Reused a closed session")
        self.turns.append((text, [label for label, _ in images]))
        return next(self.replies)

    def close(self):
        self.closed = True


class TestNavMaster(unittest.TestCase):
    def episode(self, *scripts):
        self.sessions, self.inputs = [], []

        def open_session(role, prompt, read_task):
            session = Session(role, prompt, read_task, scripts[len(self.sessions)])
            self.sessions.append(session)
            return session

        nav = NavMaster("Reach the blue door.", self, open_session)
        self.addCleanup(nav.close)
        pose = START
        replies = []
        for step in range(32):
            reply = nav.predict(step, pose, np.full((4, 4, 3), step, np.uint8))
            if reply.get("stop"):
                return replies
            replies.append(reply)
            pose = reply["pose"]
        self.fail("No episode stop")

    def infer(self, observation):
        self.inputs.append(observation)
        return {"actions": CHUNK}

    def test_replan(self):
        fix = '{"forward_m":0.18,"right_m":0,"up_m":0,"yaw_right_deg":0}'
        replies = self.episode(
            ["sub task 1: Enter the hall.", "sub task 2: Turn right.", "stop"],
            ["agree", fix, "forward0.15", "stop"], ["turnright", "stop"],
        )
        self.assertEqual([r["decision"] for r in replies], ["accept", "refine", "replace", "replace"])
        self.assertAlmostEqual(replies[-1]["pose"]["position"]["x"], 0.53)
        rp, first, second = self.sessions
        self.assertEqual([s.role for s in self.sessions], ["RP", "ES", "ES"])
        self.assertTrue(all(s.closed for s in self.sessions))
        self.assertIn("Reach the blue door.", rp.prompt)
        self.assertIn("Turn right.", second.prompt)
        self.assertNotIn("blue door", second.prompt + second.read_task())
        self.assertNotIn("hall", second.read_task())
        self.assertIn("Execution status: stop", rp.read_task())
        self.assertEqual(rp.turns[1][1], ["00000.jpg", "00002.jpg", "00003.jpg"])
        self.assertEqual(rp.turns[2][1], ["00003.jpg", "00004.jpg"])
        self.assertIn("Decision 1/16", second.turns[0][0])
        self.assertEqual([o["observation/ref_image"][0, 0, 0] for o in self.inputs], [0, 0, 0, 0, 3, 3])
        np.testing.assert_allclose(self.inputs[4]["observation/state"], [0, 0, 0, 0, 0, 0, 1])

    def test_limit_includes_last_observation_once(self):
        replies = self.episode(["sub task 1: Advance.", "stop"], ["agree"] * 16)
        self.assertEqual(len(replies), 16)
        text, labels = self.sessions[0].turns[-1]
        self.assertIn("limit", text)
        self.assertEqual(labels, [f"{i:05d}.jpg" for i in range(0, 17, 2)])

    def test_retry_and_immediate_stop(self):
        self.assertEqual(self.episode(["sub task 2: Go.", "sub task 1: Go.", "stop"],
                                      ["forward0.50", "stop"]), [])
        self.assertEqual(len(self.inputs), 1)
        for session in self.sessions:
            self.assertEqual(session.turns[1][1], [])
        self.assertEqual(self.sessions[0].turns[-1][1], ["00000.jpg"])

    def test_refinement(self):
        candidate = Pose.from_ned(START).propose(CHUNK)
        legal = dict(candidate, forward_m=0.28, right_m=-0.1, yaw_right_deg=6)
        self.assertEqual(review(json.dumps(legal), candidate), ("refine", legal))
        for bad in (dict(forward_m=0.281), dict(up_m=0.11), dict(yaw_right_deg=6.1),
                    dict(right_m=True), dict(forward_m=float("nan"))):
            with self.assertRaises(ValueError):
                review(json.dumps(legal | bad), candidate)

    def test_tilted_pose(self):
        # Synthetic reference computed with the original six-axis pose converter.
        pose = Pose(1, 2, -3, *np.deg2rad([4, -7, 131]))
        chunk = np.arange(60).reshape(10, 6) * 0.01
        chunk[:, 5] *= 100
        target = Pose.from_ned(pose.target(pose.propose(chunk)))
        np.testing.assert_allclose([target.north, target.east, target.down],
                                   [0.47907330, 2.32471122, -2.68249631])
        np.testing.assert_allclose(np.rad2deg([target.roll, target.pitch, target.yaw]),
                                   [4, -7, 74.87419238])
        np.testing.assert_allclose(target.state_from(pose),
                                   [0.15270837, 0.39827517, 0.54375327, 4.0874953,
                                    6.3669066, 0.8234112, 0.5674451], atol=1e-6)
