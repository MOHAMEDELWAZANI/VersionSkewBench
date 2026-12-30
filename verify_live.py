from benchmark.metrics import summarize
from benchmark.runner import Runner
from protocol import legacy
from protocol.http import network
from settings import AGENTS, CARDS, endpoint

CHECKS = (
    ("demo", "none", {"silent": 2}),
    ("inflight", "card", {"hard": 1}),
    ("stale", "fallback", {"correct": 10}),
    ("legacy", "none", {"protocol_errors": 2}),
    ("legacy", "fallback", {"correct": 10, "fallbacks": 2}),
)


def verify(link=network, report=print):
    if link("dashboard", "/api/state")["busy"]:
        raise RuntimeError("Stop the dashboard experiment first")
    initial = {name: link(name, "/control") for name in AGENTS}
    for name in AGENTS:
        if link(name, CARDS)["name"] != name:
            raise RuntimeError(f"Unexpected agent at {endpoint(name)}")
    runner = Runner(link)
    try:
        for scenario, policy, expected in CHECKS:
            rows = runner.run(scenario, policy)
            result = summarize(rows)
            for key, value in expected.items():
                if result[key] != value:
                    raise RuntimeError(f"{scenario} {policy} {key} = {result[key]}")
            report(scenario, policy, "OK", rows[-1]["picking_codec"])
    finally:
        for name, node in initial.items():
            runner.control(name, version=node["version"], protocol=node["protocol"],
                           clear=True, flush=True, resume=True)
    report("Client", legacy.ENGINE)


if __name__ == "__main__":
    verify()
