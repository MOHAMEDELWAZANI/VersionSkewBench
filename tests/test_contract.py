import json
import unittest
from pathlib import Path

from benchmark.cases import orders
from benchmark.runner import Runner
from benchmark.session import choices
from protocol.offline import Offline
from protocol.rpc import call, RpcError
from settings import CARDS


class Contract(unittest.TestCase):
    def test_advertised_reservation(self):
        for wire in ("1.0", "0.3"):
            lab = Offline()
            lab("inventory", "/control", {"protocol": wire, "version": 2})
            sample = next(orders())[0]
            request = {"skill": "reserve_inventory_v2", "order": sample}
            for _ in range(2):
                self.assertTrue(call(lab, "inventory", wire, request)["available"])
            audit = lab("inventory", "/audit")
            self.assertEqual(audit["reservations"], {"Amal": {"sku": "P17", "qty": 1}})
            self.assertEqual(audit["stock"]["P17"], 0)
            self.assertEqual(audit["executions"], ["Amal"])
            request["order"] = dict(sample, id="Youssef")
            self.assertFalse(call(lab, "inventory", wire, request)["available"])
            skill = next(s for s in lab("inventory", CARDS)["skills"] if s["id"] == request["skill"])
            self.assertEqual(json.loads(skill["examples"][0])["skill"], request["skill"])

    def test_v1_rejects_direct_v2_but_retains_injected_failure(self):
        lab = Offline()
        sample = next(orders())[0]
        with self.assertRaises(RpcError):
            call(lab, "inventory", "1.0", dict(order=sample, skill="reserve_inventory_v2"))
        self.assertTrue(call(lab, "inventory", "1.0", dict(order=sample, skill="check", reserve=True))["available"])
        self.assertFalse(lab("inventory", "/audit")["reservations"])

    def test_all_reference_decisions(self):
        ref = Path(__file__).resolve().parents[1] / "results/traces.json"
        data = json.loads(ref.read_text())
        runner = Runner(Offline())
        scenarios, policies = choices("all", "all")
        actual = [row for s in scenarios for p in policies for row in runner.run(s, p, data["seed"])]
        self.assertEqual(len(actual), 680)
        for a, b in zip(actual, data["rows"], strict=True):
            for key in b.keys() - {"duration_ms", "recovery_ms", "picking_codec"}:
                self.assertEqual(a[key], b[key], key)
