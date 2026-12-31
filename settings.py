import os

AGENTS = ("coordinator", "order", "inventory", "picking", "routing", "packing", "billing")
WORKERS = AGENTS[1:]
PORTS = {name: 8310 + n for n, name in enumerate(AGENTS)}
PORTS["diagnostic"] = 8410
PORTS["dashboard"] = 8080
CARDS = "/.well-known/agent-card.json"
DOCKER = os.getenv("WAREHOUSE_DOCKER") == "1"
BIND = "0.0.0.0" if DOCKER else "127.0.0.1"


def address(name):
    return name if DOCKER else "127.0.0.1", PORTS[name]


def endpoint(name):
    host, port = address(name)
    return f"http://{host}:{port}/rpc"
