"""Reference implementation of the regime tag and the cascade-detection rules (corpus graph addendum B).

The engine (UstDoesTech/weathervane, src/weathervane/macro.py) ports these functions and is tested
against fixtures/ in this folder. Both read realtime_panel.csv: one row per business day, each value as
it was known at the end of that day.

Regime tag (role 1). Recessionary when the real-time Sahm indicator is at least 0.5 or real-time payrolls
fell over the last three months; non-recessionary when both are known and neither holds; unknown otherwise.

Rule evaluation (role 2). A rule names an indicator column of the panel, a comparison and a threshold,
and a confirmation window in calendar days. It fires at a date when the indicator is known on that date
and every known value in the window ending on it meets the condition. A rule fires or not at a date; it
does not change any number in a run unless its status is validated (see build_macro.py for the gate).
"""
import math

import pandas as pd

SAHM_THRESHOLD = 0.5
OPS = {"<": lambda x, t: x < t, "<=": lambda x, t: x <= t, ">": lambda x, t: x > t, ">=": lambda x, t: x >= t}


def regime(sahm, payems_3m_change):
    """'recessionary', 'non_recessionary' or 'unknown' from the two real-time labour-market readings."""
    s = None if sahm is None or (isinstance(sahm, float) and math.isnan(sahm)) else float(sahm)
    p = None if payems_3m_change is None or (isinstance(payems_3m_change, float) and math.isnan(payems_3m_change)) \
        else float(payems_3m_change)
    if (s is not None and s >= SAHM_THRESHOLD) or (p is not None and p < 0):
        return "recessionary"
    if s is not None and p is not None:
        return "non_recessionary"
    return "unknown"


def state_date(panel, date, before=False):
    """The panel date whose row holds what was known at `date`: the last business day on or before it,
    or strictly before it when before=True (the state just ahead of an event). None outside the panel."""
    d = pd.Timestamp(date)
    idx = panel.index
    pos = idx.searchsorted(d, side="left" if before else "right") - 1
    if pos < 0:
        return None
    return idx[pos]


def evaluate_rule(panel, rule, date, before=True):
    """Evaluate one rule at a date. Returns a dict: rule_id, state_date, indicator, value, threshold,
    op, fired (True, False, or None when the indicator is not known on the state date)."""
    sd = state_date(panel, date, before=before)
    ind, cond = rule["indicator"], rule["condition"]
    op, thr = cond["op"], float(cond["value"])
    out = dict(rule_id=rule["rule_id"], state_date=None if sd is None else sd.date().isoformat(), indicator=ind,
               op=op, threshold=thr, value=None, fired=None)
    if sd is None or ind not in panel.columns:
        return out
    v = panel.at[sd, ind]
    if pd.isna(v):
        return out
    out["value"] = float(v)
    lo = sd - pd.Timedelta(days=int(rule.get("confirmation_window_days", 0)))
    w = panel.loc[lo:sd, ind].dropna()
    out["fired"] = bool(all(OPS[op](float(x), thr) for x in w))
    return out


def in_scope(rule, edge):
    """Whether a rule covers an edge: by edge id, or by mechanism type."""
    sc = rule.get("scope", {})
    if "edge_ids" in sc:
        return edge["edge_id"] in sc["edge_ids"]
    return edge.get("mechanism_type") == sc.get("mechanism_type")
