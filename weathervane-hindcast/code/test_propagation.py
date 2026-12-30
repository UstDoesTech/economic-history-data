#!/usr/bin/env python3
"""Tests for the propagation reference implementation and the revised uplift A fixture.

  python -m unittest discover -s weathervane-hindcast/code -p "test_*.py"
"""
import json, os, sys, unittest

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import propagation as pg  # noqa: E402

FIX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures", "propagation_revised_a.json")


def toy():
    f = ["P", "A", "B", "C"]
    sd = np.array([0.01, 0.02, 0.005, 0.03])
    R = np.array([[1, -0.6, 0.3, 0.0], [-0.6, 1, -0.2, 0.1], [0.3, -0.2, 1, 0.0], [0.0, 0.1, 0.0, 1]])
    return pd.DataFrame(R * np.outer(sd, sd), index=f, columns=f)


class Propagation(unittest.TestCase):
    def test_conditional_mean_matches_regression(self):
        S = toy()
        c = pg.conditional(S, "P", -0.05, ["A", "B", "C"], 5, 5)
        Sig = 5 * S.to_numpy()
        np.testing.assert_allclose(c["mu"], Sig[1:, 0] / Sig[0, 0] * -0.05)
        self.assertAlmostEqual(c["m"], 0.05 ** 2 / Sig[0, 0])
        self.assertAlmostEqual(c["alpha"], (5 + c["m"]) / 6)

    def test_claimed_levels(self):
        c = pg.conditional(toy(), "P", -0.05, ["A", "B", "C"], 5, 5)
        np.testing.assert_allclose(pg.claimed_level(c, pg.conditional_mean(c)), 0.5)
        for q in (0.8, 0.95, 0.99):
            np.testing.assert_allclose(pg.claimed_level(c, pg.adverse_quantile(c, q)), q, atol=1e-12)
        lo, hi = pg.band(c, 0.9)
        np.testing.assert_allclose(stats.t.cdf((hi - c["mu"]) / c["scale"], c["dof"]), 0.95)

    def test_adverse_side_follows_the_mean(self):
        c = pg.conditional(toy(), "P", -0.05, ["A", "B", "C"], 5, 5)
        adv = pg.adverse_quantile(c, 0.95)
        self.assertTrue(np.all(np.sign(adv - c["mu"]) == pg.side(c)))

    def test_severity_matched_is_not_the_claimed_quantile(self):
        """The v0.6 construction sits well inside the conditional distribution for weakly linked factors."""
        c = pg.conditional(toy(), "P", -0.05, ["A", "B", "C"], 5, 5)
        lev = pg.claimed_level(c, pg.severity_matched(c, 0.995))
        self.assertTrue(np.all(lev < 0.995))
        self.assertAlmostEqual(float(lev[2]), 0.5)        # factor C is uncorrelated with the primary: no push


class RevisedAFixture(unittest.TestCase):
    def test_fixture_reproduces(self):
        with open(FIX) as fh:
            d = json.load(fh)
        f = [d["primary"]] + d["secondaries"]
        for reg, ref in d["references"].items():
            S = pd.DataFrame(ref["daily_covariance"], index=f, columns=f)
            for name, case in d["cases"].items():
                c = pg.conditional(S, d["primary"], case["move"], d["secondaries"], d["horizon_sessions"], d["copula_df"])
                exp = ref["cases"][name]
                lo, hi = pg.band(c, d["levels"]["band"])
                np.testing.assert_allclose(c["mu"], exp["conditional_mean"], rtol=1e-6, atol=1e-12)
                np.testing.assert_allclose(c["scale"], exp["conditional_scale"], rtol=1e-6, atol=1e-12)
                np.testing.assert_allclose(lo, exp["band_lo"], rtol=1e-6, atol=1e-12)
                np.testing.assert_allclose(hi, exp["band_hi"], rtol=1e-6, atol=1e-12)
                np.testing.assert_allclose(pg.adverse_quantile(c, d["levels"]["adverse"]), exp["adverse_quantile"],
                                           rtol=1e-6, atol=1e-12)
                np.testing.assert_allclose(exp["adverse_claimed_level"], d["levels"]["adverse"], atol=1e-9)
                np.testing.assert_allclose(pg.severity_matched(c, case["tau"]), exp["severity_matched_v06"],
                                           rtol=1e-6, atol=1e-12)
                self.assertAlmostEqual(c["alpha"], exp["alpha"], places=8)

    def test_alpha_grows_with_severity(self):
        with open(FIX) as fh:
            d = json.load(fh)
        for ref in d["references"].values():
            a = [ref["cases"][k]["alpha"] for k in ("mild", "central", "severe")]
            self.assertTrue(a[0] < a[1] < a[2])


if __name__ == "__main__":
    unittest.main()
