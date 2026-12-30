import csv
import json
from pathlib import Path

from benchmark.metrics import summarize
from console.page import render_page
from protocol.compatibility import POLICIES

ROOT = Path(__file__).resolve().parents[1]


def compare(rows):
    return {policy: summarize([r for r in rows if r["policy"] == policy])
            for policy in POLICIES if any(r["policy"] == policy for r in rows)}


def export(rows, folder, mode, seed):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    summary = compare(rows)
    cards = {}
    exported = []
    for row in rows:
        for name, card in row["cards"].items():
            cards[name + row["versions"][name]] = card
        exported.append({key: val for key, val in row.items() if key != "cards"})
    report = dict(transport=mode, seed=seed, summary=summary, cards=cards, rows=exported)
    raw = json.dumps(report, ensure_ascii=False, separators=(",", ":"))
    (folder / "traces.json").write_text(raw, encoding="utf8")
    with (folder / "comparison.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.DictWriter(out, fieldnames=["policy", *next(iter(summary.values()))])
        writer.writeheader()
        for name, stats in summary.items():
            writer.writerow({"policy": name, **stats})
    with (folder / "orders.csv").open("w", newline="", encoding="utf8") as out:
        writer = csv.writer(out)
        writer.writerow(["scenario", "policy", "stage", "changed_agent", "customer", "expected",
                         "response", "verdict", "issues", "duration_ms", "recovery_ms"])
        for r in rows:
            writer.writerow([r["scenario"], r["policy"], r["stage"], r["target"], r["order"]["id"],
                             r["expected"]["status"], r["answer"]["status"], r["verdict"],
                             " / ".join(r["issues"]), r["duration_ms"], r["recovery_ms"]])
    (folder / "dashboard.html").write_text(render_page(report), encoding="utf8")
    return summary
