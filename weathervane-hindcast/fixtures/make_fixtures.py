#!/usr/bin/env python3
"""Write the engine fixture for uplift A as revised in addendum v0.7.

Run by hand; the fixture embeds its covariance, so it does not change when the references are
re-estimated. code/test_propagation.py checks the reference implementation against it.

  python weathervane-hindcast/fixtures/make_fixtures.py
"""
import json, os, sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "code"))
import propagation as pg  # noqa: E402

FACTORS = ["EQ_US", "CR_US_BAA_10Y", "VOL_US_EQUITY", "RATE_US_10Y", "FX_USD_BROAD", "CM_BRENT"]
PRIMARY = "EQ_US"
H = 5
NU = 5
CASES = {"mild": dict(move=-0.03, tau=0.90), "central": dict(move=-0.06, tau=0.97),
         "severe": dict(move=-0.12, tau=0.995)}
LEVELS = dict(adverse=0.95, band=0.90)


def r6(a):
    return [float(v) for v in np.atleast_1d(a)]


def main():
    C = pd.read_csv(os.path.join(ROOT, "weathervane-covariance-references", "covariances.csv"))
    doc = dict(fixture="propagation_revised_a",
               description="Uplift A as revised in addendum v0.7, one primary. For each regime reference and case, the "
                           "conditional mean, conditional scale, Mahalanobis m and alpha, the 90% band, the adverse "
                           "conditional 95% quantile (the revised severe secondary case), its claimed level, and the "
                           "severity-matched value of uplift A as written in v0.6 for comparison. The covariances are "
                           "daily, copied from weathervane-covariance-references on the date this file was made; the "
                           "horizon multiplies them by h.",
               primary=PRIMARY, secondaries=[f for f in FACTORS if f != PRIMARY], horizon_sessions=H, copula_df=NU,
               levels=LEVELS, cases=CASES, references={})
    for reg in ("full", "calm", "stress"):
        g = C[C.reference_id == f"daily_{reg}"]
        S = g.pivot(index="factor_i", columns="factor_j", values="covariance").loc[FACTORS, FACTORS]
        ref = dict(daily_covariance=[r6(row) for row in S.to_numpy()], cases={})
        secs = doc["secondaries"]
        for name, cs in CASES.items():
            c = pg.conditional(S, PRIMARY, cs["move"], secs, H, NU)
            lo, hi = pg.band(c, LEVELS["band"])
            adv = pg.adverse_quantile(c, LEVELS["adverse"])
            sm = pg.severity_matched(c, cs["tau"])
            ref["cases"][name] = dict(conditional_mean=r6(c["mu"]), conditional_scale=r6(c["scale"]),
                                      mahalanobis_m=float(c["m"]), alpha=float(c["alpha"]),
                                      band_lo=r6(lo), band_hi=r6(hi), adverse_quantile=r6(adv),
                                      adverse_claimed_level=r6(pg.claimed_level(c, adv)),
                                      severity_matched_v06=r6(sm),
                                      severity_matched_claimed_level=r6(pg.claimed_level(c, sm)))
        doc["references"][reg] = ref
    with open(os.path.join(HERE, "propagation_revised_a.json"), "w") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    sev = doc["references"]["stress"]["cases"]["severe"]
    print("stress severe: v0.6 claimed levels", [round(v, 3) for v in sev["severity_matched_claimed_level"]])


if __name__ == "__main__":
    main()
