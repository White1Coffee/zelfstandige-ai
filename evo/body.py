"""Headless body and world with the same sensor/action contract as Godot."""
import math
from typing import Any

INITIAL_NEEDS = {"hunger": 0.45, "thirst": 0.45, "fatigue": 0.28, "health": 1.0}
OBJECTS = (("red", -3.0, -4.0), ("blue", 3.0, -3.0), ("green", 0.0, 4.0),
           ("ochre", 2.0, 1.0), ("ochre", -2.0, 1.5))


class HeadlessBody:
    def __init__(self, rate: float):
        self.x = self.z = self.yaw = 0.0
        self.needs = INITIAL_NEEDS.copy()
        self.contact = False
        self.rate = rate

    def observe(self) -> dict[str, Any]:
        visible = []
        for color, x, z in OBJECTS:
            dx, dz = x - self.x, z - self.z
            distance = math.hypot(dx, dz)
            bearing = (math.atan2(dx, -dz) - self.yaw + math.pi) % math.tau - math.pi
            if distance <= 8 and (abs(bearing) <= 1.15 or distance <= 1.3):
                visible.append(dict(color=color, distance=distance, bearing=bearing))
        return {"position": [self.x, 0.0, self.z], "contact": self.contact, "visible": visible,
                "needs": {**self.needs, "energy": 1.0 - self.needs["fatigue"]}}

    def apply(self, action: str, seconds: float) -> dict[str, Any]:
        self.contact = False
        if action in ("left", "right"):
            self.yaw += (-1 if action == "left" else 1) * 2.8 * seconds
        elif action == "forward":
            x = self.x + math.sin(self.yaw) * 2.4 * seconds
            z = self.z - math.cos(self.yaw) * 2.4 * seconds
            self.contact = (max(abs(x), abs(z)) > 8 or any(
                color == "ochre" and math.hypot(x - ox, z - oz) < 0.8
                for color, ox, oz in OBJECTS))
            if not self.contact:
                self.x, self.z = x, z
        for name, multiplier in (("hunger", 1.0), ("thirst", 1.4), ("fatigue", 0.8)):
            self.needs[name] = min(1.0, self.needs[name] + seconds * self.rate * multiplier)
        if action == "use":
            color, x, z = min(OBJECTS[:3], key=lambda item: math.hypot(
                self.x - item[1], self.z - item[2]))
            if math.hypot(self.x - x, self.z - z) <= 1.3:
                name, relief = {"red": ("hunger", 0.55), "blue": ("thirst", 0.65),
                                "green": ("fatigue", 0.45)}[color]
                self.needs[name] = max(0.0, self.needs[name] - relief)
        if max(self.needs[key] for key in INITIAL_NEEDS if key != "health") >= 0.98:
            self.needs["health"] = max(0.0, self.needs["health"] - seconds * self.rate)
        return self.observe()

