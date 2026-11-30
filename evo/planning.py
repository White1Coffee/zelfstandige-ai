"""Bounded route search and action evaluation over remembered terrain."""
import heapq
import math
from typing import Any

from evo.memory import Cell, DRIVES, Memory, angle, cell, direction, distance, position, project

NEIGHBORS = [(x, z) for x in (-1, 0, 1) for z in (-1, 0, 1) if x or z]


def route(memory: Memory, start: Cell, goal: Cell, tick: int) -> list[Cell]:
    queue = [(distance(start, goal), 0.0, start)]
    parents: dict[Cell, Cell] = {}
    costs = {start: 0.0}
    for _ in range(240):
        if not queue:
            break
        _, cost, point = heapq.heappop(queue)
        if cost > costs[point]:
            continue
        if point == goal:
            result = []
            while point != start:
                result.append(point)
                point = parents[point]
            return result[::-1]
        for dx, dz in NEIGHBORS:
            nxt = (point[0] + dx, point[1] + dz)
            if memory.blocked(nxt) or memory.barrier(point, nxt, tick) or (dx and dz and
                    (memory.blocked((nxt[0], point[1])) or memory.blocked((point[0], nxt[1])))):
                continue
            candidate = cost + math.hypot(dx, dz) + (0.28 if nxt not in memory.cells else 0.0)
            if candidate < costs.get(nxt, math.inf):
                costs[nxt] = candidate
                parents[nxt] = point
                heapq.heappush(queue, (candidate + distance(nxt, goal), candidate, nxt))
    return []


class Planner:
    def __init__(self, seconds: float):
        self.seconds = seconds
        self.goal: dict[str, Any] | None = None
        self.started = 0
        self.cooldown: dict[str, int] = {}
        self.progress = 0.0
        self.progress_tick = 0

    def candidates(self, obs: dict, memory: Memory, tick: int, novelty: float) -> list[dict]:
        origin = position(obs)
        needs = obs["needs"]
        goals = []
        for item in memory.objects:
            point = item["point"]
            color = item["color"]
            if color == "ochre":
                continue
            entry = memory.associations.get(f"{color}:use")
            drive = None
            confidence = 0.0
            value = 0.0
            if entry:
                strengths = [max(0.0, effect) * needs.get(name, 0)
                             for name, effect in zip(DRIVES[:-1], entry["effect"])]
                index = max(range(len(strengths)), key=strengths.__getitem__)
                drive, value = DRIVES[index], strengths[index]
                confidence = memory.confidence(entry, tick)
                if needs.get(drive, 0) < 0.18 or value < 0.025:
                    continue
            length = distance(origin, tuple(point))
            score = (3.6 * value * confidence + 0.12 if entry else 0.38 + 0.12 * novelty)
            score -= 0.029 * length
            goals.append({"id": f"{color}:{cell(tuple(point))}", "type": "resource" if entry else "inspect",
                          "point": point, "drive": drive, "cue": color, "score": score,
                          "confidence": confidence, "last": item["last"]})
        # Look at unvisited cells a short distance from the body.
        yaw = obs["yaw"]
        for offset in (0.0, -0.8, 0.8, -1.6, 1.6, math.pi):
            target = cell(project(origin, yaw + offset, 3.0))
            if memory.blocked(target):
                continue
            visits = int(memory.cells.get(target, [0])[0])
            score = (0.15 if target in memory.cells else 0.23) + 0.12 * novelty
            score -= abs(offset) * 0.017 + min(visits, 10) * 0.025
            goals.append({"id": f"explore:{target}", "type": "explore", "point": list(target),
                          "drive": None, "score": score})
        return sorted((goal for goal in goals if tick >= self.cooldown.get(goal["id"], 0)),
                      key=lambda goal: goal["score"], reverse=True)

    def abandon(self, tick: int, delay: int) -> None:
        if self.goal:
            self.cooldown[self.goal["id"]] = tick + delay
        self.goal = None

    def completed(self, action: str, effects: list[float], tick: int) -> None:
        if self.goal and self.goal["type"] != "explore" and action == "use":
            self.abandon(tick, 3 if max(effects) > 0.03 else 12)

    def plan(self, obs: dict, memory: Memory, tick: int, novelty: float) -> tuple:
        origin, yaw = position(obs), obs["yaw"]
        self.cooldown = {key: until for key, until in self.cooldown.items() if until > tick}
        candidates = self.candidates(obs, memory, tick, novelty)
        indexed = {goal["id"]: goal for goal in candidates}
        if self.goal:
            if self.goal["type"] != "explore" and self.goal["id"] not in indexed:
                self.abandon(tick, 6)
            else:
                self.goal = indexed.get(self.goal["id"], self.goal)
                length = distance(origin, tuple(self.goal["point"]))
                if length < self.progress - 0.32:
                    self.progress, self.progress_tick = length, tick
                if ((self.goal["type"] == "explore" and length < 0.66) or
                        tick - self.progress_tick > 15 or tick - self.started > 65):
                    self.abandon(tick, 27)
                elif candidates and candidates[0]["score"] > self.goal["score"] + 0.31:
                    self.abandon(tick, 4)
        if self.goal is None:
            self.goal = next((entry for entry in candidates if entry["id"] not in self.cooldown), None)
            if self.goal:
                self.started = self.progress_tick = tick
                self.progress = distance(origin, tuple(self.goal["point"]))
        if not self.goal:
            return None, [], {}, None
        target = tuple(self.goal["point"])
        length = distance(origin, target)
        visible = any(item["color"] == self.goal.get("cue") and "character" not in item
                      and distance(project(origin, yaw + item["bearing"], item["distance"]), target) < 0.60
                      for item in obs["visible"])
        angle_to_goal = angle(direction(origin, target) - yaw)
        start, end = cell(origin), cell(target)
        path = route(memory, start, end, tick)
        if memory.blocked(end) and not path:
            approaches = [candidate for dx, dz in NEIGHBORS
                          if not memory.blocked(candidate := (end[0] + dx, end[1] + dz))]
            for alternative in sorted(approaches, key=lambda point: distance(origin, point)):
                path = route(memory, start, alternative, tick)
                if path or start == alternative:
                    break
        waypoint = path[0] if len(path) >= 2 else target
        if length < 1.65 and visible and self.goal["type"] != "explore":
            waypoint = target
        if not path and distance(origin, waypoint) > 1.65:
            self.abandon(tick, 22)
            return None, [], {}, None
        desired = angle(direction(origin, waypoint) - yaw)
        turn = 2.8 * self.seconds
        stride = 2.4 * self.seconds
        aim = {"forward": 1.20 - 1.45 * abs(desired),
               "left": 0.20 + 0.90 * (abs(desired) - abs(angle(desired + turn))),
               "right": 0.20 + 0.90 * (abs(desired) - abs(angle(desired - turn))),
               "use": -1.8, "wait": -1.25}
        future = cell(project(origin, yaw, stride))
        if obs["contact"] or (future != start and
                (memory.blocked(future) or memory.barrier(start, future, tick))):
            aim["forward"] -= 2.2
        if self.goal["type"] != "explore" and visible and length <= 1.30 and abs(angle_to_goal) < 1.05:
            aim["use"] = 2.4
        return self.goal, path, aim, waypoint

    def snapshot(self) -> dict:
        return {"goal": self.goal, "started": self.started, "cooldown": self.cooldown,
                "progress": self.progress, "progress_tick": self.progress_tick}

    def restore(self, state: dict) -> None:
        self.goal = state["goal"]
        self.started = state["started"]
        self.cooldown = state["cooldown"]
        self.progress = state["progress"]
        self.progress_tick = state["progress_tick"]

