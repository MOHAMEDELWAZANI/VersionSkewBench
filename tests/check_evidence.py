import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


def read(name):
    return json.loads((RESULTS / name).read_text(encoding="utf8"))


def verify_interop():
    js = read("interop-chrome.json")
    py = read("interop-python.json")
    bad, good, warehouse = js["exchanges"]
    assert js["pass"] and bad["response"]["error"]["code"] == -32601
    assert good["request"]["method"] == "message/send"
    assert good["decoded"] == {"pick": "PK-InteropJS", "units": 2}
    assert warehouse["request"] == py["request"]["packet"]
    assert warehouse["response"] == py["response"]
    assert warehouse["decoded"] == py["response"]["result"]["message"]["parts"][0]["data"]
    assert len(py["records"]) == 6
    assert all(log["executions"] == ["InteropPython"] for log in py["records"].values())
    assert py["records"]["inventory"]["stock"]["P17"] == 0
    assert py["records"]["billing"]["records"]["InteropPython"]["result"]["cents"] == 85000


def verify_docker():
    report = read("traces.json")
    rows = report["rows"]
    assert report["transport"] == "http" and len(rows) == 680
    assert len({r["scenario"] for r in rows}) == 7
    legacy = [r for r in rows if r["scenario"] == "legacy" and r["stage"] == 1]
    assert legacy and all(r["picking_codec"] == "a2a-sdk 0.3.22" for r in legacy)
    with (RESULTS / "comparison.csv").open(encoding="utf8") as file:
        scores = list(csv.DictReader(file))
    assert len(scores) == 4
    for score in scores:
        policy = score["policy"]
        batch = [r for r in rows if r["policy"] == policy]
        assert len(batch) == 170
        mixed = [r for r in batch if r["mixed"]]
        correct = sum(r["verdict"] == "correct" for r in mixed)
        assert len(mixed) == int(score["mixed"]) == 120
        assert correct == int(score["mixed_correct"])
        assert round(100 * correct / len(mixed), 2) == float(score["S_pct"])
        assert all(str(v) == score[k] for k, v in report["summary"][policy].items())
    with (RESULTS / "orders.csv").open(encoding="utf8") as file:
        orders = list(csv.DictReader(file))
    assert len(orders) == len(rows)
    for order, row in zip(orders, rows):
        assert order["customer"] == row["order"]["id"]
        assert all(order[k] == row[k] for k in ("scenario", "policy", "verdict"))


if __name__ == "__main__":
    for check in (verify_docker, verify_interop):
        check()
        print(check.__name__, "OK")
