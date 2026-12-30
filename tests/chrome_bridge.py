import json
from pathlib import Path

from lab.pipes import Cluster
from settings import CARDS, WORKERS


def main():
    with Cluster() as link:
        link("picking", "/control", {"protocol": "0.3"})
        card = link("coordinator", CARDS)
        print(json.dumps(card), flush=True)
        incoming = json.loads(input())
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
        Path("runs").mkdir(exist_ok=True)
        Path("runs/interop-python.json").write_text(json.dumps(result, indent=2), encoding="utf8")
        print("OK", flush=True)


if __name__ == "__main__":
    main()
