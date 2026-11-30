import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from evo.body import HeadlessBody
from evo.brain import Brain
from evo.storage import Storage
from main import ROOT, Server

CONFIG = json.loads((ROOT / "configs/default.json").read_text(encoding="utf-8"))


def trial(distance: float) -> HeadlessBody:
    body = HeadlessBody(CONFIG["need_rate"])
    body.x, body.z = -3.0, -4.0 + distance
    body.needs["hunger"] = 0.85
    return body


def checkpoint(body: HeadlessBody) -> dict:
    return {"x": body.x, "z": body.z, "yaw": body.yaw,
            "contact": body.contact, "needs": body.needs}


class SimulationTests(unittest.TestCase):
    def test_physiology_and_limited_vision(self):
        body = HeadlessBody(CONFIG["need_rate"])
        before = body.observe()
        self.assertNotIn("green", [item["color"] for item in before["visible"]])
        after = body.apply("forward", 0.25)
        self.assertLess(after["position"][2], before["position"][2])
        self.assertGreater(after["needs"]["thirst"], before["needs"]["thirst"])
        body.z = -7.9
        self.assertTrue(body.apply("forward", 0.25)["contact"])

    def test_seeded_training_improves_on_held_out_distances(self):
        config = {**CONFIG, "exploration": 1.0, "awareness": False}
        brain = Brain(config)
        distances = (0.53, 0.91, 1.27, 4.1, 5.0, 5.65)

        def evaluate(agent):
            correct = 0
            for distance in distances:
                body = trial(distance)
                before = body.observe()
                action, _ = agent.decide(before, explore=False)
                after = body.apply(action, config["step_seconds"])
                if (after["needs"]["hunger"] < before["needs"]["hunger"]) == (distance <= 1.3):
                    correct += 1
            return correct

        baseline = evaluate(brain)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "training.sqlite"
            storage = Storage(path)
            for tick in range(300):
                body = trial((0.45, 0.8, 1.2, 4.0, 4.8, 5.8)[tick % 6])
                before = body.observe()
                action, _ = brain.decide(before)
                after = body.apply(action, config["step_seconds"])
                storage.save(brain, checkpoint(body), brain.learn(before, action, after))
            learned = evaluate(brain)
            self.assertEqual(baseline, 3)
            self.assertEqual(learned, 6)
            storage.db.close()
            storage = Storage(path)
            restored = Brain(config)
            self.assertEqual(storage.restore(restored), checkpoint(body))
            self.assertEqual(restored.age, 300)
            self.assertEqual(restored.model.encoder, brain.model.encoder)
            self.assertEqual(restored.model.output, brain.model.output)
            self.assertEqual(restored.rng.getstate(), brain.rng.getstate())
            self.assertEqual(evaluate(restored), learned)
            self.assertEqual(storage.db.execute("SELECT COUNT(*) FROM experience").fetchone()[0], 300)
            storage.db.close()

    def test_loopback_transport_and_resume(self):
        with tempfile.TemporaryDirectory() as folder:
            save = Path(folder) / "live.sqlite"
            config = {**CONFIG, "port": 0}
            brain = Brain(config)

            def serve():
                storage = Storage(save)
                with Server(brain, storage) as server:
                    address.append(server.server_address)
                    ready.set()
                    for _ in range(3):
                        server.handle_request()
                storage.db.close()

            address = []
            ready = threading.Event()
            worker = threading.Thread(target=serve, daemon=True)
            worker.start()
            self.assertTrue(ready.wait(3))
            body = HeadlessBody(config["need_rate"])

            def exchange(stream, payload=None):
                if payload is not None:
                    stream.write(json.dumps(payload).encode() + b"\n")
                    stream.flush()
                return json.loads(stream.readline())

            with socket.create_connection(address[0], timeout=3) as connection:
                with connection.makefile("rwb") as stream:
                    self.assertIsNone(exchange(stream)["body"])
                    alternate = {**checkpoint(body), "needs": body.needs.copy(),
                                 "kind": "atlas", "x": 3.0}
                    other = exchange(stream, {"id": 1, "observation": body.observe(), "body": alternate})
                    self.assertEqual((other["id"], other["age"]), (1, 0))
                    reply = exchange(stream, {"observation": body.observe(), "body": checkpoint(body)})
                    self.assertEqual(reply["age"], 0)
                    self.assertTrue(exchange(stream, {"command": "save"})["saved"])
                    after = body.apply(reply["action"], config["step_seconds"])
                    reply = exchange(stream, {"observation": after, "body": checkpoint(body)})
                    self.assertEqual(reply["completed"]["tick"], 1)
                    self.assertEqual(exchange(stream, {"command": "load"})["body"], checkpoint(body))
                    reply = exchange(stream, {"observation": body.observe(), "body": checkpoint(body)})
                    self.assertIsNone(reply["completed"])
            with socket.create_connection(address[0], timeout=3) as connection:
                with connection.makefile("rwb") as stream:
                    hello = exchange(stream)
                    self.assertEqual(hello["body"], checkpoint(body))
                    self.assertEqual(hello["roster"], [{"id": 1, "body": alternate}])
                    reply = exchange(stream, {"id": 1, "observation": body.observe(), "body": alternate})
                    self.assertEqual(reply["age"], 0)
                    self.assertTrue(exchange(stream, {"id": 1, "command": "delete"})["deleted"])
                    self.assertTrue(exchange(stream, {"id": 0, "command": "delete"})["deleted"])
            with socket.create_connection(address[0], timeout=3) as connection:
                with connection.makefile("rwb") as stream:
                    hello = exchange(stream)
                    self.assertTrue(hello["primary_retired"])
                    self.assertIsNone(hello["body"])
                    self.assertEqual(hello["roster"], [])
                    self.assertEqual(hello["next_id"], 2)
            worker.join(3)
            self.assertFalse(worker.is_alive())

    @unittest.skipUnless(os.getenv("EVO_GODOT"), "Set EVO_GODOT to the Godot 4 console executable")
    def test_godot_runs_autonomously(self):
        with tempfile.TemporaryDirectory() as folder:
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                port = listener.getsockname()[1]
            folder = Path(folder)
            config_path = folder / "config.json"
            config_path.write_text(json.dumps({**CONFIG, "port": port}), encoding="utf-8")
            save = folder / "godot.sqlite"
            brain = subprocess.Popen([sys.executable, str(ROOT / "main.py"), "--config",
                                      str(config_path), "--save", str(save)],
                                     stderr=subprocess.PIPE, text=True)
            try:
                self.assertIn("luistert", brain.stderr.readline())
                display = ["--resolution", "720x450"] if os.getenv("EVO_RENDERED_TEST") == "1" else ["--headless"]
                result = subprocess.run(
                    [os.environ["EVO_GODOT"], *display, "--path", str(ROOT / "simulation"),
                     "--", f"--port={port}", "--smoke=12", "--smoke-party"],
                    capture_output=True, text=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("moved=true characters=3", result.stdout)
                self.assertIn("EVO_LAYOUT visible=true", result.stdout)
                self.assertNotIn("ERROR", result.stderr)
                storage = Storage(save)
                self.assertGreaterEqual(storage.db.execute("SELECT COUNT(*) FROM experience").fetchone()[0], 12)
                storage.db.close()
                for agent_id, kind in [(1, "evo"), (2, "atlas")]:
                    store = Storage(save.with_name(save.name + ".characters") / f"{agent_id}.sqlite")
                    agent = Brain({**CONFIG, "seed": CONFIG["seed"] + agent_id})
                    self.assertEqual(store.restore(agent)["kind"], kind)
                    self.assertGreaterEqual(agent.age, 12)
                    store.db.close()
            finally:
                brain.terminate()
                brain.communicate(timeout=5)

    @unittest.skipUnless(os.getenv("EVO_GODOT"), "Set EVO_GODOT to the Godot 4 console executable")
    def test_godot_interactions(self):
        result = subprocess.run(
            [os.environ["EVO_GODOT"], "--headless", "--path", str(ROOT / "simulation"),
             "--quit-after", "300", "--", "--interaction-smoke"],
            capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("placement=true solid_item=true used_item=true both_react=true separated=true greeted=true removed=true",
                      result.stdout)
        self.assertNotIn("ERROR", result.stderr)

