from threading import Event, RLock

from agents import billing, order, packing, picking, routing
from agents.coordinator import Workflow
from agents.inventory import Inventory
from protocol import legacy, rpc
from protocol.cards import SKILLS, agent_card
from protocol.compatibility import POLICIES
from settings import CARDS


class Agent:
    def __init__(self, name, link):
        self.name = name
        self.link = link
        self.lock = RLock()
        self.version = 1
        self.protocol = "1.0"
        self.cache = {}
        self.gate = None
        self.waiting = Event()
        self.release = Event()
        self.clear()

    def clear(self):
        self.inventory = Inventory() if self.name == "inventory" else None
        self.records = {}
        self.executions = []

    def pause_if_armed(self, point):
        with self.lock:
            if self.gate != point:
                return False
            self.gate = None
            self.waiting.set()
        if not self.release.wait(12):
            raise rpc.RpcError(-32603, "Upgrade barrier timed out")
        return True

    def configure(self, command):
        version = command.get("version", self.version)
        wire = command.get("protocol", self.protocol)
        if version not in (1, 2) or wire not in ("0.3", "1.0"):
            raise ValueError("Unknown build")
        self.version, self.protocol = version, wire
        if command.get("clear"):
            self.clear()
        if command.get("flush"):
            self.cache.clear()
        if command.get("pause"):
            self.waiting.clear()
            self.release.clear()
            self.gate = command["pause"]
        if command.get("resume"):
            self.release.set()
            self.gate = None

    def status(self):
        card = agent_card(self.name, self.version, self.protocol)
        if self.protocol == "0.3":
            card = legacy.checked("card", card)
        return dict(card=card, version=self.version, protocol=self.protocol,
                    waiting=self.waiting.is_set() and not self.release.is_set(),
                    engine=legacy.ENGINE if self.protocol == "0.3" else "local 1.0 codec")

    def __call__(self, path, data, header):
        if path == "/diagnostics" and self.name == "coordinator" and data is not None:
            from protocol.diagnosis import delegate
            return delegate(self.link, data)
        if path == "/rpc" and data is not None:
            return self.handle_rpc(data, header)
        with self.lock:
            if path == CARDS and data is None:
                return 200, self.status()["card"]
            if path == "/cache" and self.name == "coordinator" and data is None:
                return 200, self.cache.copy()
            if path == "/control":
                if data is not None:
                    self.configure(data)
                return 200, self.status()
            if path == "/audit" and data is None:
                audit = dict(records=self.records.copy(), executions=self.executions.copy())
                if self.inventory:
                    audit.update(stock=self.inventory.stock.copy(),
                                 reservations=self.inventory.reservations.copy())
                return 200, audit
        return 404, {"error": "Unknown path"}

    def handle_rpc(self, body, header):
        try:
            if self.name == "coordinator":
                self.pause_if_armed("entry")
            with self.lock:
                wire, version = self.protocol, self.version
                payload = rpc.read_request(body, wire, header)
                if payload["skill"] not in SKILLS[self.name][version - 1]:
                    raise rpc.RpcError(-32004, "Unsupported skill " + payload["skill"])
                if self.name != "coordinator":
                    answer = self.execute(payload, version)
            if self.name == "coordinator":
                if payload.get("policy", "none") not in POLICIES:
                    raise rpc.RpcError(-32602, "Unknown policy")
                answer = Workflow(self, version, payload).run()
            return 200, rpc.response(body["id"], wire, answer)
        except rpc.RpcError as exc:
            error = {"code": exc.code, "message": str(exc)}
        except (KeyError, TypeError, ValueError, IndexError):
            error = {"code": -32602, "message": "Invalid operation arguments"}
        return 400, {"jsonrpc": "2.0", "id": body.get("id"), "error": error}

    def execute(self, payload, version):
        item = payload["order"]
        key = item["id"]
        if key in self.records:
            previous = self.records[key]
            if previous["input"] != payload:
                raise rpc.RpcError(-32602, "Conflicting replay")
            return previous["result"]
        if self.name == "order":
            result = order.validate(item, version)
        elif self.name == "inventory":
            result = self.inventory.allocate(item, version, payload)
        else:
            handler = {
                "picking": picking.pick,
                "routing": routing.route,
                "packing": packing.pack,
                "billing": billing.bill,
            }[self.name]
            result = handler(item, version, payload)
        self.records[key] = {"input": payload, "result": result, "version": version}
        self.executions.append(key)
        return result
