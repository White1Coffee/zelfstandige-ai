"""Small online neural action-value model, initialized from scratch."""
import math
import random

FEATURE_VERSION = 2
SOCIAL_FEATURES = 5


class Network:
    def __init__(self, inputs: int, hidden: int, actions: int, rng: random.Random):
        self.encoder = [[rng.uniform(-0.5, 0.5) for _ in range(inputs + 1)]
                        for _ in range(hidden)]
        self.output = [[0.0] * (hidden + 1) for _ in range(actions)]

    def activate(self, state: list[float]) -> list[float]:
        return [math.tanh(sum(w * x for w, x in zip(row, [*state, 1.0])))
                for row in self.encoder]

    def values(self, state: list[float]) -> list[float]:
        hidden = [*self.activate(state), 1.0]
        return [sum(w * x for w, x in zip(row, hidden)) for row in self.output]

    def train(self, state: list[float], action: int, target: float, rate: float) -> float:
        hidden = self.activate(state)
        row = self.output[action]
        error = target - (sum(w * h for w, h in zip(row, hidden)) + row[-1])
        gradient = max(-1.0, min(1.0, error))
        for index, (weight, activation) in enumerate(zip(row, hidden)):
            delta = gradient * weight * (1 - activation**2)
            for feature, value in enumerate([*state, 1.0]):
                self.encoder[index][feature] += rate * delta * value
            row[index] += rate * gradient * activation
        row[-1] += rate * gradient
        return error

