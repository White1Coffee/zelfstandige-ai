"""Headless body and world with the same sensor/action contract as Godot."""
import math
from typing import Any

INITIAL_NEEDS = {"hunger": 0.45, "thirst": 0.45, "fatigue": 0.28, "health": 1.0}
OBJECTS = (("red", -3.0, -4.0), ("blue", 3.0, -3.0), ("green", 0.0, 4.0),
           ("ochre", 2.0, 1.0), ("ochre", -2.0, 1.5))


class HeadlessBody:
    def __init__(self, rate: float, objects=OBJECTS):
        self.x = self.z = self.yaw = 0.0
        self.needs = INITIAL_NEEDS.copy()
        self.contact = False
        self.rate = rate
        self.objects = objects

    def depth(self, bearing: float) -> dict[str, Any]:
        heading = self.yaw + bearing
        vx, vz = math.sin(heading), -math.cos(heading)
        hit = "clear"
        length = 8.0
        for coord, speed in ((self.x, vx), (self.z, vz)):
            if abs(speed) > 1e-9:
                wall = ((8 if speed > 0 else -8) - coord) / speed
                if 0 <= wall < length:
                    length, hit = wall, "solid"
        for color, x, z in self.objects:
            dx, dz = x - self.x, z - self.z
            along = dx * vx + dz * vz
            across = dx * vz - dz * vx
            radius = 0.58 if color == "ochre" else 0.25
            if along > 0 and abs(across) < radius:
                front = max(0.0, along - math.sqrt(radius * radius - across * across))
                if front < length:
                    length, hit = front, "solid" if color == "ochre" else "fixture"
        return {"bearing": bearing, "distance": length, "hit": hit}

    def observe(self) -> dict[str, Any]:
        visible = []
        for color, x, z in self.objects:
            dx, dz = x - self.x, z - self.z
            distance = math.hypot(dx, dz)
            bearing = (math.atan2(dx, -dz) - self.yaw + math.pi) % math.tau - math.pi
            if (distance <= 8 and (abs(bearing) <= 1.15 or distance <= 1.3)
                    and self.depth(bearing)["distance"] >= distance - 0.59):
                visible.append(dict(color=color, distance=distance, bearing=bearing))
        return {"position": [self.x, 0.0, self.z], "contact": self.contact, "visible": visible,
                "yaw": self.yaw, "depth": [self.depth(index * 0.14) for index in range(-8, 9)],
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
                for color, ox, oz in self.objects))
            if not self.contact:
                self.x, self.z = x, z
        for name, multiplier in (("hunger", 1.0), ("thirst", 1.4), ("fatigue", 0.8)):
            self.needs[name] = min(1.0, self.needs[name] + seconds * self.rate * multiplier)
        if action == "use":
            sources = [item for item in self.observe()["visible"] if item["color"] != "ochre"
                       and item["distance"] <= 1.3 and abs(item["bearing"]) <= 1.25]
            if sources:
                color = min(sources, key=lambda item: item["distance"])["color"]
                name, relief = {"red": ("hunger", 0.55), "blue": ("thirst", 0.65),
                                "green": ("fatigue", 0.45)}[color]
                self.needs[name] = max(0.0, self.needs[name] - relief)
        if max(self.needs[key] for key in INITIAL_NEEDS if key != "health") >= 0.98:
            self.needs["health"] = max(0.0, self.needs["health"] - seconds * self.rate)
        return self.observe()

