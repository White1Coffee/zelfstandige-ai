"""Cognition consumes sensor packets and emits motor primitives."""
import math
import random
from collections import deque
from typing import Any

from evo.neural import Network, SOCIAL_FEATURES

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
        exploratory = explore and self.rng.random() < self.config["exploration"]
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
        }

    def learn(self, before: dict[str, Any], action: str, after: dict[str, Any]) -> dict[str, Any]:
        # Relief is observed through interoception. No object-to-outcome table enters the brain.
        old, new = before["needs"], after["needs"]
        relief = sum((old[name] - new[name]) * (0.25 + old[name]) for name in NEEDS)
        if "social" in old and "social" in new:
            relief += (old["social"] - new["social"]) * 0.35
        reward = relief - (0.08 if action == "forward" and after["contact"] else 0.0)
        target = reward + 0.45 * max(0.0, max(self.model.values(self.perceive(after))))
        error = self.model.train(self.perceive(before), ACTIONS.index(action), target,
                                 self.config["learning_rate"])
        self.age += 1
        event = {"tick": self.age, "action": action, "reward": reward, "error": error,
                 "position": after["position"], "needs": new, "visible": before["visible"],
                 "interactions": after.get("interactions", [])}
        self.recent.append(event)
        return event

