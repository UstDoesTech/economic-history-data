#!/usr/bin/env python3
"""Write the uplift F engine fixtures from the current event corpus.

Run by hand when the fixtures need regenerating, not on every build: each fixture carries its own
analogue moves, so it stays valid when the corpus changes. code/test_skew_t.py checks that the
reference implementation still gives the recorded results.

  python weathervane-tail-asymmetry/fixtures/make_fixtures.py
"""
import json, os, sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.dirname(HERE)
ROOT = os.path.dirname(FOLDER)
sys.path.insert(0, os.path.join(FOLDER, "code"))
import skew_t  # noqa: E402

DF = 5
SEED = 20261230
DRAWS = 100_000
CASES = {"mild": [0.25, 0.75], "central": [0.5], "severe": [0.01, 0.99]}


def analogues(category, factor, window):
    members = pd.read_csv(os.path.join(FOLDER, "group_members.csv"))
    ids = set(members[(members.group_kind == "scenario_category") & (members.group == category)].event_id)
    m = pd.read_csv(os.path.join(ROOT, "weathervane-event-corpus", "observed", "daily_moves.csv"))
    m = m[(m.factor_id == factor) & (m.window == window) & m.event_id.isin(ids) & np.isfinite(m.z)]
    m = m.sort_values("event_id")
    return [dict(event_id=e, move_z=round(float(z), 6)) for e, z in zip(m.event_id, m.z)]


def evidence_for(category, factor, window, moves):
    x = np.array([a["move_z"] for a in moves])
    ev = skew_t.asymmetry_evidence(x, seed=skew_t.stable_seed("fixture", category, factor, window), df=DF)
    return x, {k: (round(v, 6) if isinstance(v, float) else v) for k, v in ev.items()}


def rounded(p):
    return {k: (round(v, 6) if isinstance(v, float) else v) for k, v in p.items()}


def fixture(name, description, category, factor, window, marginal, expect_valid):
    moves = analogues(category, factor, window)
    x, ev = evidence_for(category, factor, window, moves)
    if marginal == "derived":
        marginal = rounded(skew_t.from_moves(x, DF))
    errors, advisories = skew_t.validate_marginal(marginal, category, ev)
    assert (not errors) == expect_valid, (name, errors)
    doc = dict(
        fixture=name, description=description, schema_change="spec distribution block: family value skew_t "
        "(df, loc, scale, skew) added alongside t; additive minor version bump",
        category=category, factor_id=factor, horizon_window=window, units="trailing-volatility z (see README)",
        marginal=marginal,
        evidence=dict(method="weathervane-tail-asymmetry/code/skew_t.py asymmetry_evidence",
                      seed=skew_t.stable_seed("fixture", category, factor, window), df_for_skew=DF,
                      analogues=moves, result=ev),
        expected=dict(valid=not errors, errors=[c for c, _ in errors], advisories=[c for c, _ in advisories]))
    with open(os.path.join(HERE, f"{name}.json"), "w") as fh:
        json.dump(doc, fh, indent=1)
        fh.write("\n")
    return doc


def golden(valid_doc):
    p = valid_doc["marginal"]
    # the symmetric marginal derive.py would build from the same moves: same df and scale, centred on
    # the same median
    sym = dict(family="t", df=p["df"], loc=round(skew_t.median(p["df"], p["loc"], p["scale"], p["skew"]), 6),
               scale=p["scale"])
    out = dict(fixture="golden_asymmetric_bands",
               description="The derived skew_t marginal for 1-month Baa-Treasury spread moves in credit scenarios, "
                           "against the symmetric t with the same df, loc and scale. Mild and severe cases are read "
                           "at the quantiles below; the bands are visibly asymmetric under skew_t and mirror images "
                           "under t. Both marginals have the same median (the analogues' median), df and scale. The engine's Monte Carlo must reproduce the analytic quantiles within the "
                           "tolerance when it samples the marginal by inversion of uniforms.",
               factor_id=valid_doc["factor_id"], category=valid_doc["category"], units=valid_doc["units"],
               case_quantiles=CASES, monte_carlo=dict(generator="numpy PCG64, default_rng(seed).random(draws)",
                                                       seed=SEED, draws=DRAWS, relative_tolerance=0.03),
               assertions=dict(skew_t_severe_upside_over_downside_min=1.5, t_severe_upside_over_downside=[0.999, 1.001]))
    for label, m in (("skew_t", p), ("t", sym)):
        q = {k: [round(float(skew_t.ppf(u, m["df"], m["loc"], m["scale"], m.get("skew", 0.0))), 6) for u in us]
             for k, us in CASES.items()}
        x = skew_t.rvs(m["df"], m["loc"], m["scale"], m.get("skew", 0.0), DRAWS, SEED)
        mc = {k: [round(float(np.quantile(x, u)), 6) for u in us] for k, us in CASES.items()}
        c = q["central"][0]
        out[label] = dict(marginal=m, analytic=q, monte_carlo=mc,
                          severe_upside=round(q["severe"][1] - c, 6), severe_downside=round(c - q["severe"][0], 6),
                          mild_upside=round(q["mild"][1] - c, 6), mild_downside=round(c - q["mild"][0], 6),
                          severe_upside_over_downside=round((q["severe"][1] - c) / (c - q["severe"][0]), 6))
    assert out["skew_t"]["severe_upside_over_downside"] >= 1.5
    with open(os.path.join(HERE, "golden_asymmetric_bands.json"), "w") as fh:
        json.dump(out, fh, indent=1)
        fh.write("\n")
    return out


def main():
    v = fixture("skew_t_valid", "Credit scenario, Baa-Treasury spread, 1 month: the analogues show a longer upside "
                "(widening) tail, and the marginal is the one derive.py builds from them. Validates.",
                "credit", "CR_US_BAA_10Y", "1m", "derived", True)
    nofx = dict(family="skew_t", df=DF, loc=0.0, scale=1.0, skew=0.3)
    fixture("skew_t_no_evidence", "Geopolitical scenario, Baa-Treasury spread, 1 month: the analogues give no "
            "evidence of asymmetry, the marginal is skewed and there is no deviation_rationale. Fails.",
            "geopolitical", "CR_US_BAA_10Y", "1m", nofx, False)
    fixture("skew_t_no_evidence_with_rationale", "As skew_t_no_evidence, with a deviation_rationale recorded. "
            "Validates with an advisory.", "geopolitical", "CR_US_BAA_10Y", "1m",
            dict(nofx, deviation_rationale="Scenario asserts a sanctions-driven funding squeeze; credit-category "
                 "analogues (upside spread asymmetry) judged more relevant than the geopolitical set."), True)
    fixture("skew_t_contradicts_evidence", "Credit scenario, US equity, 1 month: the analogues show a longer "
            "downside tail, the marginal is skewed to the upside and there is no rationale. Fails.",
            "credit", "EQ_US", "1m", dict(family="skew_t", df=DF, loc=0.0, scale=1.0, skew=0.3), False)
    fixture("skew_t_outside_categories", "Energy and supply scenario, broad dollar, 1 month: the analogues show "
            "upside asymmetry but the category's derived default is symmetric t. A skewed marginal without "
            "rationale fails.", "energy_supply", "FX_USD_BROAD", "1m",
            dict(family="skew_t", df=DF, loc=0.0, scale=1.0, skew=0.4), False)
    fixture("t_with_unused_evidence", "Credit scenario, Baa-Treasury spread, 1 month, symmetric t marginal although "
            "the analogues show asymmetry. Validates with an advisory.", "credit", "CR_US_BAA_10Y", "1m",
            dict(family="t", df=DF, loc=0.0, scale=1.0), True)
    g = golden(v)
    print("skew", v["marginal"]["skew"], "severe up/down", g["skew_t"]["severe_upside_over_downside"])


if __name__ == "__main__":
    main()
