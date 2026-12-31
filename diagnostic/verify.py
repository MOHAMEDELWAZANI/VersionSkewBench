import time

from protocol.http import network


def main():
    data = dict(action="start", skill="diagnose_silent_failure", run_id="reference/first/none/1",
                order_id="Amal", language="fr", question="La réservation est-elle présente ?", mode="rules")
    task = network("dashboard", "/api/diagnostics", data)
    for _ in range(120):
        if task["status"]["state"] not in ("submitted", "working"):
            break
        time.sleep(.25)
        task = network("dashboard", "/api/diagnostics", {"action": "get", "id": task["id"]})
    assert task["status"]["state"] == "completed", task["status"]
    report = task["artifacts"][0]["parts"][0]["data"]
    assert report["verdict"] == "silent" and report["source"] == "deterministic"
    assert "hold_one" in report["recommendation"] and report["usage"]["calls"] == 0
    replay = network("dashboard", "/api/diagnostics", {"action": "replay", "id": task["id"]})
    assert replay["artifacts"][0]["parts"][0]["data"]["source"] == "recording"
    print("Dashboard → coordinator → A2A → MCP → artifact → replay OK")


if __name__ == "__main__":
    main()
