#!/usr/bin/env python3
"""Tests for the skew_t reference implementation and the uplift F fixtures.

  python -m unittest discover -s weathervane-tail-asymmetry/code -p "test_*.py"
"""
import glob, json, math, os, sys, unittest

import numpy as np
import pandas as pd
from scipy import integrate, stats

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skew_t  # noqa: E402

FOLDER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIX = os.path.join(FOLDER, "fixtures")
CASES = [(5, 0.0), (5, 0.4), (4, -0.6), (10, 0.8), (30, -0.2)]


class Distribution(unittest.TestCase):
    def test_density_mean_variance(self):
        for df, k in CASES:
            f = lambda x, p=0: x ** p * skew_t.pdf(x, df, 1.0, 2.0, k)
            self.assertAlmostEqual(integrate.quad(f, -np.inf, np.inf)[0], 1.0, places=6)
            self.assertAlmostEqual(integrate.quad(lambda x: f(x, 1), -np.inf, np.inf)[0], 1.0, places=5)
            var = integrate.quad(lambda x: (x - 1) ** 2 * skew_t.pdf(x, df, 1.0, 2.0, k), -np.inf, np.inf)[0]
            self.assertAlmostEqual(var, skew_t.mean_var(df, 1.0, 2.0, k)[1], places=4)

    def test_cdf_ppf_inverse_and_cdf_is_integral_of_pdf(self):
        u = np.array([1e-5, 0.01, 0.2, 0.5, 0.8, 0.99, 1 - 1e-5])
        for df, k in CASES:
            x = skew_t.ppf(u, df, -0.5, 1.5, k)
            np.testing.assert_allclose(skew_t.cdf(x, df, -0.5, 1.5, k), u, atol=1e-12)
            self.assertTrue(np.all(np.diff(x) > 0))
            for b in (-3.0, 0.0, 2.5):
                area = integrate.quad(lambda t: skew_t.pdf(t, df, -0.5, 1.5, k), -np.inf, b)[0]
                self.assertAlmostEqual(area, float(skew_t.cdf(b, df, -0.5, 1.5, k)), places=8)

    def test_skew_zero_is_the_symmetric_t(self):
        x = np.linspace(-8, 8, 41)
        for df in (3, 5, 12):
            np.testing.assert_allclose(skew_t.pdf(x, df, 0.7, 1.3, 0.0), stats.t.pdf(x, df, 0.7, 1.3), rtol=1e-12)
            np.testing.assert_allclose(skew_t.cdf(x, df, 0.7, 1.3, 0.0), stats.t.cdf(x, df, 0.7, 1.3), atol=1e-12)

    def test_skew_sign_and_mirror(self):
        x = np.linspace(-6, 6, 25)
        np.testing.assert_allclose(skew_t.pdf(x, 5, 0, 1, 0.5), skew_t.pdf(-x, 5, 0, 1, -0.5), rtol=1e-12)
        q = skew_t.ppf([0.01, 0.5, 0.99], 5, 0, 1, 0.5)
        self.assertGreater(q[2] - q[1], 1.5 * (q[1] - q[0]))

    def test_rvs_deterministic(self):
        a = skew_t.rvs(5, 0, 1, 0.3, 1000, 42)
        np.testing.assert_array_equal(a, skew_t.rvs(5, 0, 1, 0.3, 1000, 42))

    def test_parameter_checks(self):
        for bad in ((2, 1, 0), (5, 0, 0), (5, 1, 1.0), (5, 1, -1.2)):
            with self.assertRaises(ValueError):
                skew_t.pdf(0.0, bad[0], 0.0, bad[1], bad[2])


class Derivation(unittest.TestCase):
    def test_ratio_map_round_trip(self):
        for k in (-0.8, -0.3, 0.0, 0.25, 0.7):
            self.assertAlmostEqual(skew_t.skew_from_ratio(skew_t.median_scale_ratio(k, 5), 5), k, places=3)

    def test_from_moves_recovers_parameters(self):
        for k in (-0.5, 0.0, 0.5):
            x = skew_t.rvs(5, 0.3, 1.0, k, 200_000, 11)
            p = skew_t.from_moves(x, 5)
            self.assertAlmostEqual(p["skew"], k, delta=0.03)
            self.assertAlmostEqual(p["scale"], 1.0, delta=0.05)
            self.assertAlmostEqual(skew_t.median(5, p["loc"], p["scale"], p["skew"]), float(np.median(x)), places=9)

    def test_mle(self):
        x = skew_t.rvs(5, 0.3, 1.0, 0.5, 20_000, 3)
        p = skew_t.fit_mle(x, 5)
        self.assertTrue(p["converged"])
        self.assertAlmostEqual(p["skew"], 0.5, delta=0.05)

    def test_evidence(self):
        ev = skew_t.asymmetry_evidence(skew_t.rvs(5, 0, 1, 0.6, 60, 5), seed=1)
        self.assertTrue(ev["evidenced"])
        self.assertEqual(ev["direction"], "upside")
        ev = skew_t.asymmetry_evidence(skew_t.rvs(5, 0, 1, 0.6, 8, 5), seed=1)
        self.assertFalse(ev["evidenced"])          # too few moves to claim anything
        ev = skew_t.asymmetry_evidence(skew_t.rvs(5, 0, 1, 0.0, 60, 9), seed=1)
        self.assertEqual(ev["direction"], "none")


class Fixtures(unittest.TestCase):
    """WS3: skew_t fixtures validate; a skewed marginal without evidence fails without a rationale."""

    def load(self, name):
        with open(os.path.join(FIX, f"{name}.json")) as fh:
            return json.load(fh)

    def test_validator_fixtures(self):
        names = [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(FIX, "*.json")))
                 if not p.endswith("golden_asymmetric_bands.json")]
        self.assertGreaterEqual(len(names), 6)
        for name in names:
            d = self.load(name)
            x = np.array([a["move_z"] for a in d["evidence"]["analogues"]])
            ev = skew_t.asymmetry_evidence(x, seed=d["evidence"]["seed"], df=d["evidence"]["df_for_skew"])
            self.assertEqual(ev["evidenced"], d["evidence"]["result"]["evidenced"], name)
            self.assertEqual(ev["direction"], d["evidence"]["result"]["direction"], name)
            errors, advisories = skew_t.validate_marginal(d["marginal"], d["category"], ev)
            self.assertEqual(not errors, d["expected"]["valid"], name)
            self.assertEqual([c for c, _ in errors], d["expected"]["errors"], name)
            self.assertEqual([c for c, _ in advisories], d["expected"]["advisories"], name)

    def test_required_cases_present(self):
        self.assertTrue(self.load("skew_t_valid")["expected"]["valid"])
        bad = self.load("skew_t_no_evidence")
        self.assertFalse(bad["expected"]["valid"])
        self.assertFalse(bad["evidence"]["result"]["evidenced"])
        self.assertNotIn("deviation_rationale", bad["marginal"])
        self.assertTrue(self.load("skew_t_no_evidence_with_rationale")["expected"]["valid"])

    def test_valid_marginal_is_the_derived_one(self):
        d = self.load("skew_t_valid")
        x = np.array([a["move_z"] for a in d["evidence"]["analogues"]])
        p = skew_t.from_moves(x, d["marginal"]["df"])
        for k in ("loc", "scale", "skew"):
            self.assertAlmostEqual(p[k], d["marginal"][k], places=5)

    def test_golden_asymmetric_bands(self):
        """WS4: the skewed marginal produces visibly asymmetric mild/severe bands."""
        g = self.load("golden_asymmetric_bands")
        mc = g["monte_carlo"]
        for label in ("skew_t", "t"):
            m = g[label]["marginal"]
            k = m.get("skew", 0.0)
            for case, us in g["case_quantiles"].items():
                q = skew_t.ppf(us, m["df"], m["loc"], m["scale"], k)
                np.testing.assert_allclose(q, g[label]["analytic"][case], atol=2e-6)
                x = skew_t.rvs(m["df"], m["loc"], m["scale"], k, mc["draws"], mc["seed"])
                np.testing.assert_allclose(np.quantile(x, us), g[label]["analytic"][case],
                                           rtol=mc["relative_tolerance"], atol=0.02)
        self.assertGreaterEqual(g["skew_t"]["severe_upside_over_downside"],
                                g["assertions"]["skew_t_severe_upside_over_downside_min"])
        lo, hi = g["assertions"]["t_severe_upside_over_downside"]
        self.assertTrue(lo <= g["t"]["severe_upside_over_downside"] <= hi)
        self.assertAlmostEqual(g["skew_t"]["analytic"]["central"][0], g["t"]["analytic"]["central"][0], places=5)


class Evidence(unittest.TestCase):
    def test_skew_default_only_where_allowed(self):
        p = os.path.join(FOLDER, "evidence.csv")
        if not os.path.exists(p):
            self.skipTest("evidence.csv not built")
        ev = pd.read_csv(p)
        sk = ev[ev.derived_family == "skew_t"]
        self.assertTrue(set(sk.group) <= set(skew_t.SKEW_CATEGORIES))
        self.assertTrue((sk.asymmetry != "none").all())
        self.assertTrue((np.sign(sk["skew"]) == np.where(sk.asymmetry == "upside", 1, -1)).all())


if __name__ == "__main__":
    unittest.main()
