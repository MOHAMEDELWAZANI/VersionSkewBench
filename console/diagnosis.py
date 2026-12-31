from hashlib import sha256
import json
from pathlib import Path
from uuid import UUID


def handle(session, data, archive=Path("diagnoses")):
    action = data.get("action")
    if action == "replay":
        key = str(UUID(data["id"]))
        path = archive / (key + ".json")
        if not path.is_file():
            return 404, {"error": "Enregistrement introuvable"}
        task = json.loads(path.read_text(encoding="utf8"))
        result = task["artifacts"][0]["parts"][0]["data"]
        result.update(original_source=result["source"], source="recording")
        return 200, task
    if action not in ("start", "get", "cancel"):
        return 400, {"error": "Action inconnue"}
    if action == "start" and data["run_id"].startswith("latest/"):
        with session.lock:
            path = session.output / "traces.json"
            if session.state["busy"] or session.state["error"] or not path.is_file():
                return 409, {"error": "Attendez la fin du lot."}
            stamp = sha256(path.read_bytes()).hexdigest()
            data = dict(data, run_id=data["run_id"].replace("latest/", f"latest-{stamp}/", 1))
    try:
        return 200, session.link("coordinator", "/diagnostics", data)
    except OSError:
        return 503, {"error": "Diagnostic indisponible. Vérifiez les services et la sélection."}
