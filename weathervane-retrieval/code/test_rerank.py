#!/usr/bin/env python3
"""Tests for the shock-type re-rank and the type-mismatch rule (uplift G, WS5 and WS6).

  python -m unittest discover -s weathervane-retrieval/code -p "test_*.py"
"""
import os, sys, unittest

import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rerank as rr  # noqa: E402

with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "compatibility.yaml")) as _fh:
    CFG = yaml.safe_load(_fh)
M = rr.load_matrix(CFG)


class Matrix(unittest.TestCase):
    def test_symmetric_and_bounded(self):
        for a in CFG["types"]:
            self.assertEqual(M[a][a], 1.0)
            for b in CFG["types"]:
                self.assertEqual(M[a][b], M[b][a])
                self.assertIn(M[a][b], (0.0, 0.5, 1.0))

    def test_scarcity_incompatible_with_sentiment_and_demand(self):
        self.assertEqual(M["supply_scarcity"]["risk_sentiment"], 0.0)
        self.assertEqual(M["supply_scarcity"]["demand"], 0.0)


class Rerank(unittest.TestCase):
    def test_close_scarcity_outranks_sentiment(self):
        c = [dict(event_id="a_sent", similarity=0.30, shock_types=["risk_sentiment"]),
             dict(event_id="b_scar", similarity=0.20, shock_types=["supply_scarcity"])]
        out = rr.rerank(c, ["supply_scarcity"], M, CFG["floor"])
        self.assertEqual(out[0]["event_id"], "b_scar")

    def test_far_sentiment_still_wins(self):
        c = [dict(event_id="a_sent", similarity=0.50, shock_types=["risk_sentiment"]),
             dict(event_id="b_scar", similarity=0.20, shock_types=["supply_scarcity"])]
        out = rr.rerank(c, ["supply_scarcity"], M, CFG["floor"])
        self.assertEqual(out[0]["event_id"], "a_sent")

    def test_two_types_take_the_best(self):
        self.assertEqual(rr.compatibility(M, ["supply_scarcity"], ["supply_scarcity", "risk_sentiment"]), 1.0)


class Citations(unittest.TestCase):
    types = {"evt_iraq_war_2003": ["risk_sentiment"], "evt_abqaiq_2019": ["supply_scarcity"],
             "evt_katrina_2005": ["physical"]}

    def test_mismatch_needs_rationale(self):
        spec = dict(hypothesised_shock_types=["supply_scarcity"],
                    analogues=[dict(event_id="evt_abqaiq_2019"), dict(event_id="evt_iraq_war_2003")])
        errors, adv = rr.validate_citations(spec, self.types, M, CFG)
        self.assertEqual([c for c, _ in errors], ["ANALOGUE_TYPE_MISMATCH"])
        spec["analogues"][1]["type_rationale"] = "Oil fell as the war began; cited for the equity path only."
        errors, adv = rr.validate_citations(spec, self.types, M, CFG)
        self.assertEqual(errors, [])
        self.assertEqual([c for c, _ in adv], ["ANALOGUE_TYPE_MISMATCH_RECORDED"])

    def test_partial_is_advisory(self):
        spec = dict(hypothesised_shock_types=["supply_scarcity"], analogues=[dict(event_id="evt_katrina_2005")])
        errors, adv = rr.validate_citations(spec, self.types, M, CFG)
        self.assertEqual(errors, [])
        self.assertEqual([c for c, _ in adv], ["ANALOGUE_TYPE_PARTIAL"])

    def test_type_required(self):
        errors, _ = rr.validate_citations(dict(analogues=[]), self.types, M, CFG)
        self.assertEqual([c for c, _ in errors], ["SHOCK_TYPE_MISSING"])


if __name__ == "__main__":
    unittest.main()
