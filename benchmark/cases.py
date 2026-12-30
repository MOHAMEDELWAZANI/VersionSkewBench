from random import Random

from settings import AGENTS, WORKERS

SCENARIOS = ("demo", "first", "last", "random", "rollback", "legacy", "stale", "inflight")


def schedule(name, seed):
    steps = {
        "demo": ["coordinator"],
        "first": list(AGENTS),
        "last": [*WORKERS, "coordinator"],
        "random": Random(seed).sample(AGENTS, len(AGENTS)),
        "rollback": ["coordinator", "inventory", "inventory"],
        "legacy": ["picking"],
        "stale": ["inventory"],
        "inflight": ["inventory"],
    }[name]
    yield "baseline", {}
    for index, agent in enumerate(steps):
        if name == "legacy":
            yield agent, {"protocol": "0.3"}
        elif name == "rollback" and index == 2:
            yield agent, {"version": 1}
        else:
            yield agent, {"version": 2}


def orders(demo=False):
    cases = [
        ("Amal", "P17", 1, "A", "normal", "confirmed", 85000),
        ("Youssef", "P17", 1, "A", "normal", "out_of_stock", 0),
        ("Salma", "P22", 2, "B", "urgent", "confirmed", 2500),
        ("Omar", "P00", 1, "A", "normal", "out_of_stock", 0),
        ("Lina", "P22", 0, "B", "normal", "invalid", 0),
    ]
    for name, sku, qty, zone, priority, status, cents in cases[:2 if demo else 5]:
        order = dict(id=name, sku=sku, qty=qty, zone=zone, priority=priority)
        yield order, {"status": status, "cents": cents}
