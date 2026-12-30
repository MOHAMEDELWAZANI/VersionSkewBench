import threading

from benchmark.cases import SCENARIOS
from benchmark.report import ROOT, compare, export
from benchmark.runner import Runner
from protocol.compatibility import POLICIES
from settings import AGENTS


def choices(scenario, policy):
    scenarios = SCENARIOS[1:] if scenario == "all" else (scenario,)
    policies = POLICIES if policy == "all" else (policy,)
    if not set(scenarios) <= set(SCENARIOS) or not set(policies) <= set(POLICIES):
        raise ValueError("Unknown experiment")
    return scenarios, policies


class Session:
    def __init__(self, link, mode="http", output=ROOT / "runs"):
        self.link = link
        self.mode = mode
        self.output = output
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.state = dict(busy=False, active=None, error=None, nodes={}, stream=False)
        self.rows = []

    def refresh(self):
        nodes = {name: self.link(name, "/control") for name in AGENTS}
        self.update(nodes=nodes)

    def update(self, row=None, **fields):
        with self.lock:
            if row:
                self.rows.append(row)
            self.state.update(fields)

    def snapshot(self):
        with self.lock:
            return dict(**self.state, transport=self.mode, summary=compare(self.rows),
                        rows=[{k: v for k, v in r.items() if k != "cards"} for r in self.rows[-40:]],
                        total=len(self.rows))

    def change(self, name, version):
        with self.lock:
            if name not in AGENTS or version not in (1, 2):
                raise ValueError("Invalid agent or version")
            if self.state["busy"] and not self.state["stream"]:
                raise ValueError("Automatic run in progress")
            self.link(name, "/control", {"version": version, "protocol": "1.0"})
            self.refresh()

    def start(self, scenario, policy, seed=42):
        stream = scenario == "stream"
        choices("demo" if stream else scenario, policy)
        if stream and policy == "all":
            raise ValueError("Select one policy for continuous mode")
        with self.lock:
            if self.state["busy"]:
                raise ValueError("An experiment is already active")
            self.rows.clear()
            self.stop.clear()
            self.update(busy=True, stream=stream, error=None, seed=seed, scenario=scenario,
                        policy=policy, target="baseline", stage=0)
        worker = threading.Thread(target=self.execute, args=(scenario, policy, seed), daemon=True)
        worker.start()
        return worker

    def execute(self, scenario, policy, seed):
        try:
            if scenario == "stream":
                self.stream(policy)
            else:
                scenarios, policies = choices(scenario, policy)
                runner = Runner(self.link, self.update, 0.45 if scenario == "demo" else 0.035)
                for name in scenarios:
                    for strategy in policies:
                        if self.stop.is_set():
                            return
                        runner.run(name, strategy, seed)
        except Exception as exc:
            self.update(error=f"{type(exc).__name__} · {exc}")
        finally:
            try:
                if self.rows:
                    export(self.rows, self.output, self.mode, seed)
            except Exception as exc:
                self.update(error=f"Export · {exc}")
            self.update(busy=False, stream=False, active=None)

    def stream(self, policy):
        runner = Runner(self.link, self.update, 0.65)
        for stage in range(60):
            if self.stop.is_set():
                break
            runner.configure(reset=False)
            self.update(stage=stage, target="manual", nodes=runner.nodes.copy())
            for row in runner.phase("stream", policy, stage, "manual", {}):
                if self.stop.wait(0.08):
                    break
