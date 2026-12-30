import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from benchmark.runner import Runner
from protocol.offline import Offline


@unittest.skipUnless(os.name == "posix", "Requires POSIX pipes")
class ProcessTests(unittest.TestCase):
    def test_upgrade_under_traffic(self):
        from lab.demo import demonstrate
        with TemporaryDirectory() as directory:
            result = demonstrate(Path(directory), 0.03)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["checks"]), 8)
        self.assertTrue(all(result["checks"].values()))
        self.assertEqual([r["name"] for r in result["orders"] if r["verdict"] == "hard"], ["Salma"])
        self.assertEqual(result["orders"][-1]["executions"]["billing"], 1)

    def test_live_protocol_rejection_then_recovery(self):
        from lab.pipes import Cluster
        with Cluster() as cluster:
            runner = Runner(cluster)
            failed = runner.run("legacy", "none")
            recovered = runner.run("legacy", "fallback")
            self.assertEqual([r["answer"]["code"] for r in failed if r["verdict"] == "hard"], [-32009]*2)
            self.assertEqual([r["verdict"] for r in recovered], ["correct"] * 10)
            for r in recovered[5:]:
                for hop in r["answer"]["trace"]:
                    if hop["agent"] == "picking":
                        self.assertEqual(hop["protocol"], "0.3")
                        self.assertEqual(hop["reply"]["units"], r["order"]["qty"])
            self.assertTrue(all(p.poll() is None for p in cluster.processes.values()))
        self.assertTrue(all(p.poll() is not None for p in cluster.processes.values()))

    def test_consistency_with_in_memory(self):
        from lab.pipes import Cluster
        with Cluster() as cluster:
            def signature(link):
                rows = Runner(link).run("first", "none")
                return [(r["verdict"], r["stock"], r["answer"]["trace"]) for r in rows]
            self.assertEqual(signature(Offline()), signature(cluster))

    def test_audit_flags_partial_reservation(self):
        from lab.pipes import Cluster
        with Cluster() as cluster:
            rows = Runner(cluster).run("legacy", "none")
            partial = [row for row in rows if row["verdict"] == "hard"]
            self.assertEqual(len(partial), 2)
            for row in partial:
                self.assertTrue(row["bad_stock"])
                self.assertEqual(row["executions"]["billing"], 0)
                self.assertIn("Confirmation and inventory ledger disagree", row["issues"])

    def test_official_python_models(self):
        from importlib.metadata import version
        from lab.pipes import Cluster
        from protocol import legacy

        if legacy.SendMessageRequest is None:
            self.skipTest("a2a-sdk 0.3.22 unavailable")
        self.assertEqual(version("a2a-sdk"), "0.3.22")
        with Cluster() as cluster:
            rows = Runner(cluster).run("legacy", "fallback")
            self.assertEqual(rows[-1]["picking_codec"], "a2a-sdk 0.3.22")
            self.assertTrue(all(row["verdict"] == "correct" for row in rows))
