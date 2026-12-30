from concurrent.futures import ThreadPoolExecutor
import unittest

from benchmark.audit import inspect_order
from benchmark.cases import orders
from protocol.compatibility import choose
from protocol.offline import Offline
from protocol.rpc import RpcError, call
from settings import CARDS, WORKERS


class TestAgents(unittest.TestCase):
    def setUp(self):
        self.lab = Offline()
        self.item, self.expected = next(orders())
        self.request = dict(skill="fulfill", order=self.item)

    def test_cards(self):
        card = self.lab("inventory", CARDS)
        for skill, policy, decision in [
            ("hold_one", "card", "compatible"), ("reserve_inventory_v2", "card", "unsafe"),
            ("reserve_inventory_v2", "fallback", "fallback"), ("unknown", "card", "incompatible")
        ]:
            self.assertEqual(choose("inventory", skill, card, policy).decision, decision)
        card["supportedInterfaces"][0]["url"] = "http://wrong/"
        self.assertEqual(choose("inventory", "hold_one", card, "fallback").decision, "incompatible")

    def test_two_protocols(self):
        self.lab("picking", "/control", {"protocol": "0.3"})
        pick = dict(skill="pick", order=self.item)
        with self.assertRaises(RpcError) as failure:
            call(self.lab, "picking", "1.0", pick)
        self.assertEqual(failure.exception.code, -32009)
        result = call(self.lab, "picking", "0.3", pick)
        self.assertEqual(result["pick"], "PK-Amal")

    def test_invalid_rpc(self):
        self.assertEqual(self.lab("order", "/rpc", {})["error"]["code"], -32600)
        packet = {"id": 9, "jsonrpc": "2.0", "method": "SendMessage", "params": {}}
        self.assertEqual(self.lab("order", "/rpc", packet)["error"]["code"], -32602)

    def test_concurrent_reservation(self):
        def buy(name):
            order = dict(self.item, id=name)
            return call(self.lab, "inventory", "1.0", {"skill": "hold_one", "order": order})
        with ThreadPoolExecutor(max_workers=8) as pool:
            replies = list(pool.map(buy, map(str, range(20))))
        self.assertEqual(sum(r["available"] for r in replies), 1)
        self.assertEqual(self.lab("inventory", "/audit")["stock"]["P17"], 0)

    def test_no_double_billing_on_retry(self):
        for _ in range(2):
            result = call(self.lab, "coordinator", "1.0", self.request)
            self.assertEqual(result["status"], "confirmed")
        for name in WORKERS:
            self.assertEqual(self.lab(name, "/audit")["executions"], ["Amal"])

    def test_external_audit(self):
        before = self.lab("inventory", "/audit")["stock"]
        reply = call(self.lab, "coordinator", "1.0", self.request)
        logs = {name: self.lab(name, "/audit") for name in WORKERS}
        logs["picking"]["executions"].append("Amal")
        logs["routing"]["executions"].clear()
        logs["billing"]["records"]["Amal"]["result"]["cents"] = 2
        audit = inspect_order(self.item, self.expected, reply, logs, before)
        self.assertEqual((audit["duplicates"], audit["missing"]), (1, 1))
        self.assertEqual(audit["verdict"], "silent")
        self.assertIn("Payment mismatch", audit["issues"])
