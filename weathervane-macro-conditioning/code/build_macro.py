#!/usr/bin/env python3
"""Build Weathervane's real-time macro panel, regime check and cascade-rule validation (corpus graph
addendum B).

Macro series have three roles in Weathervane, and are excluded from a fourth:
  1. passive conditioning: regime tagging (recessionary or not) and comparison of a scenario's macro
     state with its analogues';
  2. rule-based cascade detection: deterministic threshold rules (cascade_rules.yaml) that flag
     whether a corpus edge should be considered active for a scenario run;
  3. hindcast validation: the real-time regime tag checked against NBER recession dates;
  excluded: macro series are not propagated factors. No portfolio position is given a direct GDP or
  unemployment sensitivity; transmission into P&L runs through market factors only.

Every value is what was known at the end of that business day (addendum B.2):
  - ALFRED vintages for the revised monthly and quarterly series: a vintage counts from its
    realtime_start (the release date), and each indicator is computed on the series as that vintage
    held it;
  - FRED series that are not revised, or not fetched with vintages, with a publication lag: daily
    rates count from the next calendar day, weekly initial claims from five days after the week ends;
  - carry-forward with a staleness cap, never interpolation: a monthly reading lapses 100 days after
    the start of its observation month, a quarterly one 200 days after its quarter starts, weekly
    claims 21 days after the week ends and a daily rate after 10 days.

Outputs (in this folder):
  realtime_panel.csv            one row per business day from 1960-03-15
  event_macro_state.csv         the state just before each corpus event (the business day before)
  checks/regime_vs_nber.csv     real-time regime tag against NBER dates, by day
  checks/recession_detection.csv  per NBER recession: days from its first month to a real-time tag
  checks/rule_validation.csv    each rule at each positive (edge) and negative (near-miss) instance
  checks/rule_gate.csv          each rule's gate result
  fixtures/                     regime and rule evaluations at fixed dates, for the engine's tests
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv

  python weathervane-macro-conditioning/code/build_macro.py
"""
import csv, hashlib, json, os, sys
from fractions import Fraction

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macro_rules import evaluate_rule, in_scope, regime, state_date  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
FRED = os.path.join(ROOT, "fred-alfred-macro-series")
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
START = pd.Timestamp("1960-03-15")   # first UNRATE vintage
INPUTS = {}

MONTHLY_CAP, QUARTERLY_CAP, WEEKLY_CAP, DAILY_CAP = 100, 200, 21, 10


def _read(rel, **kw):
    p = os.path.join(ROOT, rel)
    INPUTS[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return pd.read_csv(p, **kw)


def vintage_indicator(series_id, fn, cap_days):
    """Compute fn(series as held by a vintage) at every vintage date. fn takes a float Series indexed by
    observation date and returns (value, last observation date). Returns a frame indexed by vintage date
    with columns value and obs (the observation date the value describes)."""
    d = _read(f"fred-alfred-macro-series/alfred/{series_id}_vintages.csv", dtype=str)
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    d = d.dropna(subset=["value"])
    rs = d.realtime_start.to_numpy()
    re_ = d.realtime_end.to_numpy()
    obs = pd.to_datetime(d.observation_date).to_numpy()
    val = d.value.to_numpy(float)
    rows = []
    for v in sorted(set(rs)):
        m = (rs <= v) & (re_ >= v)
        s = pd.Series(val[m], index=obs[m]).sort_index()
        s = s[~s.index.duplicated(keep="last")]
        value, last = fn(s)
        rows.append((pd.Timestamp(v), value, last))
    out = pd.DataFrame(rows, columns=["vintage", "value", "obs"]).set_index("vintage")
    out.attrs["cap_days"] = cap_days
    return out


def _last(s):
    return float(s.iloc[-1]), s.index[-1]


def _sahm(s):
    ma = s.rolling(3).mean()
    if len(ma.dropna()) < 13:
        return np.nan, s.index[-1]
    return float(ma.iloc[-1] - ma.iloc[-13:].min()), s.index[-1]


def _change(months, pct=False, annualise=None):
    def f(s):
        if len(s) <= months:
            return np.nan, s.index[-1]
        a, b = float(s.iloc[-1]), float(s.iloc[-1 - months])
        if annualise:
            return 100.0 * ((a / b) ** annualise - 1.0), s.index[-1]
        return (100.0 * (a / b - 1.0) if pct else a - b), s.index[-1]
    return f


def on_days(days, frame, cap_days, lag_days=0):
    """Carry a frame indexed by availability date (value, obs) onto business days, with the staleness cap
    measured from the observation date."""
    f = frame.copy()
    f.index = f.index + pd.Timedelta(days=lag_days)
    f = f[~f.index.duplicated(keep="last")].sort_index()
    r = f.reindex(days, method="ffill")
    stale = (days - pd.DatetimeIndex(r["obs"])) > pd.Timedelta(days=cap_days)
    out = r["value"].astype(float)
    out[np.asarray(stale) | r["obs"].isna().to_numpy()] = np.nan
    return out


def daily_series(sid):
    d = _read(f"fred-alfred-macro-series/fred/{sid}.csv")
    d[sid] = pd.to_numeric(d[sid], errors="coerce")
    d = d.dropna()
    return pd.Series(d[sid].to_numpy(float), index=pd.to_datetime(d.observation_date))


def build_panel():
    vint = dict(
        unrate=(vintage_indicator("UNRATE", _last, MONTHLY_CAP), MONTHLY_CAP),
        sahm=(vintage_indicator("UNRATE", _sahm, MONTHLY_CAP), MONTHLY_CAP),
        payems_3m_change=(vintage_indicator("PAYEMS", _change(3), MONTHLY_CAP), MONTHLY_CAP),
        indpro_yoy=(vintage_indicator("INDPRO", _change(12, pct=True), MONTHLY_CAP), MONTHLY_CAP),
        cpi_yoy=(vintage_indicator("CPIAUCSL", _change(12, pct=True), MONTHLY_CAP), MONTHLY_CAP),
        gdp_qoq_saar=(vintage_indicator("GDPC1", _change(1, annualise=4), QUARTERLY_CAP), QUARTERLY_CAP),
    )
    last_info = max(f.index.max() for f, _ in vint.values())

    icsa = daily_series("ICSA")
    ma4 = icsa.rolling(4).mean()
    chg = ma4 - ma4.shift(4)
    z = chg / chg.rolling(1040, min_periods=260).std()
    t10 = daily_series("T10Y3M")
    t10min = t10.rolling("548D").min()
    dff = daily_series("DFF")
    dff24 = dff - dff.reindex(dff.index - pd.DateOffset(months=24), method="ffill").to_numpy()
    last_info = max(last_info, icsa.index.max() + pd.Timedelta(days=5), t10.index.max() + pd.Timedelta(days=1),
                    dff.index.max() + pd.Timedelta(days=1))

    days = pd.bdate_range(START, last_info)
    P = pd.DataFrame(index=days)
    P.index.name = "date"
    for col, (frame, cap) in vint.items():
        P[col] = on_days(days, frame, cap)

    def obs_frame(s):
        return pd.DataFrame({"value": s.to_numpy(float), "obs": s.index}, index=s.index)

    P["claims_4wk_ma"] = on_days(days, obs_frame(ma4.dropna()), WEEKLY_CAP, lag_days=5)
    P["claims_4wk_change_z"] = on_days(days, obs_frame(z.dropna()), WEEKLY_CAP, lag_days=5)
    P["t10y3m"] = on_days(days, obs_frame(t10), DAILY_CAP, lag_days=1)
    P["t10y3m_min_18m"] = on_days(days, obs_frame(t10min), DAILY_CAP, lag_days=1)
    P["fedfunds_change_24m"] = on_days(days, obs_frame(dff24.dropna()), DAILY_CAP, lag_days=1)
    P["regime_realtime"] = [regime(s, p) for s, p in zip(P.sahm, P.payems_3m_change)]

    rec = daily_series("USREC")
    P["usrec_expost"] = rec.reindex(days, method="ffill").to_numpy()
    return P


def recession_detection(P):
    rec = daily_series("USREC")
    rec = rec[rec.index >= START - pd.DateOffset(months=1)]
    starts = [d for d, prev, cur in zip(rec.index[1:], rec.to_numpy()[:-1], rec.to_numpy()[1:]) if prev == 0 and cur == 1]
    ends = [d for d, prev, cur in zip(rec.index[1:], rec.to_numpy()[:-1], rec.to_numpy()[1:]) if prev == 1 and cur == 0]
    rows = []
    for s in starts:
        e = next((x for x in ends if x > s), None)
        # The first onset of the tag (a day tagged recessionary after one that was not) from six months
        # before the recession's first month to its last month. A tag carried over from the previous
        # recession is not an onset.
        tag = (P.regime_realtime == "recessionary")
        onset = tag & ~tag.shift(1, fill_value=False)
        sub = onset.loc[s - pd.DateOffset(months=6):(e or P.index[-1])]
        hit = sub.index[sub.to_numpy()]
        first = hit[0] if len(hit) else None
        rows.append(dict(recession_start=s.date().isoformat(), recession_end=None if e is None else e.date().isoformat(),
                         first_realtime_tag=None if first is None else first.date().isoformat(),
                         days_after_start=None if first is None else int((first - s).days)))
    return pd.DataFrame(rows)


def expansion_after_trough(P):
    rec = daily_series("USREC")
    ends = [d for d, prev, cur in zip(rec.index[1:], rec.to_numpy()[:-1], rec.to_numpy()[1:]) if prev == 1 and cur == 0]
    m = (P.regime_realtime == "recessionary") & (P.usrec_expost == 0)
    near = pd.Series(False, index=P.index)
    for e in ends:
        near.loc[e:e + pd.DateOffset(months=24)] = True
    return int((m & near).sum())


def main():
    P = build_panel()
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "fixtures"), exist_ok=True)
    # Write the numbers at six significant figures, read them back, and tag the regime from the values
    # as written, so the file, the checks, the fixtures and the engine all see the same numbers.
    path = os.path.join(HERE, "realtime_panel.csv")
    P.drop(columns=["regime_realtime"]).to_csv(path, date_format="%Y-%m-%d", float_format="%.6g", lineterminator="\n")
    P = pd.read_csv(path, parse_dates=["date"], index_col="date")
    P.insert(len(P.columns) - 1, "regime_realtime", [regime(s, p) for s, p in zip(P.sahm, P.payems_3m_change)])
    P.to_csv(path, date_format="%Y-%m-%d", float_format="%.6g", lineterminator="\n")
    P = pd.read_csv(path, parse_dates=["date"], index_col="date")

    # Regime against NBER, by day.
    known = P[(P.regime_realtime != "unknown") & P.usrec_expost.notna()]
    rt = (known.regime_realtime == "recessionary").astype(int)
    ex = known.usrec_expost.astype(int)
    conf = pd.DataFrame([dict(realtime=r, nber=n, days=int(((rt == (r == "recessionary")) & (ex == n)).sum()))
                         for r in ("recessionary", "non_recessionary") for n in (1, 0)])
    conf.to_csv(os.path.join(HERE, "checks", "regime_vs_nber.csv"), index=False, lineterminator="\n")
    det = recession_detection(P)
    det.to_csv(os.path.join(HERE, "checks", "recession_detection.csv"), index=False, lineterminator="\n")

    # State just before each corpus event.
    ev = _read("weathervane-event-corpus/events.csv")
    cols = ["unrate", "sahm", "payems_3m_change", "indpro_yoy", "cpi_yoy", "gdp_qoq_saar", "claims_4wk_change_z",
            "t10y3m", "t10y3m_min_18m", "fedfunds_change_24m", "regime_realtime", "usrec_expost"]
    rows = []
    for r in ev.itertuples():
        sd = state_date(P, r.event_date, before=True)
        row = dict(event_id=r.event_id, event_date=r.event_date, region=r.region,
                   state_date=None if sd is None else sd.date().isoformat())
        for c in cols:
            v = None if sd is None else P.at[sd, c]
            row[c] = None if v is None or (not isinstance(v, str) and pd.isna(v)) else (v if isinstance(v, str) else float(v))
        if sd is None:
            row["regime_realtime"] = "unknown"
        rows.append(row)
    states = pd.DataFrame(rows)
    states.to_csv(os.path.join(HERE, "event_macro_state.csv"), index=False, lineterminator="\n")
    dates = dict(zip(ev.event_id, ev.event_date))

    # Rules. The gate counts source events with the indicator known (fired is not None).
    cfg_path = os.path.join(HERE, "cascade_rules.yaml")
    INPUTS["weathervane-macro-conditioning/cascade_rules.yaml"] = hashlib.sha256(open(cfg_path, "rb").read()).hexdigest()
    cfg = yaml.safe_load(open(cfg_path))
    recon = []
    for c in cfg["reconciliation"]:
        got = states.set_index("event_id").at[c["event_id"], "regime_realtime"]
        recon.append(dict(event_id=c["event_id"], expected=c["expected_regime"], realtime=got, ok=got == c["expected_regime"]))
    recon_ok = all(r["ok"] for r in recon)

    edges = _read("weathervane-event-corpus/edges.csv").to_dict("records")
    nm = _read("weathervane-event-corpus/near_misses.csv").drop_duplicates("near_miss_id").to_dict("records")
    val_rows, gate_rows = [], []
    g = cfg["gate"]
    for rule in cfg["rules"]:
        # An instance is a source event: edges (positives) or near-misses (negatives) that leave the same
        # event share its date, so they count once.
        inst = {}
        for e in edges:
            if in_scope(rule, e):
                inst.setdefault(("positive", e["source_event_id"]), []).append(e["edge_id"])
        if "mechanism_type" in rule.get("scope", {}):
            for n in nm:
                if n["mechanism_type"] == rule["scope"]["mechanism_type"]:
                    inst.setdefault(("negative", n["source_event_id"]), []).append(n["near_miss_id"])
        for (kind, eid), ids in inst.items():
            iid = ";".join(ids)
            res = evaluate_rule(P, rule, dates[eid], before=True)
            val_rows.append(dict(rule_id=rule["rule_id"], instance=kind, instance_id=iid, event_id=eid,
                                 event_date=dates[eid], state_date=res["state_date"],
                                 value=res["value"],
                                 fired=res["fired"]))
        vr = [v for v in val_rows if v["rule_id"] == rule["rule_id"] and v["fired"] is not None]
        pos = [v for v in vr if v["instance"] == "positive"]
        neg = [v for v in vr if v["instance"] == "negative"]
        hit = sum(v["fired"] for v in pos) / len(pos) if pos else None
        fa = sum(v["fired"] for v in neg) / len(neg) if neg else None
        reasons = []
        if not recon_ok:
            reasons.append("regime reconciliation failed")
        if len(pos) < g["min_positive"]:
            reasons.append(f"{len(pos)} positive instance{'' if len(pos) == 1 else 's'} with data, gate needs {g['min_positive']}")
        if len(neg) < g["min_negative"]:
            reasons.append(f"{len(neg)} negative instance{'' if len(neg) == 1 else 's'} with data, gate needs {g['min_negative']}")
        if pos and Fraction(sum(v["fired"] for v in pos), len(pos)) < Fraction(g["min_hit_rate"]):
            reasons.append(f"hit rate {hit:.2f} below {g['min_hit_rate']}")
        if neg and Fraction(sum(v["fired"] for v in neg), len(neg)) > Fraction(g["max_false_alarm_rate"]):
            reasons.append(f"false-alarm rate {fa:.2f} above {g['max_false_alarm_rate']}")
        gate_rows.append(dict(rule_id=rule["rule_id"], indicator=rule["indicator"], status=rule["status"],
                              positives=len(pos), positives_fired=sum(v["fired"] for v in pos),
                              negatives=len(neg), negatives_fired=sum(v["fired"] for v in neg),
                              hit_rate=None if hit is None else round(hit, 4),
                              false_alarm_rate=None if fa is None else round(fa, 4),
                              passes_gate=not reasons, reasons="; ".join(reasons)))
    pd.DataFrame(val_rows).to_csv(os.path.join(HERE, "checks", "rule_validation.csv"), index=False, lineterminator="\n")
    gate = pd.DataFrame(gate_rows)
    gate.to_csv(os.path.join(HERE, "checks", "rule_gate.csv"), index=False, lineterminator="\n")

    # Fixtures for the engine: regime and every rule at fixed dates (the reconciliation and validation
    # instances, plus month-ends of selected years), evaluated at the date itself and just before it.
    fx_dates = sorted({v["event_date"] for v in val_rows} | {c["event_id"] and dates[c["event_id"]] for c in cfg["reconciliation"]}
                      | {d.date().isoformat() for d in pd.date_range("1975-01-31", "2026-11-30", freq="7ME")})
    fx = []
    for d in fx_dates:
        for before in (True, False):
            sd = state_date(P, d, before=before)
            reg = "unknown" if sd is None else P.at[sd, "regime_realtime"]
            for rule in cfg["rules"]:
                res = evaluate_rule(P, rule, d, before=before)
                fx.append(dict(date=d, before=before, regime=reg, **{k: res[k] for k in ("rule_id", "state_date", "value", "fired")}))
    pd.DataFrame(fx).to_csv(os.path.join(HERE, "fixtures", "rule_evaluations.csv"), index=False, lineterminator="\n")

    bad = gate[(gate.status == "validated") & ~gate.passes_gate]
    write_summary(P, conf, det, states, recon, gate)
    write_meta()
    if not recon_ok:
        sys.exit("regime reconciliation failed: " + json.dumps(recon, default=str))
    if len(bad):
        sys.exit("rules marked validated fail the gate: " + ", ".join(bad.rule_id))


def write_summary(P, conf, det, states, recon, gate):
    c = {(r.realtime, r.nber): r.days for r in conf.itertuples()}
    tp, fp, fn, tn = c[("recessionary", 1)], c[("recessionary", 0)], c[("non_recessionary", 1)], c[("non_recessionary", 0)]
    L = ["# Real-time macro conditioning: build summary", "",
         f"Panel: {len(P)} business days, {P.index[0].date()} to {P.index[-1].date()}.", "",
         "## Regime tag against NBER recession dates", "",
         "Days on which both the real-time tag and the NBER date are known.", "",
         "| | NBER recession | NBER expansion |", "|---|---|---|",
         f"| real-time recessionary | {tp} | {fp} |", f"| real-time non-recessionary | {fn} | {tn} |", "",
         f"The tag agrees with NBER on {100 * (tp + tn) / (tp + fp + fn + tn):.1f}% of days. "
         f"It catches {100 * tp / (tp + fn):.1f}% of recession days and is wrong on {100 * fp / (fp + tn):.1f}% of expansion days.", "",
         "Days from each recession's first month (NBER) to the first real-time recessionary tag (negative: before it):", "",
         "| Recession start | End | First real-time tag | Days after start |", "|---|---|---|---|"]
    for r in det.itertuples():
        L.append(f"| {r.recession_start} | {r.recession_end or 'open'} | {r.first_realtime_tag or 'none'} | "
                 f"{'' if pd.isna(r.days_after_start) else int(r.days_after_start)} |")
    k = states.regime_realtime.value_counts()
    after = expansion_after_trough(P)
    L += ["", f"Of the {fp} expansion days tagged recessionary, {after} ({100 * after / fp:.0f}%) fall in the 24 months after an NBER trough, "
          "when unemployment is often still rising and payrolls still falling.", ""]
    L += ["## Corpus events", "",
          f"State just before each of {len(states)} events: {int(k.get('recessionary', 0))} recessionary, "
          f"{int(k.get('non_recessionary', 0))} non-recessionary, {int(k.get('unknown', 0))} unknown (before 1960 or data missing).", "",
          "Reconciliation (addendum B.3 ingestion gate):", "", "| Event | Expected | Real-time | OK |", "|---|---|---|---|"]
    for r in recon:
        L.append(f"| {r['event_id']} | {r['expected']} | {r['realtime']} | {'yes' if r['ok'] else 'no'} |")
    L += ["", "## Cascade-detection rules", "",
          "| Rule | Indicator | Status | Positives fired | Negatives fired | Passes gate | Why not |", "|---|---|---|---|---|---|---|"]
    for r in gate.itertuples():
        L.append(f"| {r.rule_id} | {r.indicator} | {r.status} | {r.positives_fired} of {r.positives} | "
                 f"{r.negatives_fired} of {r.negatives} | {'yes' if r.passes_gate else 'no'} | {r.reasons} |")
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")


def write_meta():
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-macro-conditioning/code/build_macro.py", pandas=pd.__version__,
                       numpy=np.__version__, pyyaml=yaml.__version__, inputs=dict(sorted(INPUTS.items()))),
                  fh, indent=1, sort_keys=True)
        fh.write("\n")
    rows = []
    for dp, _, fs in os.walk(HERE):
        if os.path.relpath(dp, HERE).split(os.sep)[0] in ("code",):
            continue
        for f in fs:
            if f == "MANIFEST.csv":
                continue
            p = os.path.join(dp, f)
            rows.append([os.path.relpath(p, HERE), os.path.getsize(p), hashlib.sha256(open(p, "rb").read()).hexdigest()])
    with open(os.path.join(HERE, "MANIFEST.csv"), "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["file", "bytes", "sha256"])
        w.writerows(sorted(rows))


if __name__ == "__main__":
    main()
