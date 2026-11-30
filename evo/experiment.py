"""Reproducible held-out Awareness experiments. Run with python -m evo.experiment."""
import argparse
import json
import math
import random
from pathlib import Path
from tempfile import TemporaryDirectory

from evo.body import HeadlessBody
from evo.brain import ACTIONS, Brain
from evo.memory import Memory, position
from evo.prediction import OUTCOMES, actual
from evo.storage import Storage

ROOT = Path(__file__).resolve().parents[1]
TRAIN_WORLDS = (
    (("red", -2.0, -4.0), ("blue", 2.0, -2.0), ("ochre", 0.0, 0.0)),
    (("red", 3.0, 2.0), ("blue", -4.0, 1.0), ("ochre", 1.0, -2.0)),
)
TEST_WORLDS = (
    (("red", 0.0, -4.5), ("blue", -4.0, 1.0), ("ochre", 2.0, -1.0)),
    (("red", 2.1, -4.2), ("blue", 4.0, 1.0), ("ochre", 0.4, -1.7)),
    (("red", -2.5, -4.5), ("blue", 3.0, 2.0), ("ochre", -1.25, -2.4), ("ochre", -1.7, -1.0)),
    (("red", 0.0, -5.0), ("blue", 4.0, -1.0), ("ochre", 0.0, -1.65)),
)


def config(seed: int, awareness: bool = True) -> dict:
    defaults = json.loads((ROOT / "configs/default.json").read_text(encoding="utf-8"))
    return {**defaults, "seed": seed, "awareness": awareness, "exploration": 0.0}


def samples(seed: int, worlds: tuple, count: int):
    rng = random.Random(seed)
    for index in range(count):
        world = worlds[index % len(worlds)]
        body = HeadlessBody(0.014, world)
        source = world[(index // len(worlds)) % len(world)]
        bearing = rng.uniform(-math.pi, math.pi)
        radius = rng.uniform(0.45, 3.6)
        body.x = min(7.6, max(-7.6, source[1] + math.sin(bearing) * radius))
        body.z = min(7.6, max(-7.6, source[2] - math.cos(bearing) * radius))
        body.yaw = bearing + math.pi + rng.uniform(-1.0, 1.0)
        for need in ("hunger", "thirst", "fatigue"):
            body.needs[need] = rng.uniform(0.25, 0.93)
        action = "use" if index % 5 == 0 else rng.choice(ACTIONS)
        before = body.observe()
        yield before, action, body.apply(action, 0.25)


def train(brain: Brain, transitions: list) -> None:
    for before, action, after in transitions:
        brain.learn(before, action, after)
    # Start the new test habitat with the learned model and associations.
    # Coordinates from the training arenas do not describe the test arena.
    brain.memory.cells.clear()
    brain.memory.objects.clear()
    brain.memory.barriers.clear()
    brain.observed_tick = -1


def prediction_error(brain: Brain, transitions: list) -> float:
    squared = 0.0
    for before, action, after in transitions:
        predicted = brain.predictor.predict(brain.perceive(before), ACTIONS.index(action))
        squared += sum((want - found) ** 2 for want, found in zip(actual(before, action, after), predicted))
    return squared / (len(transitions) * len(OUTCOMES))


def return_to_source(brain: Brain, world: tuple, limit: int = 85, sighting: bool = True) -> dict:
    body = HeadlessBody(0.014, world)
    food = world[0][1:]
    body.needs.update(hunger=0.88, thirst=0.14, fatigue=0.14)
    body.yaw = math.atan2(food[0], -food[1])
    seen = body.observe()
    # One real sighting. For occlusion worlds, take the sighting before
    # placing the obstacle at evaluation time.
    if not any(item["color"] == "red" for item in seen["visible"]):
        body.objects = world[:2]
        seen = body.observe()
        body.objects = world
    if sighting and brain.awareness(seen):
        brain.memory.observe(seen, brain.age)
    body.yaw += math.pi
    hidden = not any(item["color"] == "red" for item in body.observe()["visible"])
    closest = math.dist(position(body.observe()), food)
    retrieved_before_seeing = False
    for step in range(1, limit + 1):
        before = body.observe()
        action, _ = brain.decide(before, explore=False)
        goal = brain.planner.goal
        if goal and goal.get("cue") == "red" and not any(
                item["color"] == "red" for item in before["visible"]):
            retrieved_before_seeing = True
        after = body.apply(action, 0.25)
        brain.learn(before, action, after)
        closest = min(closest, math.dist(position(after), food))
        if after["needs"]["hunger"] < before["needs"]["hunger"] - 0.15:
            return {"success": True, "steps": step, "initially_hidden": hidden,
                    "retrieved_before_seeing": retrieved_before_seeing, "closest": round(closest, 3)}
    return {"success": False, "steps": limit, "initially_hidden": hidden,
            "retrieved_before_seeing": retrieved_before_seeing, "closest": round(closest, 3)}


def relocation(world: tuple) -> bool:
    body = HeadlessBody(0.014, world[:2])
    memory = Memory()
    old = world[0][1:]
    body.yaw = math.atan2(old[0], -old[1])
    memory.observe(body.observe(), 0)
    moved = (old[0] + 1.55, old[1] + 0.45)
    body.objects = (("red", *moved), world[1])
    memory.observe(body.observe(), 1)
    red = [item for item in memory.objects if item["color"] == "red"]
    return len(red) == 1 and math.dist(red[0]["point"], moved) < 0.05


def run(seeds: list[int], training_steps: int) -> dict:
    rows = []
    for seed in seeds:
        training = list(samples(seed, TRAIN_WORLDS, training_steps))
        evaluation = list(samples(seed + 1000, TEST_WORLDS, 160))
        novice = Brain(config(seed))
        trained = Brain(config(seed))
        train(trained, training)
        row = {"seed": seed, "initial_mse": prediction_error(novice, evaluation),
               "trained_mse": prediction_error(trained, evaluation), "navigation": {}}
        with TemporaryDirectory() as directory:
            storage = Storage(Path(directory) / "restart.sqlite")
            storage.save(trained, {})
            restored = Brain(config(seed))
            storage.restore(restored)
            storage.db.close()
            row["restart_same_mse"] = prediction_error(restored, evaluation) == row["trained_mse"]
        for label, awareness, trained_flag, sighting in (
            ("awareness_trained", True, True, True), ("awareness_untrained", True, False, True),
            ("reactive_trained", False, True, True), ("reactive_untrained", False, False, True),
            ("awareness_without_sighting", True, True, False),
        ):
            results = []
            for world in TEST_WORLDS:
                agent = Brain(config(seed, awareness))
                if trained_flag:
                    train(agent, training)
                results.append(return_to_source(agent, world, sighting=sighting))
            row["navigation"][label] = results
        rows.append(row)
    return {"training_steps": training_steps, "held_out_transitions_per_seed": 160,
            "relocation": [relocation(world) for world in TEST_WORLDS], "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=[5, 17, 31])
    parser.add_argument("--training-steps", type=int, default=400)
    args = parser.parse_args()
    if args.training_steps < 1:
        parser.error("training steps must be positive")
    print(json.dumps(run(args.seeds, args.training_steps), indent=2))


if __name__ == "__main__":
    main()

