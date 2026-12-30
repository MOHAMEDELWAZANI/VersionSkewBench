import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from benchmark.cases import SCENARIOS, schedule
from benchmark.metrics import summarize
from benchmark.runner import Runner
from benchmark.session import Session
from console.dashboard import Dashboard
from protocol.offline import Offline, exchange


class TestBenchmark(unittest.TestCase):
    def setUp(self):
        self.runner = Runner(Offline())

    def test_failure_and_fix(self):
        for policy in ("none", "protocol"):
            result = self.runner.run("demo", policy)
            self.assertEqual([r["verdict"] for r in result], ["correct"] * 2 + ["silent"] * 2)
            self.assertEqual([r["reservation"] for r in result[-2:]], [None, None])
        self.assertEqual(summarize(self.runner.run("demo", "card"))["blocked"], 2)
        repaired = self.runner.run("demo", "fallback")
        self.assertEqual([r["answer"]["status"] for r in repaired[-2:]], ["confirmed", "out_of_stock"])
        self.assertEqual(summarize(repaired)["S_pct"], 100)

    def test_fallback_across_scenarios(self):
        for scenario in SCENARIOS:
            with self.subTest(scenario=scenario):
                rows = self.runner.run(scenario, "fallback")
                self.assertEqual(summarize(rows)["correct"], len(rows))
                self.assertEqual(sum(r["transition"] for r in rows), len(list(schedule(scenario, 42))) - 1)

    def test_mid_task(self):
        failed = self.runner.run("inflight", "card")[5]
        self.assertEqual(failed["verdict"], "hard")
        self.assertEqual(failed["answer"]["trace"][1]["card"], "1.0.0")
        hop = self.runner.run("inflight", "fallback")[5]["answer"]["trace"][1]
        self.assertEqual((hop["inspected"], hop["card"]), ("1.0.0", "2.0.0"))

    def test_stale_cache(self):
        failed = self.runner.run("stale", "card")[5]
        self.assertEqual(failed["answer"]["trace"][1]["source"], "cache")
        self.assertEqual(failed["verdict"], "hard")

    def test_legacy_fails_without_protocol_adapter(self):
        stats = summarize(self.runner.run("legacy", "none"))
        self.assertEqual(stats["protocol_errors"], 2)
        self.assertEqual(stats["observed_recoveries"], 0)

    def test_rollback(self):
        rows = self.runner.run("rollback", "fallback")
        self.assertEqual(rows[-1]["versions"]["inventory"], "v1/1.0")
        self.assertEqual(rows[-1]["versions"]["coordinator"], "v2/1.0")

    def test_reproducible_random_order(self):
        self.assertEqual(list(schedule("random", 8)), list(schedule("random", 8)))
        self.assertNotEqual(list(schedule("random", 8)), list(schedule("random", 3)))

    def test_warehouse_homepage(self):
        app = Dashboard(None)
        status, page = exchange(app, "/")
        self.assertEqual(status, 200)
        self.assertEqual(page, exchange(app, "/interfaces")[1])
        self.assertIn(b"depot-night", page)
        self.assertIn(b"if(dashboard)poll()", page)
        self.assertIn(b"const sample=true", page)
        self.assertNotIn(b"Choisir une interface", page)

    def test_dashboard_and_exports(self):
        with TemporaryDirectory() as folder:
            session = Session(Offline(), "offline", Path(folder))
            session.refresh()
            app = Dashboard(session)
            self.assertEqual(exchange(app, "/")[0], 200)
            self.assertEqual(exchange(app, "/api/build", {"name": "stock", "version": 2})[0], 400)
            worker = session.start("demo", "none")
            with self.assertRaises(ValueError):
                session.start("demo", "none")
            worker.join(10)
            status, body = exchange(app, "/api/state")
            self.assertEqual(status, 200)
            self.assertIsNone(json.loads(body)["error"])
            self.assertEqual(json.loads(body)["total"], 4)
            self.assertIn(b"window.replay=", exchange(app, "/results/dashboard.html")[1])
            self.assertEqual(exchange(app, "/results/../main.py")[0], 404)
            self.assertEqual(exchange(app, "/api/build", {"name": "inventory", "version": 2})[0], 200)

    def test_verification_sequence_restores_versions(self):
        from verify_live import verify

        lab = Offline()
        lab("order", "/control", {"version": 2})
        session = Session(lab)
        session.refresh()
        lab.services["dashboard"] = Dashboard(session)
        verify(lab, report=lambda *values: None)
        self.assertEqual(lab("order", "/control")["version"], 2)
        self.assertEqual(lab("picking", "/control")["protocol"], "1.0")

    def test_dashboard_manual_mode(self):
        from time import monotonic, sleep

        with TemporaryDirectory() as folder:
            session = Session(Offline(), "offline", Path(folder))
            session.refresh()
            worker = session.start("stream", "none")
            session.change("coordinator", 2)
            deadline = monotonic() + 6
            while session.snapshot()["total"] < 2 and monotonic() < deadline:
                sleep(0.05)
            session.stop.set()
            worker.join(8)
            state = session.snapshot()
            self.assertFalse(state["busy"])
            self.assertIsNone(state["error"])
            self.assertEqual([r["verdict"] for r in state["rows"][:2]], ["silent", "silent"])
