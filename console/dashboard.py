from benchmark.report import ROOT

EXPORTS = {"dashboard.html": "text/html", "orders.csv": "text/csv",
           "comparison.csv": "text/csv", "traces.json": "application/json"}


class Dashboard:
    def __init__(self, session):
        self.session = session

    def __call__(self, path, data, protocol):
        session = self.session
        if data is None:
            if path in ("/", "/interfaces"):
                return 200, ("text/html", (ROOT / "web/interfaces.html").read_bytes())
            if path == "/api/state":
                return 200, session.snapshot()
            name = path.removeprefix("/results/")
            if path.startswith("/results/") and name in EXPORTS:
                file = session.output / name
                if not session.state["busy"] and file.exists():
                    return 200, (EXPORTS[name], file.read_bytes())
        elif path == "/api/diagnostics":
            from console.diagnosis import handle
            return handle(session, data)
        elif path == "/api/run":
            session.start(data["scenario"], data["policy"], int(data.get("seed", 42)))
            return 202, {"started": True}
        elif path == "/api/build":
            session.change(data["name"], data["version"])
            return 200, {"updated": True}
        elif path == "/api/stop":
            session.stop.set()
            return 200, {"stopping": True}
        return 404, {"error": "Unknown path or results unavailable"}
