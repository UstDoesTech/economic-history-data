"""Tests of the regime tag and rule evaluation, on hand-made panels and on the committed fixtures."""
import os
import unittest

import pandas as pd

from macro_rules import economy_of, evaluate_rule, in_scope, regime, state_date

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def panel(values, start="2020-01-01"):
    idx = pd.bdate_range(start, periods=len(values))
    return pd.DataFrame({"x": values}, index=idx)


RULE = dict(rule_id="T", indicator="x", condition=dict(op=">", value=1.0), confirmation_window_days=7)


class Regime(unittest.TestCase):
    def test_either_reading_tags_recessionary(self):
        self.assertEqual(regime(0.5, 100.0), "recessionary")
        self.assertEqual(regime(0.1, -1.0), "recessionary")
        self.assertEqual(regime(float("nan"), -1.0), "recessionary")

    def test_both_needed_for_non_recessionary(self):
        self.assertEqual(regime(0.49, 0.0), "non_recessionary")
        self.assertEqual(regime(0.1, float("nan")), "unknown")
        self.assertEqual(regime(None, None), "unknown")


class Evaluation(unittest.TestCase):
    def test_state_date_before_and_on(self):
        p = panel([0, 1, 2])
        d = p.index[1]
        self.assertEqual(state_date(p, d), d)
        self.assertEqual(state_date(p, d, before=True), p.index[0])
        self.assertIsNone(state_date(p, p.index[0], before=True))
        self.assertEqual(state_date(p, "2020-01-04"), p.index[2])   # a Saturday: Friday's row

    def test_confirmation_window_needs_every_known_value(self):
        p = panel([0.5, 2, 2, 2, 2, 2, 2, 2])
        self.assertFalse(evaluate_rule(p, RULE, p.index[5], before=False)["fired"])   # window reaches the 0.5
        self.assertTrue(evaluate_rule(p, RULE, p.index[7], before=False)["fired"])

    def test_unknown_on_the_date_is_not_evaluated(self):
        p = panel([2, 2, float("nan")])
        r = evaluate_rule(p, RULE, p.index[2], before=False)
        self.assertIsNone(r["fired"])
        self.assertIsNone(r["value"])

    def test_missing_days_in_window_are_skipped(self):
        p = panel([2, float("nan"), 2, 2])
        self.assertTrue(evaluate_rule(p, RULE, p.index[3], before=False)["fired"])

    def test_economy_of(self):
        cfg = dict(default="us", economies=dict(us=dict(regions=["us"]), uk=dict(regions=["uk"]), ea=dict(regions=["europe"])))
        self.assertEqual(economy_of(cfg, "uk"), "uk")
        self.assertEqual(economy_of(cfg, "europe"), "ea")
        self.assertEqual(economy_of(cfg, "em_asia"), "us")

    def test_scope(self):
        self.assertTrue(in_scope(dict(scope=dict(edge_ids=["E-1"])), dict(edge_id="E-1", mechanism_type="m")))
        self.assertFalse(in_scope(dict(scope=dict(edge_ids=["E-1"])), dict(edge_id="E-2", mechanism_type="m")))
        self.assertTrue(in_scope(dict(scope=dict(mechanism_type="m")), dict(edge_id="E-2", mechanism_type="m")))


class Fixtures(unittest.TestCase):
    def test_fixtures_reproduce(self):
        import yaml
        eco = yaml.safe_load(open(os.path.join(HERE, "economies.yaml")))["economies"]
        panels = {k: pd.read_csv(os.path.join(HERE, e["panel"]), parse_dates=["date"], index_col="date") for k, e in eco.items()}
        rules = {r["rule_id"]: r for r in yaml.safe_load(open(os.path.join(HERE, "cascade_rules.yaml")))["rules"]}
        fx = pd.read_csv(os.path.join(HERE, "fixtures", "rule_evaluations.csv"))
        self.assertEqual(set(fx.economy), set(eco))
        for r in fx.itertuples():
            P = panels[r.economy]
            got = evaluate_rule(P, rules[r.rule_id], r.date, before=bool(r.before))
            want = None if pd.isna(r.fired) else str(r.fired) == "True"
            self.assertEqual(got["fired"], want, (r.economy, r.rule_id, r.date, r.before))
            sd = state_date(P, r.date, before=bool(r.before))
            self.assertEqual("unknown" if sd is None else P.at[sd, "regime_realtime"], r.regime)


if __name__ == "__main__":
    unittest.main()
