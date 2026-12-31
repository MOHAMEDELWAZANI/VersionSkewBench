from collections import Counter
from unittest import TestCase
from unittest.mock import patch

from diagnostic.evidence import dataset, recommend_fallback, run_key
from diagnostic.grounding import STOCK_FIELDS, validate_stock


class RecordedStock(TestCase):
    def test_silent_failures(self):
        report = dataset("reference")
        outcomes = Counter()
        with patch("diagnostic.evidence.dataset", return_value=report):
            for row in report["rows"]:
                if row["verdict"] != "silent":
                    continue
                plan = recommend_fallback(run_key(row), row["order"]["id"])
                contract = plan.get("stock_contract")
                self.assertEqual(bool(contract), row["bad_stock"])
                if not contract:
                    outcomes["other"] += 1
                    continue
                self.assertEqual(plan["plans"]["inventory"]["operation"], "hold_one")
                paired = contract["comparison"]
                self.assertEqual(paired["verdict"], "correct")
                self.assertEqual(paired["status"], row["expected"]["status"])
                outcomes[paired["status"]] += 1
                if paired["status"] == "confirmed":
                    self.assertEqual(paired["reserved"], {"sku": row["order"]["sku"], "qty": row["order"]["qty"]})
                else:
                    self.assertIsNone(paired["reserved"])
        self.assertEqual(outcomes, {"confirmed": 24, "out_of_stock": 12, "other": 10})

    def test_unmatched_run(self):
        report = dataset("reference")
        report["rows"] = [r for r in report["rows"] if r["policy"] != "fallback"]
        with patch("diagnostic.evidence.dataset", return_value=report):
            plan = recommend_fallback("reference/first/none/1", "Amal")
            self.assertNotIn("comparison", plan["stock_contract"])


class StructuredStock(TestCase):
    def setUp(self):
        self.evidence = {"recommend_fallback": recommend_fallback("reference/first/none/1", "Amal")}
        self.claims = dict(cause="availability_only", sent_skill="check", protocol="1.0",
                           reservation="absent", fallback="hold_one", comparison="confirmed")

    def test_field_checks_on_all_recorded_stock_failures(self):
        report = dataset("reference")
        rows = report["rows"]
        cases = errors = 0
        with patch("diagnostic.evidence.dataset", return_value=report):
            for row in rows:
                if row["verdict"] != "silent" or not row["bad_stock"]:
                    continue
                paired = next(r for r in rows if r["policy"] == "fallback" and all(
                    r[k] == row[k] for k in ("scenario", "stage", "order", "versions")))
                hop, alternative = [next(h for h in r["answer"]["trace"] if h["agent"] == "inventory")
                                    for r in (row, paired)]
                claims = dict(cause="availability_only", sent_skill=hop["request"]["skill"],
                              protocol=hop["protocol"], reservation="absent" if row["reservation"] is None else "present",
                              fallback=alternative["request"]["skill"], comparison=paired["answer"]["status"])
                plan = recommend_fallback(run_key(row), row["order"]["id"])
                evidence = {"recommend_fallback": plan}
                self.assertTrue(validate_stock(claims, evidence)["accepted"])
                cases += 1
                for field, value in claims.items():
                    other = next(choice for choice in STOCK_FIELDS[field][1] if choice != value)
                    result = validate_stock({**claims, field: other}, evidence)
                    self.assertFalse(result["accepted"])
                    self.assertEqual(result["mismatches"], [field])
                    errors += 1
        self.assertEqual((cases, errors), (36, 216))

    def test_each_wrong_or_missing_claim_rejected(self):
        wrong = dict(cause="protocol_mismatch", sent_skill="reserve_inventory_v2", protocol="0.3",
                     reservation="present", fallback="check", comparison="out_of_stock")
        for field, value in wrong.items():
            with self.subTest(field=field):
                missing = self.claims.copy()
                del missing[field]
                for claims in (missing, {**self.claims, field: value}):
                    result = validate_stock(claims, self.evidence)
                    self.assertFalse(result["accepted"])
                    self.assertEqual(result["mismatches"], [field])

    def test_free_text_cannot_override_the_card(self):
        claims = dict(self.claims, advice="Upgrade all services to V2.0")
        result = validate_stock(claims, self.evidence)
        self.assertFalse(result["accepted"])
        self.assertNotIn("Upgrade", str(result))
        self.assertFalse(validate_stock(None, self.evidence)["accepted"])

    def test_correct_refusal_and_no_comparison(self):
        evidence = {"recommend_fallback": recommend_fallback("reference/first/none/1", "Youssef")}
        self.assertFalse(validate_stock(self.claims, evidence)["accepted"])
        self.assertTrue(validate_stock(dict(self.claims, comparison="out_of_stock"), evidence)["accepted"])
        del evidence["recommend_fallback"]["stock_contract"]["comparison"]
        self.assertFalse(validate_stock(self.claims, evidence)["accepted"])
        self.assertTrue(validate_stock(dict(self.claims, comparison="unavailable"), evidence)["accepted"])
