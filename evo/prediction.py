"""Online action-conditioned neural transition model."""
import math
import random

from evo.memory import angle, position, relief
from evo.neural import Network

OUTCOMES = ("right", "forward", "yaw", "collision", "hunger", "thirst", "fatigue",
            "social", "health", "red", "blue", "green", "ochre", "character", "interaction")


def actual(before: dict, action: str, after: dict) -> list[float]:
    x, z = position(before)
    dx, dz = position(after)
    dx, dz = dx - x, dz - z
    yaw = before["yaw"]
    effects = relief(before, after)
    cues = {"character" if "character" in item else item["color"] for item in after["visible"]}
    return [dx * math.cos(yaw) + dz * math.sin(yaw), dx * math.sin(yaw) - dz * math.cos(yaw),
            angle(after["yaw"] - yaw), float(after["contact"]), *effects,
            *(float(cue in cues) for cue in OUTCOMES[9:14]),
            float(action == "use" and max(effects[:4]) > 0.03)]


class Predictor:
    def __init__(self, features: int, actions: int, seed: int):
        self.network = Network(features + actions, 18, len(OUTCOMES), random.Random(seed))
        self.actions = actions
        self.samples = 0

    def inputs(self, state: list[float], action: int) -> list[float]:
        return [*state, *(float(index == action) for index in range(self.actions))]

    def predict(self, state: list[float], action: int) -> list[float]:
        outputs = self.network.values(self.inputs(state, action))
        for index in (3, *range(9, 15)):
            outputs[index] = max(0.0, min(1.0, outputs[index]))
        return outputs

    def fit(self, state: list[float], action: int, target: list[float], rate: float = 0.022) -> None:
        inputs = self.inputs(state, action)
        hidden = self.network.activate(inputs)
        outputs = self.network.output
        errors = [max(-1.0, min(1.0, wanted - (sum(w * h for w, h in zip(row, hidden)) + row[-1])))
                  for wanted, row in zip(target, outputs)]
        for index, activation in enumerate(hidden):
            gradient = sum(error * row[index] for error, row in zip(errors, outputs)) * (1 - activation ** 2)
            for feature, value in enumerate([*inputs, 1.0]):
                self.network.encoder[index][feature] += rate * gradient * value
        for row, error in zip(outputs, errors):
            for index, feature in enumerate([*hidden, 1.0]):
                row[index] += rate * error * feature

    def snapshot(self) -> dict:
        return {"encoder": self.network.encoder, "output": self.network.output, "samples": self.samples}

    def restore(self, state: dict) -> None:
        self.network.encoder = state["encoder"]
        self.network.output = state["output"]
        self.samples = state["samples"]

