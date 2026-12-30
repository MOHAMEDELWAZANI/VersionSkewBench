from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

from benchmark.audit import inspect_order
from benchmark.cases import orders, schedule
from protocol.rpc import call
from settings import AGENTS, WORKERS


def milliseconds(start):
    return round((monotonic() - start) * 1000, 3)


class Runner:
    def __init__(self, link, notify=lambda **state: None, delay=0):
        self.link = link
        self.notify = notify
        self.delay = delay
        self.nodes = {}

    def control(self, name, **command):
        self.nodes[name] = self.link(name, "/control", command)

    def configure(self, reset):
        for name in AGENTS:
            command = {"version": 1, "protocol": "1.0", "flush": True} if reset else {}
            self.control(name, clear=True, **command)

    def run(self, scenario, policy, seed=42):
        rows = []
        for stage, (target, change) in enumerate(schedule(scenario, seed)):
            self.configure(reset=stage == 0)
            self.notify(scenario=scenario, policy=policy, stage=stage, target=target, nodes=self.nodes.copy())
            rows.extend(self.phase(scenario, policy, stage, target, change))
        return rows

    def phase(self, scenario, policy, stage, target, change):
        stock = self.link("inventory", "/audit")["stock"]
        recovery_start = None
        for index, (order, expected) in enumerate(orders(scenario == "demo")):
            payload = dict(order=order, skill="fulfill", policy=policy, stale=scenario == "stale")
            self.notify(active=order)
            if self.delay:
                sleep(self.delay)
            if scenario == "stream":
                self.nodes = {name: self.link(name, "/control") for name in AGENTS}
                self.notify(nodes=self.nodes.copy())
            started = monotonic()
            transition = bool(change) and index == 0
            if transition:
                point = "inventory" if scenario == "inflight" else "entry"
                answer, recovery_start = self.upgrade_during(payload, target, change, point)
            else:
                answer = self.submit(payload)
            duration = milliseconds(started)
            logs = {name: self.link(name, "/audit") for name in WORKERS}
            audit = inspect_order(order, expected, answer, logs, stock)
            stock = audit["stock"]
            recovery = None
            if recovery_start is not None and audit["verdict"] == "correct" and answer["status"] == "confirmed":
                recovery = milliseconds(recovery_start)
                recovery_start = None
            versions = {name: f"v{v['version']}/{v['protocol']}" for name, v in self.nodes.items()}
            row = dict(scenario=scenario, policy=policy, stage=stage, target=target,
                       versions=versions, mixed=len(set(versions.values())) > 1,
                       transition=transition, recovery_ms=recovery, duration_ms=duration,
                       order=order, expected=expected, answer=answer,
                       picking_codec=self.nodes["picking"]["engine"], **audit)
            row["cards"] = {name: node["card"] for name, node in self.nodes.items()}
            self.notify(row=row, active=None)
            yield row

    def submit(self, payload):
        return call(self.link, "coordinator", "1.0", payload)

    def upgrade_during(self, payload, target, change, point):
        self.control("coordinator", pause=point)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(self.submit, payload)
            try:
                deadline = monotonic() + 8
                while not self.link("coordinator", "/control")["waiting"]:
                    if pending.done():
                        pending.result()
                        raise RuntimeError("Order finished before upgrade")
                    if monotonic() >= deadline:
                        raise TimeoutError("Upgrade gate was not reached")
                    sleep(0.005)
                self.control(target, **change)
                started = monotonic()
                self.notify(nodes=self.nodes.copy())
            finally:
                self.control("coordinator", resume=True)
        return pending.result(), started
