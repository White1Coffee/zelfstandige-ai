"""Spatial and associative memory from egocentric sensor packets."""
import math
from typing import Any

Point = tuple[float, float]
Cell = tuple[int, int]
DRIVES = ("hunger", "thirst", "fatigue", "social", "health")
RANGE = 8.0


def position(obs: dict[str, Any]) -> Point:
    return obs["position"][0], obs["position"][2]


def distance(a: Point, b: Point) -> float:
    return math.dist(a, b)


def angle(value: float) -> float:
    return (value + math.pi) % math.tau - math.pi


def direction(a: Point, b: Point) -> float:
    return math.atan2(b[0] - a[0], a[1] - b[1])


def project(point: Point, yaw: float, length: float) -> Point:
    return point[0] + math.sin(yaw) * length, point[1] - math.cos(yaw) * length


def cell(point: Point) -> Cell:
    return round(point[0]), round(point[1])


def relief(before: dict, after: dict) -> list[float]:
    old, new = before["needs"], after["needs"]
    return [(new.get(key, 0) - old.get(key, 0)) * (1 if key == "health" else -1)
            for key in DRIVES]


def interaction_cue(obs: dict) -> str | None:
    near = [item for item in obs["visible"] if item["distance"] < 1.85
            and abs(item["bearing"]) < 1.25 and (item["color"] != "ochre" or "character" in item)]
    target = min(near, key=lambda item: item["distance"], default=None)
    if target is None:
        return None
    return "character" if "character" in target else target["color"]


class Memory:
    def __init__(self) -> None:
        self.cells: dict[Cell, list[int | str]] = {}
        self.objects: list[dict] = []
        self.associations: dict[str, dict] = {}
        self.barriers: dict[tuple[Cell, Cell], int] = {}

    def movement(self, before: dict, after: dict, stride: float, tick: int) -> None:
        origin = position(before)
        start = cell(origin)
        destination = cell(project(origin, before["yaw"], stride))
        if start == destination:
            destination = cell(project(origin, before["yaw"], max(0.85, stride)))
        edge = tuple(sorted((start, destination)))
        if after["contact"] and distance(origin, position(after)) < stride * 0.75:
            if not any("Botsing met " in event for event in after.get("interactions", [])):
                self.barriers[edge] = tick + 65
        elif distance(origin, position(after)) > stride * 0.65 and cell(position(after)) == destination:
            self.barriers.pop(edge, None)

    def barrier(self, source: Cell, destination: Cell, tick: int) -> bool:
        return self.barriers.get(tuple(sorted((source, destination))), 0) > tick

    def observe(self, obs: dict, tick: int) -> float:
        self.barriers = {edge: until for edge, until in self.barriers.items() if until > tick}
        origin, yaw = position(obs), obs["yaw"]
        here = cell(origin)
        visits = int(self.cells.get(here, [0])[0])
        self.cells[here] = [visits + 1, tick, "free"]
        discoveries = 0
        rays = obs.get("depth", [])
        for ray in rays:
            heading, depth = yaw + ray["bearing"], ray["distance"]
            for step in range(1, math.ceil(depth / 0.5)):
                point = cell(project(origin, heading, step * 0.5))
                if point not in self.cells:
                    discoveries += 1
                    self.cells[point] = [0, tick, "free"]
                elif self.blocked(point) and step * 0.5 < depth - 0.75:
                    # A deeper clear ray is evidence against a former barrier.
                    self.cells[point][2] = "free"
            if ray.get("hit") == "solid":
                point = cell(project(origin, heading, depth))
                if point != here and not self.cells.get(point, [0])[0]:
                    self.cells[point] = [0, tick, "blocked"]
        current = [(item["color"], project(origin, yaw + item["bearing"], item["distance"]))
                   for item in obs["visible"] if "character" not in item]
        retained = []
        for item in self.objects:
            point = tuple(item["point"])
            length = distance(origin, point)
            heading = angle(direction(origin, point) - yaw)
            seen = any(color == item["color"] and distance(point, found) <= 0.55
                       for color, found in current)
            checked = any(abs(angle(heading - ray["bearing"])) < 0.095
                          and ray["distance"] > length + 0.25 for ray in rays)
            if seen or not checked:
                retained.append(item)
        self.objects = retained
        for color, point in current:
            match = next((item for item in self.objects if color == item["color"]
                          and distance(point, tuple(item["point"])) <= 0.55), None)
            if match is None:
                discoveries += 3
                self.objects.append({"color": color, "point": list(point), "last": tick, "count": 1})
            elif match["last"] != tick:
                match.update(point=list(point), last=tick, count=match["count"] + 1)
        if len(self.cells) > 1600:
            recent = sorted(self.cells, key=lambda point: self.cells[point][1], reverse=True)
            self.cells = {point: self.cells[point] for point in recent[:1600]}
        self.objects = sorted(self.objects, key=lambda item: item["last"], reverse=True)[:96]
        return min(1.0, discoveries * 0.04 + 0.3 / (1 + visits))

    def associate(self, cue: str | None, action: str, effects: list[float], tick: int) -> None:
        if cue is None:
            return
        entry = self.associations.setdefault(f"{cue}:{action}", {
            "count": 0, "last": tick, "effect": [0.0] * len(DRIVES), "variance": [0.0] * len(DRIVES)})
        entry["count"] += 1
        entry["last"] = tick
        rate = max(0.12, 1 / entry["count"])
        for index, value in enumerate(effects):
            delta = value - entry["effect"][index]
            entry["effect"][index] += rate * delta
            entry["variance"][index] = (1 - rate) * (entry["variance"][index] + rate * delta * delta)

    def confidence(self, entry: dict, tick: int) -> float:
        return (entry["count"] / (entry["count"] + 3) /
                (1 + 4 * sum(entry["variance"])) / (1 + (tick - entry["last"]) / 2000))

    def blocked(self, point: Cell) -> bool:
        return self.cells.get(point, [0, 0, "unknown"])[2] == "blocked"

    def snapshot(self) -> dict:
        return {"cells": [[*point, *value] for point, value in self.cells.items()],
                "objects": self.objects, "associations": self.associations,
                "barriers": [[*a, *b, until] for (a, b), until in self.barriers.items()]}

    def restore(self, state: dict) -> None:
        self.cells = {(x, z): [visits, tick, status]
                      for x, z, visits, tick, status in state.get("cells", [])}
        self.objects = state.get("objects", [])
        self.associations = state.get("associations", {})
        self.barriers = {((ax, az), (bx, bz)): until
                         for ax, az, bx, bz, until in state.get("barriers", [])}

