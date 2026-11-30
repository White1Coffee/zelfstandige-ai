"""Entry point for the offline simulator and its loopback brain server."""
import argparse
import json
import logging
import socketserver
from pathlib import Path

from evo.body import HeadlessBody
from evo.brain import Brain
from evo.storage import Storage

ROOT = Path(__file__).resolve().parent
LOG = logging.getLogger("evo")


class Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        primary, storage = self.server.brain, self.server.storage
        agents = {0: (primary, storage)}
        pending = {}

        def add_agent(agent_id):
            brain = Brain({**primary.config, "seed": primary.config["seed"] + agent_id})
            extra = Storage(agent_dir / f"{agent_id}.sqlite")
            agents[agent_id] = (brain, extra)
            return brain, extra

        try:
            agent_dir = storage.path.with_name(storage.path.name + ".characters")
            with storage.db:
                storage.db.execute("CREATE TABLE IF NOT EXISTS retired_character (id INTEGER PRIMARY KEY)")
            retired = {row[0] for row in storage.db.execute("SELECT id FROM retired_character")}
            highest_id = max(retired, default=0)
            roster = []
            for path in sorted(agent_dir.glob("*.sqlite")):
                if path.stem.isdecimal() and 1 <= int(path.stem) <= 2_147_483_647:
                    agent_id = int(path.stem)
                    highest_id = max(highest_id, agent_id)
                    if agent_id in retired:
                        continue
                    brain, extra = add_agent(agent_id)
                    body = extra.restore(brain)
                    if body is not None:
                        roster.append({"id": agent_id, "body": body})
            self.reply({"body": None if 0 in retired else storage.restore(primary), "roster": roster,
                        "primary_retired": 0 in retired, "next_id": highest_id + 1,
                        "seconds": primary.config["step_seconds"], "rate": primary.config["need_rate"]})
            for line in iter(lambda: self.rfile.readline(65537), b""):
                if len(line) > 65536:
                    raise ValueError("Sensor packet too large")
                message = json.loads(line)
                agent_id = message.get("id", 0)
                if type(agent_id) is not int or not 0 <= agent_id <= 2_147_483_647:
                    raise ValueError("Invalid character ID")
                if message.get("command") == "save":
                    for _, entry in agents.values():
                        entry.db.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
                    self.reply({"id": agent_id, "saved": True})
                    continue
                if message.get("command") == "delete":
                    if agent_id in agents and agent_id not in retired:
                        with storage.db:
                            storage.db.execute("INSERT INTO retired_character VALUES (?)", (agent_id,))
                        retired.add(agent_id)
                        pending.pop(agent_id, None)
                        if agent_id:
                            agents.pop(agent_id)[1].db.close()
                    self.reply({"id": agent_id, "deleted": True})
                    continue
                if agent_id in retired:
                    continue
                brain, current = agents[agent_id] if agent_id in agents else add_agent(agent_id)
                if message.get("command") == "load":
                    pending.pop(agent_id, None)
                    self.reply({"id": agent_id, "body": current.restore(brain), "loaded": True})
                    continue
                observation, body = message["observation"], message["body"]
                previous = pending.get(agent_id)
                event = brain.learn(*previous, observation) if previous else None
                current.save(brain, body, event)
                # Resume from the same random state that selected this action.
                action, trace = brain.decide(observation)
                pending[agent_id] = (observation, action)
                self.reply({"id": agent_id, "action": action, "trace": trace, "age": brain.age,
                            "recent": list(brain.recent), "completed": event})
        except (OSError, ValueError, KeyError, TypeError, ArithmeticError) as exc:
            LOG.warning("Body connection ended: %s", exc)
        finally:
            primary.recent.clear()
            for agent_id, (_, extra) in agents.items():
                if agent_id:
                    extra.db.close()

    def reply(self, payload: dict) -> None:
        self.wfile.write(json.dumps(payload, allow_nan=False).encode() + b"\n")


class Server(socketserver.TCPServer):
    allow_reuse_address = True

    def __init__(self, brain: Brain, storage: Storage):
        self.brain, self.storage = brain, storage
        super().__init__(("127.0.0.1", brain.config["port"]), Handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs/default.json")
    parser.add_argument("--save", type=Path)
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--steps", type=int, default=500)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    if not (1 <= config["hidden"] <= 512 and 0 < config["step_seconds"] <= 1
            and 0 <= config["need_rate"] <= 1 and 0 <= config["exploration"] <= 1
            and 0 < config["learning_rate"] <= 1 and args.steps >= 0):
        parser.error("Ongeldige simulatieparameters.")
    brain = Brain(config)
    save = args.save or ROOT / "saves" / ("headless.sqlite" if args.headless else "evo.sqlite")
    storage = Storage(save)
    try:
        if not args.headless:
            with Server(brain, storage) as server:
                LOG.info("Brein luistert op 127.0.0.1:%s", config["port"])
                server.serve_forever()
            return
        body = HeadlessBody(config["need_rate"])
        saved = storage.restore(brain)
        if saved:
            body.x, body.z, body.yaw = saved["x"], saved["z"], saved["yaw"]
            body.needs, body.contact = saved["needs"], saved["contact"]
        for _ in range(args.steps):
            before = body.observe()
            action, _ = brain.decide(before)
            after = body.apply(action, config["step_seconds"])
            event = brain.learn(before, action, after)
            storage.save(brain, {"x": body.x, "z": body.z, "yaw": body.yaw,
                                 "needs": body.needs, "contact": body.contact}, event)
        LOG.info("EVO heeft %s cycli voltooid. Geheugen: %s", brain.age, save)
    except KeyboardInterrupt:
        LOG.info("EVO gestopt.")
    finally:
        storage.db.close()


if __name__ == "__main__":
    main()

