import asyncio
from copy import deepcopy
from pathlib import Path
from threading import RLock, Thread
from uuid import uuid4

from a2a.types import AgentCard, Artifact, CancelTaskRequest, GetTaskRequest, SendMessageRequest, Task

from diagnostic.investigate import run
from protocol.diagnosis import SKILLS, enabled
from protocol.http import serve
from settings import CARDS, endpoint


def checked(kind, value):
    return kind.model_validate(value).model_dump(mode="json", by_alias=True, exclude_none=True)


def card():
    return checked(AgentCard, dict(
        name="Diagnostic Agent", description="Read-only warehouse investigations in French and English",
        url=endpoint("diagnostic"), version="1.0.0", protocolVersion="0.3.0",
        preferredTransport="JSONRPC", capabilities={"streaming": False, "pushNotifications": False},
        defaultInputModes=["application/json"], defaultOutputModes=["application/json"],
        skills=[dict(id=k, name=k, description=v, tags=["diagnostic"]) for k, v in SKILLS.items()]
    ))


def validate(data):
    if not isinstance(data, dict):
        raise ValueError("Expected object")
    if data.get("skill") not in SKILLS or data.get("mode") not in ("rules", "gemini"):
        raise ValueError("Unknown request")
    if data.get("language") not in ("fr", "en"):
        raise ValueError("Choose fr or en")
    for key, maximum in (("run_id", 150), ("order_id", 60), ("question", 800)):
        if not isinstance(data.get(key), str) or not 0 < len(data[key].strip()) <= maximum:
            raise ValueError("Invalid input")


class DiagnosticAgent:
    def __init__(self, investigate=run, folder=Path("diagnoses"), loop=None):
        self.investigate = investigate
        self.folder = folder
        self.lock = RLock()
        self.jobs = {}
        self.tasks = {}
        self.loop = loop or asyncio.new_event_loop()
        if loop is None:
            Thread(target=self.loop.run_forever, daemon=True).start()

    def start(self, packet):
        message = checked(SendMessageRequest, packet)["params"]["message"]
        data = message["parts"][0]["data"]
        if message["role"] != "user" or len(message["parts"]) != 1:
            raise ValueError("One request expected")
        validate(data)
        if len(self.jobs) >= 4:
            raise ValueError("Busy")
        if len(self.tasks) >= 128:
            oldest = next(k for k in self.tasks if k not in self.jobs)
            self.tasks.pop(oldest)
        key = str(uuid4())
        task = checked(Task, dict(kind="task", id=key, contextId=str(uuid4()), status={"state": "submitted"}))
        self.tasks[key] = task
        self.jobs[key] = asyncio.run_coroutine_threadsafe(self.execute(task, data), self.loop)
        return deepcopy(task)

    async def execute(self, task, data):
        key = task["id"]
        with self.lock:
            if task["status"]["state"] == "canceled":
                return
            task["status"] = {"state": "working"}
        try:
            result = await self.investigate(data)
            artifact = checked(Artifact, dict(artifactId=str(uuid4()), name="diagnostic.json",
                                             parts=[dict(kind="data", data=result)]))
            with self.lock:
                if task["status"]["state"] == "working":
                    task.update(artifacts=[artifact], status={"state": "completed"})
                    self.folder.mkdir(parents=True, exist_ok=True)
                    (self.folder / (key + ".json")).write_text(
                        Task.model_validate(task).model_dump_json(by_alias=True, exclude_none=True), encoding="utf8")
        except Exception as exc:
            with self.lock:
                if task["status"]["state"] != "canceled":
                    task.pop("artifacts", None)
                    task["status"] = {"state": "failed"}
                    task["metadata"] = {"reason": "timeout" if isinstance(exc, TimeoutError) else "evidence_or_service"}
        finally:
            with self.lock:
                self.jobs.pop(key, None)

    def process(self, body):
        method = body["method"]
        if method == "message/send":
            return self.start(body)
        kind = {"tasks/get": GetTaskRequest, "tasks/cancel": CancelTaskRequest}[method]
        key = checked(kind, body)["params"]["id"]
        if key not in self.tasks:
            raise LookupError
        task = self.tasks[key]
        if method == "tasks/cancel":
            if key not in self.jobs:
                raise RuntimeError("Task already finished")
            task["status"] = {"state": "canceled"}
            self.jobs.pop(key).cancel()
        return checked(Task, task)

    def __call__(self, path, data, header):
        if not enabled():
            return 503, {"error": "Disabled"}
        if path == CARDS and data is None:
            return 200, card()
        if path != "/rpc" or not isinstance(data, dict):
            return 404, {"error": "Unknown path"}
        reply = {"id": data.get("id"), "jsonrpc": "2.0"}
        if header not in ("0.3", "0.3.0"):
            error = -32009, "Unsupported A2A version"
        elif data.get("method") not in ("message/send", "tasks/get", "tasks/cancel"):
            error = -32601, "Unknown method"
        else:
            try:
                with self.lock:
                    return 200, dict(reply, result=self.process(data))
            except (TypeError, KeyError, ValueError, IndexError):
                error = -32602, "Invalid diagnostic request or too many active tasks"
            except LookupError:
                error = -32001, "Task not found"
            except RuntimeError:
                error = -32002, "Task not cancelable"
        return 200, dict(reply, error={"code": error[0], "message": error[1]})


if __name__ == "__main__":
    serve("diagnostic", DiagnosticAgent())
