"""Standard library tests. Real HTTP transport, simulated UE and flight callbacks."""
import asyncio
import base64
from http.server import HTTPServer
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from evaluation import online, policy
from environment.common import CAMERA, camera_config, path_samples, read, record, save, unpack, yaw
from trajectory.fly import Collision, fly
from trajectory.route import Profile, commands, load_route

EXAMPLES = Path(__file__).resolve().parents[1] / "trajectory"

START = record([0, 0, -1.5], [0, 0, 0, 1])
# One valid 1 x 1 RGB PNG; no simulator image or codec needed for the HTTP test.
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGOoP/AfAAQAAj8fev6/AAAAAElFTkSuQmCC")


class Examples(unittest.TestCase):
    def test_short_segment_and_threshold(self):
        for distance in (0.5, 2.7**2 / 11):
            p = Profile(distance, 2.7, 11)
            self.assertAlmostEqual(p.ramp, p.brake)
            self.assertAlmostEqual(p.peak, math.sqrt(11 * distance))
            self.assertAlmostEqual(p.at(p.ramp)[0], distance / 2)
            self.assertEqual(p.at(p.end), (distance, 0))

    def test_cruise_segment(self):
        p = Profile(1, 2.7, 11)
        self.assertGreater(p.brake, p.ramp)
        self.assertAlmostEqual(p.brake - p.ramp, (1 - 2.7**2 / 11) / 2.7)
        self.assertAlmostEqual(p.at((p.ramp + p.brake) / 2)[1], 2.7)
        self.assertEqual(p.at(p.end), (1, 0))

    def test_route(self):
        points = load_route(EXAMPLES / "route.csv", True)
        self.assertEqual(len(points), 4)
        self.assertEqual(points[0], (0, 0, -1.5, 0))
        cfg = read(EXAMPLES / "flight.json")
        plan = list(commands(points, cfg))
        for name, target in zip(("v_north", "v_east", "yaw"), (1.48296, 0.12941, math.pi/12)):
            self.assertAlmostEqual(sum(cmd[name]*cmd["duration"] for cmd in plan), target)
        self.assertTrue(all(0 < cmd["duration"] <= cfg["command_s"] for cmd in plan))

    def test_paper_action_names(self):
        with TemporaryDirectory() as tmp:
            route = Path(tmp) / "input.csv"
            route.write_text("x,y,z,yaw_deg,action\n0,-1,0,90,start\n"
                             "0,-1,0.15,90,forward_0.15m\n0,-1,0.65,90,forward_0.50m\n")
            self.assertEqual(load_route(route, True), [(0, 0, -1, 0), (0.65, 0, -1, 0)])

    def test_turn_and_local_motion(self):
        turn = online.apply_delta(START, [0, 0, 0, 0, 0, 90])
        pose = online.apply_delta(turn, [1, 0, 0, 0, 0, 0])
        self.assertAlmostEqual(pose["position"]["y"], 1)
        cfg = read(EXAMPLES / "flight.json")
        plan = commands([(0,0,0,179), (0,0,0,-179)], cfg)
        self.assertAlmostEqual(sum(c["duration"]*c["yaw"] for c in plan), math.radians(2))

    def test_capture_indices(self):
        rows = [{"phase": "start"}, {"phase": "path", "ground_truth_pose": START},
                {"phase": "path", "ground_truth_pose": {
                    "translation": START["position"], "rotation": {"x": 1, "y": 0, "z": 0, "w": 0}}}]
        frames = list(path_samples(rows))
        self.assertEqual([f[0] for f in frames], [1, 2])
        self.assertEqual(frames[1][2], ((0, 0, 150), (-1, 0, 0, 0)))

    def test_camera_fixture(self):
        rows = read(Path(__file__).with_name("poses.json"))
        frames = list(path_samples(rows))
        self.assertEqual([row["elapsed_s"] for _, row, _ in frames], [0, 0.1, 0.2])
        self.assertEqual([pose[0] for _, _, pose in frames],
                         [(0, 0, 150), (5, 0, 150), (10, 0, 150)])

    def test_camera(self):
        cfg = camera_config(CAMERA)
        cfg.update(width=640, height=480, gamma=1.0, fov_deg=75)
        settings = online.observer(cfg)["sensors"][0]["capture-settings"][0]
        self.assertEqual([settings[k] for k in ("width", "height", "target-gamma", "fov-degrees")],
                         [640, 480, 1, 75])

    def run_flight(self, samples, events, collide=False):
        clock = [0.0]
        callbacks = {}

        async def send(**kw):
            for _ in range(10):
                clock[0] += kw["duration"]/10
                callbacks["pose"]("", START)
                if collide and len(samples) == 2:
                    callbacks["collision"]("", {"has_collided": True})
            return True

        drone = SimpleNamespace(robot_info={"actual_pose":"pose", "collision_info":"collision"},
                                enable_api_control=lambda: True, arm=lambda: True,
                                get_ground_truth_pose=lambda: START, move_by_velocity_z_async=send)
        client = SimpleNamespace(subscribe=callbacks.__setitem__)
        world = SimpleNamespace(is_paused=lambda: False)
        with patch("trajectory.fly.monotonic", side_effect=lambda: clock[0]):
            asyncio.run(fly(client, world, drone, (0,0,-1.5,0), read(EXAMPLES/"flight.json"),
                            [{"duration":0.1}]*10, samples, events))

    def test_sampling(self):
        samples = []
        self.run_flight(samples, [])
        self.assertEqual(len(samples), 10)
        self.assertLess(abs(samples[-1]["elapsed_s"] - 0.9), 0.02)

    def test_collection_stops_on_contact(self):
        samples, events = [], []
        with self.assertRaises(Collision):
            self.run_flight(samples, events, collide=True)
        self.assertEqual((len(samples), len(events)), (2, 1))

    def test_observer_finishes_blocked_move(self):
        target = online.apply_delta(START, [0.15, 0, 0, 0, 0, 0])
        drone, world = Mock(), Mock()
        world.get_object_pose.side_effect = [START, target]
        with patch.dict(sys.modules, {"projectairsim.types": SimpleNamespace(Pose=dict)}):
            online.move(world, drone, target)
        drone.set_pose.assert_called_once()
        world.set_object_pose.assert_called_once_with("Drone1", drone.set_pose.call_args.args[0],
                                                      teleport=True)

    def test_collision_coordinates(self):
        # Simulate the game thread and verify that a stale reply cannot match.
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            save(folder / "reply.json", {"id": "stale", "collision": False})
            target = online.apply_delta(START, [0.15, 0, -0.25, 0, 0, 0])

            def respond(_):
                request = read(folder / "request.json")
                self.assertEqual(request["start"], [0, 0, 150, 0, 0, 0, 1])
                self.assertEqual(request["end"][:3], [15, 0, 175])
                save(folder / "reply.part", {"id": request["id"], "collision": True})
                (folder / "reply.part").replace(folder / "reply.json")

            with patch("evaluation.online.time.sleep", side_effect=respond):
                self.assertTrue(online.query_collision(folder, START, target))

    def test_loopback(self):
        # A real request per observation, with only UE calls substituted.
        pose = [START]
        world = SimpleNamespace(get_object_pose=lambda name: pose[0])

        def move(_, drone, target, reset=False):
            pose[0] = target

        with TemporaryDirectory() as tmp, HTTPServer(("127.0.0.1", 0), policy.Handler) as server:
            t = Thread(target=server.serve_forever, daemon=True)
            t.start()
            try:
                args = SimpleNamespace(out=Path(tmp), queries=Path(tmp), limit=3, instruction="test",
                                       policy=f"http://127.0.0.1:{server.server_port}/step")
                with (patch("evaluation.online.move", move),
                      patch("evaluation.online.observe", return_value=(PNG, True)),
                      patch("evaluation.online.query_collision", side_effect=[True, False])):
                    status = online.episode(args, world, None, {"warmup_frames":2}, START)
                self.assertEqual(status, "stop")
                self.assertEqual(len(list(Path(tmp).glob("*.png"))), 3)
                self.assertTrue(read(Path(tmp)/"00000.json")["collision"])
                self.assertFalse(read(Path(tmp)/"00001.json")["collision"])
                self.assertNotIn("collision", read(Path(tmp)/"00002.json"))
                p, q = unpack(read(Path(tmp)/"00002.json")["pose"])
                self.assertAlmostEqual(p[0], 0.15)
                self.assertAlmostEqual(math.degrees(yaw(q)), 15)
            finally:
                server.shutdown()
                t.join()


if __name__ == "__main__":
    unittest.main()
