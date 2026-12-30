import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from uuid import uuid4

from benchmark.audit import inspect_order
from lab.pipes import Cluster, ROOT
from protocol.rpc import call
from settings import AGENTS, WORKERS


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


class Demonstration:
    def __init__(self, cluster, folder, delay):
        self.cluster = cluster
        self.folder = folder
        self.delay = delay
        self.start = monotonic()
        self.lock = Lock()
        self.data = dict(run=str(uuid4()), started=datetime.now(timezone.utc).isoformat(),
                         transport="HTTP/1.1 + A2A JSON-RPC / OS pipes", events=[],
                         status="running", nodes={}, orders=[], checks={})

    def now(self):
        return round((monotonic() - self.start) * 1000, 2)

    def publish(self, event, **details):
        with self.lock:
            entry = dict(ms=self.now(), event=event, **details)
            self.data["events"].append(entry)
            print(entry["ms"], event, details.get("name", ""), flush=True)
            contents = json.dumps(self.data, ensure_ascii=False, indent=2)
            temp = self.folder / "processes.tmp"
            temp.write_text(contents, encoding="utf8")
            temp.replace(self.folder / "processes.json")

    def snapshot(self):
        states = {n: self.cluster(n, "/control") for n in AGENTS}
        return {n: {k: value[k] for k in ("pid", "instance", "version", "protocol", "engine")}
                for n, value in states.items()}

    def order(self, name, sku, expected, policy="none", extra=False):
        item = dict(id=name, sku=sku, qty=1, zone="A", priority="normal")
        before = self.cluster("inventory", "/audit")["stock"]
        row = dict(name=name, sku=sku, start=self.now(), policy=policy, verdict="active")
        self.data["orders"].append(row)
        self.publish("Commande reçue", name=name)

        def target(agent, path, data, protocol):
            if extra:
                return self.cluster.extra.send(path, data, protocol)
            return self.cluster(agent, path, data, protocol)

        answer = call(target, "coordinator", "1.0", dict(skill="fulfill", order=item, policy=policy))
        logs = {n: self.cluster(n, "/audit") for n in WORKERS}
        expected_cents = {"P17": 85000, "P22": 1250}.get(sku, 0) if expected == "confirmed" else 0
        audit = inspect_order(item, dict(status=expected, cents=expected_cents), answer, logs, before)
        row.update(finish=self.now(), answer=answer, **audit)
        self.publish("Réponse reçue", name=name, verdict=audit["verdict"])
        return row

    def run(self):
        initial = self.snapshot()
        self.data.update(nodes=initial, initial=initial)
        self.publish("Services disponibles")
        sleep(self.delay)
        first = self.order("Amal", "P17", "confirmed")
        require(first["verdict"] == "correct" and all(first["executions"].values()), "Incomplete workflow")
        sleep(self.delay)
        self.cluster("coordinator", "/control", {"pause":"picking"})
        with ThreadPoolExecutor(max_workers=1) as pool:
            active = pool.submit(self.order, "Salma", "P22", "confirmed")
            try:
                deadline = monotonic() + 5
                while not self.cluster("coordinator", "/control")["waiting"]:
                    require(monotonic() < deadline and not active.done(), "Upgrade barrier failed")
                    sleep(0.005)
                begin = self.now()
                self.publish("Début de bascule · collecte en attente")
                sleep(self.delay)
                earlier = self.order("Omar", "P00", "out_of_stock", extra=True)
                self.cluster("picking", "/control", {"version": 2, "protocol":"0.3"})
                switched = self.now()
                self.data["nodes"] = self.snapshot()
                self.publish("Collecte V2 · A2A 0.3 activé")
                sleep(self.delay)
                later = self.order("Youssef", "P17", "out_of_stock", extra=True)
                require(not active.done(), "Pending order escaped barrier")
                end = self.now()
                self.publish("Fin de bascule · reprise de Salma")
            finally:
                self.cluster("coordinator", "/control", {"resume":True})
            failed = active.result(timeout=8)
        self.data["interval"] = dict(begin=begin, switched=switched, end=end)
        error = failed["answer"].get("code")
        self.publish("Échec de délégation · Collecte", code=error)
        sleep(self.delay)
        fixed = self.order("Nora", "P22", "confirmed", policy="fallback")
        final = self.snapshot()
        self.data.update(nodes=final, final=final)
        fallback = next(h for h in fixed["answer"]["trace"] if h["agent"] == "picking")
        checks = {
            "seven_processes": len({v["pid"] for v in initial.values()}) == 7,
            "complete_chain": all(v == 1 for v in first["executions"].values()),
            "same_instances": all(initial[n]["instance"] == final[n]["instance"] and
                                  initial[n]["pid"] == final[n]["pid"] for n in AGENTS),
            "changed": initial["picking"]["version"] == 1 and final["picking"]["version"] == 2,
            "traffic": begin <= earlier["start"] < earlier["finish"] <= switched <= later["start"]
                       < later["finish"] <= end and earlier["verdict"] == later["verdict"] == "correct",
            "overlap": failed["start"] < begin and failed["finish"] > end,
            "rpc_error": error == -32009 and failed["verdict"] == "hard",
            "recovered": fixed["verdict"] == "correct" and fallback["decision"] == "fallback"
                         and fallback["protocol"] == "0.3" and "reply" in fallback,
        }
        self.data["checks"] = checks
        require(all(checks.values()), str(checks))
        self.data["status"] = "completed"
        self.publish("Vérifications terminées")


def demonstrate(folder, delay):
    folder.mkdir(exist_ok=True, parents=True)
    with Cluster() as cluster:
        demo = Demonstration(cluster, folder, delay)
        try:
            demo.run()
        except Exception as exc:
            demo.data["status"] = "failed"
            demo.publish("Échec du test", reason=str(exc))
            raise
        return demo.data


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay",type=float,default=2)
    args = parser.parse_args()
    demonstrate(ROOT / "runs", min(2, max(0, args.delay)))
