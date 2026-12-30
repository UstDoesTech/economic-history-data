#!/usr/bin/env python3
"""Write the uplift H persistence-advisory fixtures from the current category_durations.csv.

Run by hand; each fixture embeds the duration rows it was judged on.
  python weathervane-persistence/fixtures/make_fixtures.py
"""
import json, os, sys

import pandas as pd
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FOLDER, "code"))
import persistence_rule as pr  # noqa: E402

COLS = ["group", "event_months", "persistence_month", "unrate_change_last_significant_month",
        "indpro_gap_last_significant_month"]


def main():
    cfg = yaml.safe_load(open(os.path.join(FOLDER, "persistence.yaml")))["advisory"]
    cat = pd.read_csv(os.path.join(FOLDER, "category_durations.csv")).dropna(subset=["persistence_month"])
    rows = {r["group"]: {k: (int(r[k]) if k != "group" else r[k]) for k in COLS} for _, r in cat.iterrows()}
    cases = [
        ("credit_3m", "Credit scenario with a 3-month horizon: validates, with the persistence advisory.",
         dict(category="credit", horizon_months=3, shock_types=["credit_supply"]), True),
        ("credit_24m", "Credit scenario with a 24-month horizon: validates, no advisory.",
         dict(category="credit", horizon_months=24, shock_types=["credit_supply"]), False),
        ("financial_3m_no_type", "Financial scenario, 3 months, no shock type stated: advisory from the category.",
         dict(category="financial", horizon_months=3), True),
        ("symbolic_3m", "Financial scenario hypothesised as symbolic, 3 months: no advisory (WS7).",
         dict(category="financial", horizon_months=3, shock_types=["symbolic"]), False),
        ("geopolitical_3m", "Geopolitical scenario, 3 months: category not covered by the advisory.",
         dict(category="geopolitical", horizon_months=3, shock_types=["supply_scarcity"]), False),
    ]
    for name, desc, spec, expect in cases:
        used = {g: rows[g] for g in [f"category:{spec['category']}"] + [f"shock_type:{t}" for t in spec.get("shock_types", [])]
                if g in rows}
        adv = pr.advisory(spec, used, cfg)
        assert (adv is not None) == expect, (name, adv)
        doc = dict(fixture=f"persistence_{name}", description=desc, spec=spec, advisory_config=cfg, durations=used,
                   expected=dict(valid=True, advisory=adv))
        with open(os.path.join(HERE, f"persistence_{name}.json"), "w") as fh:
            json.dump(doc, fh, indent=1)
            fh.write("\n")
        print(name, adv["note"] if adv else "no advisory")


if __name__ == "__main__":
    main()
