"""Atomically checkpoint model, physiology and completed experience."""
import json
import sqlite3
from pathlib import Path
from typing import Any

from evo.brain import Brain
from evo.neural import FEATURE_VERSION, SOCIAL_FEATURES


class Storage:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS experience (tick INTEGER PRIMARY KEY, event TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);
        """)

    def restore(self, brain: Brain) -> dict[str, Any] | None:
        row = self.db.execute("SELECT payload FROM checkpoint WHERE id=1").fetchone()
        if row is None:
            return None
        checkpoint = json.loads(row[0])
        if checkpoint["version"] not in (1, FEATURE_VERSION) or len(checkpoint["encoder"]) != brain.config["hidden"]:
            raise ValueError("Incompatible checkpoint. Select a different --save path.")
        if checkpoint["version"] == 1:
            for weights in checkpoint["encoder"]:
                weights[-1:-1] = [0.0] * SOCIAL_FEATURES
        brain.restore_awareness(checkpoint.get("awareness"))
        brain.model.encoder = checkpoint["encoder"]
        brain.model.output = checkpoint["output"]
        brain.age = checkpoint["age"]
        rng_version, rng_state, gaussian = checkpoint["rng"]
        brain.rng.setstate((rng_version, tuple(rng_state), gaussian))
        rows = self.db.execute("SELECT event FROM experience ORDER BY tick DESC LIMIT 8").fetchall()
        brain.recent.clear()
        brain.recent.extend(json.loads(row[0]) for row in reversed(rows))
        return checkpoint["body"]

    def save(self, brain: Brain, body: dict[str, Any], event: dict[str, Any] | None = None) -> None:
        checkpoint = {"version": FEATURE_VERSION, "age": brain.age, "encoder": brain.model.encoder,
                      "output": brain.model.output, "rng": brain.rng.getstate(), "body": body,
                      "awareness": (brain.awareness_snapshot()
                                    if brain.config.get("awareness") or brain.observed_tick >= 0 else None)}
        with self.db:
            if event is not None:
                self.db.execute("INSERT INTO experience VALUES (?, ?)",
                                (event["tick"], json.dumps(event)))
            self.db.execute("REPLACE INTO checkpoint VALUES (1, ?)", (json.dumps(checkpoint),))

