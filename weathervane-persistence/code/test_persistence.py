#!/usr/bin/env python3
"""Tests for the persistence advisory and its fixtures (uplift H, WS3 and WS7 gates).

  python -m unittest discover -s weathervane-persistence/code -p "test_*.py"
"""
import glob, json, os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import persistence_rule as pr  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")


class Fixtures(unittest.TestCase):
    def load_all(self):
        out = []
        for p in sorted(glob.glob(os.path.join(FIX, "persistence_*.json"))):
            with open(p) as fh:
                out.append(json.load(fh))
        return out

    def test_fixtures_reproduce(self):
        docs = self.load_all()
        self.assertGreaterEqual(len(docs), 5)
        for d in docs:
            self.assertEqual(pr.advisory(d["spec"], d["durations"], d["advisory_config"]), d["expected"]["advisory"],
                             d["fixture"])

    def test_ws3_credit_3m_has_advisory(self):
        d = [x for x in self.load_all() if x["fixture"] == "persistence_credit_3m"][0]
        self.assertTrue(d["expected"]["valid"])
        self.assertEqual(d["expected"]["advisory"]["code"], pr.CODE)

    def test_ws7_symbolic_never(self):
        d = [x for x in self.load_all() if x["fixture"] == "persistence_symbolic_3m"][0]
        self.assertIsNone(pr.advisory(d["spec"], d["durations"], d["advisory_config"]))


class Rule(unittest.TestCase):
    cfg = dict(categories=["credit"], shortfall_ratio=0.5, never_for_shock_types=["symbolic"])
    rows = {"category:credit": dict(persistence_month=12, unrate_change_last_significant_month=12,
                                    indpro_gap_last_significant_month=0, event_months=10),
            "shock_type:credit_supply": dict(persistence_month=24, unrate_change_last_significant_month=24,
                                             indpro_gap_last_significant_month=14, event_months=8)}

    def test_threshold(self):
        self.assertIsNotNone(pr.advisory(dict(category="credit", horizon_months=5), self.rows, self.cfg))
        self.assertIsNone(pr.advisory(dict(category="credit", horizon_months=6), self.rows, self.cfg))

    def test_shock_type_extends(self):
        a = pr.advisory(dict(category="credit", horizon_months=9, shock_types=["credit_supply"]), self.rows, self.cfg)
        self.assertEqual(a["persistence_month"], 24)
        self.assertEqual(a["group"], "shock_type:credit_supply")

    def test_zero_persistence(self):
        rows = {"category:credit": dict(self.rows["category:credit"], persistence_month=0)}
        self.assertIsNone(pr.advisory(dict(category="credit", horizon_months=1), rows, self.cfg))


if __name__ == "__main__":
    unittest.main()
