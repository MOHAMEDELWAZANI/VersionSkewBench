import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

from lab.pipes import Cluster
from settings import CARDS, WORKERS


def exchange(receive=input, publish=print):
    with Cluster() as link:
        link("picking", "/control", {"protocol": "0.3"})
        card = link("coordinator", CARDS)
        publish(json.dumps(card), flush=True)
        incoming = json.loads(receive())
        body = incoming["packet"]
        assert body["method"] == "SendMessage"
        assert body["params"]["message"]["parts"][0]["data"] == {
            "skill": "fulfill", "policy": "fallback",
            "order": {"id": "InteropPython", "sku": "P17", "qty": 1, "zone": "A", "priority": "normal"},
        }
        assert incoming["headers"]["a2a-version"] == "1.0"
        reply = link("coordinator", "/rpc", body, incoming["headers"]["a2a-version"])
        assert reply["id"] == body["id"]
        records = {name: link(name, "/audit") for name in WORKERS}
        assert all(log["executions"] == ["InteropPython"] for log in records.values())
        assert records["inventory"]["stock"]["P17"] == 0
        assert records["billing"]["records"]["InteropPython"]["result"]["cents"] == 85000
        result = dict(card=card, request=incoming, response=reply, records=records)
        Path("runs/interop").mkdir(parents=True, exist_ok=True)
        Path("runs/interop/interop-python.json").write_text(json.dumps(result, indent=2), encoding="utf8")
        return reply


def run_node():
    from protocol import legacy
    if legacy.SendMessageRequest is None or version("a2a-sdk") != "0.3.22":
        raise RuntimeError("Install requirements.txt first")
    if not __debug__:
        raise RuntimeError("Assertions required")
    with subprocess.Popen(["node", "interop/probe.mjs"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as node:
        def send(value, flush=True):
            print(value, file=node.stdin, flush=flush)
        try:
            reply = exchange(node.stdout.readline, send)
            send(json.dumps(reply))
            if node.wait(timeout=25):
                raise RuntimeError("JavaScript SDK verification failed")
        finally:
            if node.poll() is None:
                node.kill()
    print("A2A JS 1.0.0 / JS 0.3.13 / Python 0.3.22 OK → runs/interop")


if __name__ == "__main__":
    if "--node" in sys.argv:
        run_node()
    else:
        exchange()
        print("OK", flush=True)
