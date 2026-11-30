"""Cognition consumes sensor packets and emits motor primitives."""
import math
import random
from collections import deque
from typing import Any

from evo.memory import Memory, cell, interaction_cue, position, relief
from evo.neural import Network, SOCIAL_FEATURES
from evo.planning import Planner
from evo.prediction import OUTCOMES, Predictor, actual

ACTIONS = ("forward", "left", "right", "use", "wait")
COLORS = ("red", "blue", "green", "ochre")
NEEDS = ("hunger", "thirst", "fatigue")


class Brain:
    def __init__(self, config: dict[str, Any]):
        self.config = config
        self.rng = random.Random(config["seed"])
        self.model = Network(22, config["hidden"], len(ACTIONS), self.rng)
        for row in self.model.encoder:
            row[-1:-1] = [0.0] * SOCIAL_FEATURES
        self.recent: deque[dict[str, Any]] = deque(maxlen=8)
        self.age = 0
        self.memory = Memory()
        self.predictor = Predictor(22 + SOCIAL_FEATURES, len(ACTIONS), config["seed"] + 1297)
        self.planner = Planner(config["step_seconds"])
        self.replay: deque[tuple[list[float], int, list[float]]] = deque(maxlen=48)
        self.replays = 0
        self.last_outcome: dict = {}
        self.observed_tick = -1
        self.observed_pose: list[float] = []
        self.novelty = 0.0

    def awareness(self, observation: dict) -> bool:
        return self.config.get("awareness", False) and "yaw" in observation

    def observe(self, observation: dict) -> None:
        pose = [*position(observation), observation["yaw"]]
        if self.observed_tick != self.age or self.observed_pose != pose:
            self.novelty = self.memory.observe(observation, self.age)
            self.observed_tick = self.age
            self.observed_pose = pose

    def perceive(self, observation: dict[str, Any]) -> list[float]:
        body = observation["needs"]
        # The nearest visible object in each color channel gets attention.
        channels = []
        for color in COLORS:
            visible = [item for item in observation["visible"]
                       if item["color"] == color and "character" not in item]
            if visible:
                item = min(visible, key=lambda item: item["distance"])
                channels.extend((1.0, item["distance"] / 8.0,
                                 math.sin(item["bearing"]), math.cos(item["bearing"])))
            else:
                channels.extend((0.0,) * 4)
        people = [item for item in observation["visible"] if "character" in item]
        closest = min(people, key=lambda item: item["distance"], default=None)
        social_vision = (1.0, closest["distance"] / 8.0,
                         math.sin(closest["bearing"]), math.cos(closest["bearing"])) if closest else (0.0,) * 4
        return [*(body[name] for name in NEEDS), body["energy"], body["health"],
                float(observation["contact"]), *channels, body.get("social", 0.0), *social_vision]

    def decide(self, observation: dict[str, Any], explore: bool = True) -> tuple[str, dict[str, Any]]:
        state = self.perceive(observation)
        values = self.model.values(state)
        # A small locomotion prior breaks initial symmetry and disperses exploration.
        prior = ([0.0, 0.12, 0.12, 0.0, 0.0] if observation["contact"]
                 else [0.10, 0.02, 0.02, 0.0, 0.0])
        score = [value + bias for value, bias in zip(values, prior)]
        thought = {}
        plan_weight = 1.0
        if self.awareness(observation):
            self.observe(observation)
            visits = self.memory.cells[cell(position(observation))][0]
            surprise = min(0.35, 2 * self.last_outcome.get("error", 0.0)) / math.sqrt(visits)
            curiosity = min(1.0, self.novelty + surprise)
            goal, path, aim, waypoint = self.planner.plan(observation, self.memory, self.age, curiosity)
            predictions = [self.predictor.predict(state, index) for index in range(len(ACTIONS))]
            trust = min(1.0, self.predictor.samples / 120)
            for index, action in enumerate(ACTIONS):
                outcome = predictions[index]
                effect = sum(outcome[4 + offset] * observation["needs"].get(need, 0.0)
                             for offset, need in enumerate((*NEEDS, "social")))
                if aim:
                    score[index] *= 0.22
                score[index] += aim.get(action, 0.0) + trust * (0.50 * effect - 0.36 * outcome[3])
            if goal:
                plan_weight = 0.25
            remembered = [item for item in self.memory.objects if item["last"] < self.age][:8]
            associations = [{**entry, "cue": cue, "confidence": self.memory.confidence(entry, self.age)}
                            for cue, entry in self.memory.associations.items()]
            thought = {"goal": goal, "subgoal": waypoint, "path": path, "curiosity": curiosity,
                       "position": position(observation), "yaw": observation["yaw"],
                       "map": self.memory.snapshot()["cells"], "objects": self.memory.objects,
                       "recalled": remembered, "associations": associations, "scores": dict(zip(ACTIONS, score)),
                       "forecasts": {action: dict(zip(OUTCOMES, value))
                                     for action, value in zip(ACTIONS, predictions)},
                       "last": self.last_outcome, "replays": self.replays}
        exploration = self.config["exploration"] * plan_weight
        exploratory = explore and self.rng.random() < exploration
        if exploratory:
            choice = self.rng.randrange(len(ACTIONS))
        else:
            best = max(score)
            choices = [i for i, value in enumerate(score) if value == best]
            choice = self.rng.choice(choices) if explore else choices[0]
        ordered = sorted(score, reverse=True)
        return ACTIONS[choice], {
            "values": dict(zip(ACTIONS, values)), "prior": dict(zip(ACTIONS, prior)),
            "margin": ordered[0] - ordered[1], "exploratory": exploratory,
            "attention": min(observation["visible"], key=lambda item: item["distance"], default=None),
            "neurons": self.model.activate(state), "weights": self.model.output,
            "awareness": thought,
        }

    def learn(self, before: dict[str, Any], action: str, after: dict[str, Any]) -> dict[str, Any]:
        # Relief is observed through interoception. No object-to-outcome table enters the brain.
        old, new = before["needs"], after["needs"]
        benefit = sum((old[name] - new[name]) * (0.25 + old[name]) for name in NEEDS)
        if "social" in old and "social" in new:
            benefit += (old["social"] - new["social"]) * 0.35
        reward = benefit - (0.08 if action == "forward" and after["contact"] else 0.0)
        target = reward + 0.45 * max(0.0, max(self.model.values(self.perceive(after))))
        error = self.model.train(self.perceive(before), ACTIONS.index(action), target,
                                 self.config["learning_rate"])
        self.age += 1
        event = {"tick": self.age, "action": action, "reward": reward, "error": error,
                 "position": after["position"], "needs": new, "visible": before["visible"],
                 "interactions": after.get("interactions", [])}
        if self.awareness(before) and self.awareness(after):
            state, index = self.perceive(before), ACTIONS.index(action)
            expected = self.predictor.predict(state, index)
            result = actual(before, action, after)
            self.predictor.fit(state, index, result)
            self.predictor.samples += 1
            error = sum((a - b) ** 2 for a, b in zip(expected, result)) / len(OUTCOMES)
            effects = relief(before, after)
            if action == "use":
                self.memory.associate(interaction_cue(before), action, effects, self.age)
            elif action == "forward":
                self.memory.movement(before, after, 2.4 * self.config["step_seconds"], self.age)
            self.last_outcome = {"action": action, "error": error,
                                 "expected": dict(zip(OUTCOMES, expected)),
                                 "actual": dict(zip(OUTCOMES, result))}
            self.planner.completed(action, effects, self.age)
            self.observe(after)
            if (action == "wait" or effects[2] > 0.10) and self.replay:
                candidates = list(self.replay)[::max(1, len(self.replay) // 8)]
                recalled = max(candidates, key=lambda entry: sum(abs(a - b) for a, b in zip(
                    self.predictor.predict(entry[0], entry[1]), entry[2])))
                self.predictor.fit(*recalled, rate=0.012)
                self.replays += 1
            self.replay.append((state, index, result))
            event["prediction_error"] = error
        self.recent.append(event)
        return event

    def awareness_snapshot(self) -> dict:
        return {"memory": self.memory.snapshot(), "predictor": self.predictor.snapshot(),
                "planner": self.planner.snapshot(), "replay": list(self.replay),
                "replays": self.replays, "last": self.last_outcome, "novelty": self.novelty,
                "observed_tick": self.observed_tick, "observed_pose": self.observed_pose}

    def restore_awareness(self, state: dict | None) -> None:
        if state is None:
            self.__init__(self.config)
            return
        self.memory.restore(state["memory"])
        self.predictor.restore(state["predictor"])
        self.planner.restore(state["planner"])
        self.replay = deque(state["replay"], maxlen=48)
        self.replays = state["replays"]
        self.last_outcome = state["last"]
        self.novelty = state["novelty"]
        self.observed_tick = state["observed_tick"]
        self.observed_pose = state.get("observed_pose", [])

