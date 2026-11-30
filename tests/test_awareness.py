import math
import tempfile
import unittest
from pathlib import Path

from evo.body import HeadlessBody
from evo.brain import Brain
from evo.experiment import TEST_WORLDS, TRAIN_WORLDS, config, prediction_error, return_to_source, samples, train
from evo.memory import Memory
from evo.storage import Storage


class AwarenessTests(unittest.TestCase):
    def test_object_memory_survives_occlusion_and_is_corrected(self):
        body = HeadlessBody(0.014, (("red", 0.0, -4.0),))
        memory = Memory()
        memory.observe(body.observe(), 1)
        body.objects = (("red", 1.6, -4.0), ("ochre", 0.0, -2.0))
        memory.observe(body.observe(), 2)
        self.assertTrue(any(item["color"] == "red" and abs(item["point"][0]) < 0.1 for item in memory.objects))
        self.assertTrue(any(value[2] == "blocked" for value in memory.cells.values()))
        body.yaw = math.pi
        memory.observe(body.observe(), 3)
        self.assertTrue(any(item["color"] == "red" for item in memory.objects))
        body.yaw = 0
        body.objects = (("red", 1.6, -4.0),)
        memory.observe(body.observe(), 4)
        red = [item for item in memory.objects if item["color"] == "red"]
        self.assertEqual(len(red), 1)
        self.assertAlmostEqual(red[0]["point"][0], 1.6)
        self.assertEqual(memory.cells[(0, 0)][0], 4)

    def test_counterevidence_and_age_weaken_association(self):
        memory = Memory()
        for tick in range(10):
            memory.associate("red", "use", [0.50, 0.0, 0.0, 0.0, 0.0], tick)
        entry = memory.associations["red:use"]
        strength = entry["effect"][0]
        confident = memory.confidence(entry, 9)
        self.assertLess(memory.confidence(entry, 1009), confident)
        for tick in range(10, 18):
            memory.associate("red", "use", [-0.50, 0.0, 0.0, 0.0, 0.0], tick)
        self.assertLess(entry["effect"][0], strength / 2)
        self.assertLess(memory.confidence(entry, 17), confident)
        self.assertEqual((entry["count"], entry["last"]), (18, 17))

    def test_prediction_improves_and_checkpoint_preserves_cognition(self):
        for seed in (5, 17, 31):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as directory:
                settings = config(seed)
                brain = Brain(settings)
                probe = list(samples(seed + 1000, TEST_WORLDS, 80))
                baseline = prediction_error(brain, probe)
                train(brain, list(samples(seed, TRAIN_WORLDS, 280)))
                trained = prediction_error(brain, probe)
                self.assertLess(trained, baseline * 0.5)
                self.assertGreater(brain.replays, 0)
                self.assertTrue(brain.memory.associations)
                body = HeadlessBody(0.014, TEST_WORLDS[0])
                brain.decide(body.observe(), explore=False)
                storage = Storage(Path(directory) / "test.sqlite")
                storage.save(brain, {"kind": "evo"})
                new_brain = Brain(settings)
                self.assertEqual(storage.restore(new_brain), {"kind": "evo"})
                storage.db.close()
                self.assertEqual(brain.memory.snapshot(), new_brain.memory.snapshot())
                self.assertEqual(brain.planner.snapshot(), new_brain.planner.snapshot())
                self.assertEqual(prediction_error(new_brain, probe), trained)
                self.assertEqual(brain.decide(body.observe(), False), new_brain.decide(body.observe(), False))

    def test_remembered_food_guides_action_before_it_is_visible(self):
        for seed in (5, 17, 31):
            with self.subTest(seed=seed):
                settings = config(seed)
                aware = Brain(settings)
                reactive = Brain(config(seed, False))
                world = TEST_WORLDS[0]
                result = return_to_source(aware, world, limit=30)
                self.assertTrue(result["initially_hidden"])
                self.assertTrue(result["retrieved_before_seeing"])
                self.assertTrue(result["success"])
                self.assertFalse(return_to_source(reactive, world, limit=30)["success"])

