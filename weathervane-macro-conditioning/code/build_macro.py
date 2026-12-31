#!/usr/bin/env python3
"""Build Weathervane's real-time macro panels for the United States, the United Kingdom and the euro
area, the regime checks and the cascade-rule validation (corpus graph addendum B).

Macro series have three roles in Weathervane, and are excluded from a fourth:
  1. passive conditioning: a regime tag (recessionary or not) per economy, and the macro state just
     before each corpus event in that event's economy (economies.yaml);
  2. rule-based cascade detection: deterministic threshold rules (cascade_rules.yaml), evaluated in the
     economy of the event an edge leads to;
  3. hindcast validation: each economy's real-time regime tag against its recession dating;
  excluded: macro series are not propagated factors.

Every value is what was known at the end of that business day (addendum B.2):
  - revised series come from vintages. United States: ALFRED, a vintage counting from its release
    date. United Kingdom: OECD revisions editions from February 1999. Euro area: the ECB Real Time
    Database from January 2001 and OECD editions from February 2015; at each date the source whose
    latest vintage reaches the most recent observation counts. An ECB vintage counts from its timestamp; an OECD edition YYYYMM counts from the first
    day of the following month, a conservative date since the OECD does not publish the day an
    edition's data were compiled. Each indicator is computed on the series as its vintage held it.
  - series that are not revised come with a publication lag: daily rates from the next day, US weekly
    claims from five days after the week ends, euro-area monthly average yields from the first day of
    the next month.
  - readings are carried forward, never interpolated, up to a staleness cap counted from the
    observation date (see CAPS).

Outputs (in this folder):
  realtime_panel.csv, realtime_panel_uk.csv, realtime_panel_ea.csv   one row per business day
  event_macro_state.csv          the state just before each corpus event, in its economy
  checks/regime_vs_dating.csv    each economy's real-time tag against its recession dating, by day
  checks/recession_detection.csv per dated recession: days from its first month to a real-time onset
  checks/rule_validation.csv     each rule at each positive (edge) and negative (near-miss) instance
  checks/rule_gate.csv           each rule's gate result
  fixtures/                      regime and rule evaluations at fixed dates, for the engine's tests
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv

  python weathervane-macro-conditioning/code/build_macro.py
"""
import csv, hashlib, json, os, sys
from fractions import Fraction

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from macro_rules import economy_of, evaluate_rule, in_scope, regime, state_date  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
RT = "oecd-ecb-real-time-macro"
INPUTS = {}
START = {"us": pd.Timestamp("1960-03-15"), "uk": pd.Timestamp("1999-03-01"), "ea": pd.Timestamp("2001-01-03")}
# Staleness caps in days from the observation date. The UK and euro-area caps are longer because the
# OECD edition dates are conservative: a UK unemployment reading is about 150 days old when its
# edition counts, and a quarter's GDP about 185 days from the quarter's start.
CAPS = {"us": dict(monthly=100, quarterly=200, weekly=21, daily=10),
        "uk": dict(monthly=190, quarterly=300, daily=10),
        "ea": dict(monthly=190, quarterly=300, daily=10, monthly_market=70)}
STATE_COLS = ["unrate", "sahm", "payems_3m_change", "indpro_yoy", "cpi_yoy", "gdp_qoq_saar", "claims_4wk_change_z",
              "curve", "curve_min_18m", "policy_rate_change_24m"]


def _hash(rel):
    INPUTS[rel] = hashlib.sha256(open(os.path.join(ROOT, rel), "rb").read()).hexdigest()
    return os.path.join(ROOT, rel)


# ── vintage sources: each yields (vintage date, series indexed by observation period start) ───────
def _period(p):
    return pd.Period(p, freq="Q" if "Q" in p else "M").start_time


def alfred(series_id):
    d = pd.read_csv(_hash(f"fred-alfred-macro-series/alfred/{series_id}_vintages.csv"), dtype=str)
    d["value"] = pd.to_numeric(d["value"], errors="coerce")
    d = d.dropna(subset=["value"])
    rs, re_ = d.realtime_start.to_numpy(), d.realtime_end.to_numpy()
    obs, val = pd.to_datetime(d.observation_date).to_numpy(), d.value.to_numpy(float)
    for v in sorted(set(rs)):
        m = (rs <= v) & (re_ >= v)
        yield pd.Timestamp(v), pd.Series(val[m], index=obs[m])


def oecd(name):
    d = pd.read_csv(_hash(f"{RT}/oecd/{name}.csv"), dtype=str)
    eds = pd.read_csv(_hash(f"{RT}/oecd/editions.csv"), dtype=str)
    eds = sorted(eds[eds.series == name].edition)
    ef, el = d.edition_first.to_numpy(), d.edition_last.to_numpy()
    obs = np.array([_period(p) for p in d.observation_date], dtype="datetime64[ns]")
    val = pd.to_numeric(d.value).to_numpy(float)
    for e in eds:
        m = (ef <= e) & (el >= e)
        yield pd.Timestamp(f"{e[:4]}-{e[4:]}-01") + pd.DateOffset(months=1), pd.Series(val[m], index=obs[m])


def ecb(key):
    d = pd.read_csv(_hash(f"{RT}/ecb/{key}.csv"), dtype=str, keep_default_na=False)
    vf = pd.to_datetime(d.valid_from.str[:10]).to_numpy()
    vt = pd.to_datetime(d.valid_to.replace("", "2999-12-31").str[:10]).to_numpy()
    obs = np.array([_period(p) for p in d.observation_date], dtype="datetime64[ns]")
    val = pd.to_numeric(d.value).to_numpy(float)
    for v in sorted(set(vf) | set(vt[vt < np.datetime64("2999-01-01")])):
        m = (vf <= v) & (vt > v)
        yield pd.Timestamp(v), pd.Series(val[m], index=obs[m])


def vintage_indicator(sources, fn):
    """fn(series as a vintage held it) at every vintage date of every source. With several sources, the
    value at each date comes from the source whose latest vintage by then reaches the most recent
    observation; on a tie, the source with the more recent vintage, then the later one in the list. So a
    source that has stopped updating a series, or stopped publishing it, does not displace a current
    one. A frame indexed by vintage date: value, obs."""
    per = []
    for k, src in enumerate(sources):
        rows = []
        for v, s in src:
            if not len(s):
                continue
            s = s.sort_index()
            s = s[~s.index.duplicated(keep="last")]
            value, last = fn(s)
            rows.append((v, value, last))
        if rows:
            f = pd.DataFrame(rows, columns=["vintage", "value", "obs"]).drop_duplicates("vintage", keep="last")
            per.append(f.set_index("vintage"))
    if len(per) == 1:
        return per[0]
    dates = sorted(set().union(*[f.index for f in per]))
    best = []
    for d in dates:
        cands = []
        for k, f in enumerate(per):
            pos = f.index.searchsorted(d, side="right") - 1
            if pos >= 0:
                cands.append((f["obs"].iloc[pos], f.index[pos], k, f["value"].iloc[pos]))
        o, _, _, val = max(cands)
        best.append((d, val, o))
    return pd.DataFrame(best, columns=["vintage", "value", "obs"]).set_index("vintage")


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


def obs_frame(s):
    return pd.DataFrame({"value": s.to_numpy(float), "obs": s.index}, index=s.index)


def fred_series(sid):
    d = pd.read_csv(_hash(f"fred-alfred-macro-series/fred/{sid}.csv"))
    d[sid] = pd.to_numeric(d[sid], errors="coerce")
    d = d.dropna()
    return pd.Series(d[sid].to_numpy(float), index=pd.to_datetime(d.observation_date))


def boe_series(sid):
    d = pd.read_csv(_hash(f"bank-of-england-database-rates-and-fx/{sid}.csv"))
    d[sid] = pd.to_numeric(d[sid], errors="coerce")
    d = d.dropna()
    return pd.Series(d[sid].to_numpy(float), index=pd.to_datetime(d.DATE, format="%d %b %Y")).sort_index()


def ecb_market(key):
    d = pd.read_csv(_hash(f"ecb-data-portal-euro-area-rates/{key}.csv"))
    d = d.dropna(subset=["OBS_VALUE"])
    idx = [_period(p) if len(p) == 7 else pd.Timestamp(p) for p in d.TIME_PERIOD]
    return pd.Series(d.OBS_VALUE.to_numpy(float), index=pd.DatetimeIndex(idx)).sort_index()


def change_over(s, months):
    return s - s.reindex(s.index - pd.DateOffset(months=months), method="ffill").to_numpy()


# ── panels ─────────────────────────────────────────────────────────────────
def build_us():
    c = CAPS["us"]
    vint = dict(unrate=(alfred("UNRATE"), _last, c["monthly"]), sahm=(alfred("UNRATE"), _sahm, c["monthly"]),
                payems_3m_change=(alfred("PAYEMS"), _change(3), c["monthly"]),
                indpro_yoy=(alfred("INDPRO"), _change(12, pct=True), c["monthly"]),
                cpi_yoy=(alfred("CPIAUCSL"), _change(12, pct=True), c["monthly"]),
                gdp_qoq_saar=(alfred("GDPC1"), _change(1, annualise=4), c["quarterly"]))
    frames = {k: (vintage_indicator([src], fn), cap) for k, (src, fn, cap) in vint.items()}
    icsa = fred_series("ICSA")
    ma4 = icsa.rolling(4).mean()
    chg = ma4 - ma4.shift(4)
    z = chg / chg.rolling(1040, min_periods=260).std()
    t10 = fred_series("T10Y3M")
    t10min = t10.rolling("548D").min()
    dff = fred_series("DFF")
    dff24 = change_over(dff, 24)
    last = max([f.index.max() for f, _ in frames.values()] + [icsa.index.max() + pd.Timedelta(days=5),
               t10.index.max() + pd.Timedelta(days=1), dff.index.max() + pd.Timedelta(days=1)])
    days = pd.bdate_range(START["us"], last)
    P = pd.DataFrame(index=days)
    for col, (f, cap) in frames.items():
        P[col] = on_days(days, f, cap)
    P["claims_4wk_ma"] = on_days(days, obs_frame(ma4.dropna()), c["weekly"], lag_days=5)
    P["claims_4wk_change_z"] = on_days(days, obs_frame(z.dropna()), c["weekly"], lag_days=5)
    P["t10y3m"] = on_days(days, obs_frame(t10), c["daily"], lag_days=1)
    P["t10y3m_min_18m"] = on_days(days, obs_frame(t10min), c["daily"], lag_days=1)
    P["fedfunds_change_24m"] = on_days(days, obs_frame(dff24.dropna()), c["daily"], lag_days=1)
    # Names shared with the other economies' panels, for rules that run in all three.
    P["curve"], P["curve_min_18m"], P["policy_rate_change_24m"] = P.t10y3m, P.t10y3m_min_18m, P.fedfunds_change_24m
    rec = fred_series("USREC")
    P["recession_expost"] = rec.reindex(days, method="ffill").to_numpy()
    P["usrec_expost"] = P["recession_expost"]
    return P


def build_uk():
    c = CAPS["uk"]
    src = lambda m: oecd(f"GBR_{m}")  # noqa: E731
    vint = dict(unrate=(src("UNEMP__T_M"), _last, c["monthly"]), sahm=(src("UNEMP__T_M"), _sahm, c["monthly"]),
                indpro_yoy=(src("PRVM_BTE_M"), _change(12, pct=True), c["monthly"]),
                cpi_yoy=(src("CP__Z_M"), _change(12, pct=True), c["monthly"]),
                gdp_qoq_saar=(src("B1GQ_Q__T_Q"), _change(1, annualise=4), c["quarterly"]))
    frames = {k: (vintage_indicator([s], fn), cap) for k, (s, fn, cap) in vint.items()}
    bank = boe_series("IUDBEDR")
    gilt = boe_series("IUDMNPY")
    curve = (gilt - bank.reindex(gilt.index, method="ffill")).dropna()
    curve_min = curve.rolling("548D").min()
    bank24 = change_over(bank, 24).dropna()
    # The panel ends on the date of the last daily rate, not on the date an OECD edition is assumed to
    # count from, which can lie after the download.
    days = pd.bdate_range(START["uk"], gilt.index.max())
    P = pd.DataFrame(index=days)
    for col, (f, cap) in frames.items():
        P[col] = on_days(days, f, cap)
    P["curve"] = on_days(days, obs_frame(curve), c["daily"], lag_days=1)
    P["curve_min_18m"] = on_days(days, obs_frame(curve_min), c["daily"], lag_days=1)
    P["policy_rate_change_24m"] = on_days(days, obs_frame(bank24), c["daily"], lag_days=1)
    # Ex post: quarters in runs of two or more falls in real GDP in the latest OECD edition.
    latest = list(oecd("GBR_B1GQ_Q__T_Q"))[-1][1].sort_index()
    fall = latest.pct_change() < 0
    run = fall & (fall.shift(1, fill_value=False) | fall.shift(-1, fill_value=False))
    q = pd.Series(run.astype(int).to_numpy(), index=latest.index)
    P["recession_expost"] = q.reindex(days, method="ffill").to_numpy()
    return P


def build_ea(cfg):
    c = CAPS["ea"]
    sources = dict(UNEMP=("M.S0.S.L_UNETO.F", "UNEMP__T_M"), PRVM=("M.S0.W.I_INDTO.X", "PRVM_BTE_M"),
                   CP=("M.S0.N.P_C_OV.X", "CP__Z_M"), GDP=("Q.S0.S.G_GDPM_TO_C.E", "B1GQ_Q__T_Q"))

    def src(m):
        e, o = sources[m]
        return [ecb(e), oecd(f"EA19_{o}"), oecd(f"EA20_{o}")]

    vint = dict(unrate=("UNEMP", _last, c["monthly"]), sahm=("UNEMP", _sahm, c["monthly"]),
                indpro_yoy=("PRVM", _change(12, pct=True), c["monthly"]),
                cpi_yoy=("CP", _change(12, pct=True), c["monthly"]),
                gdp_qoq_saar=("GDP", _change(1, annualise=4), c["quarterly"]))
    frames = {k: (vintage_indicator(src(m), fn), cap) for k, (m, fn, cap) in vint.items()}
    y10 = ecb_market("FM.M.U2.EUR.4F.BB.U2_10Y.YLD")
    m3 = ecb_market("FM.M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA")
    curve = (y10 - m3).dropna()
    curve_min = curve.rolling(18, min_periods=18).min().dropna()
    dfr = ecb_market("FM.D.U2.EUR.4F.KR.DFR.LEV")
    dfr24 = change_over(dfr, 24).dropna()

    def next_month(s):
        """A monthly average is known from the first day of the next month."""
        return pd.DataFrame({"value": s.to_numpy(float), "obs": s.index}, index=s.index + pd.DateOffset(months=1))

    days = pd.bdate_range(START["ea"], dfr.index.max())
    P = pd.DataFrame(index=days)
    for col, (f, cap) in frames.items():
        P[col] = on_days(days, f, cap)
    P["curve"] = on_days(days, next_month(curve), c["monthly_market"])
    P["curve_min_18m"] = on_days(days, next_month(curve_min), c["monthly_market"])
    P["policy_rate_change_24m"] = on_days(days, obs_frame(dfr24), c["daily"], lag_days=1)
    rec = pd.Series(0, index=days)
    for r in cfg["economies"]["ea"]["recessions"]:
        a = pd.Period(r["peak"], "Q").end_time.normalize() + pd.Timedelta(days=1)
        b = pd.Period(r["trough"], "Q").end_time.normalize()
        rec.loc[a:b] = 1
    P["recession_expost"] = rec.to_numpy()
    return P


def finish(P, path, activity):
    """Write a panel at six significant figures, read it back, tag the regime from the values as written,
    and return the panel as written."""
    P.index.name = "date"
    P.to_csv(path, date_format="%Y-%m-%d", float_format="%.6g", lineterminator="\n")
    P = pd.read_csv(path, parse_dates=["date"], index_col="date")
    P.insert(len(P.columns) - (2 if "usrec_expost" in P.columns else 1), "regime_realtime",
             [regime(s, a) for s, a in zip(P.sahm, P[activity])])
    P.to_csv(path, date_format="%Y-%m-%d", float_format="%.6g", lineterminator="\n")
    return pd.read_csv(path, parse_dates=["date"], index_col="date")


# ── checks ─────────────────────────────────────────────────────────────────
def dated_recessions(P):
    r = P.recession_expost.fillna(0).astype(int)
    starts = r.index[(r == 1) & (r.shift(1, fill_value=0) == 0)]
    ends = r.index[(r == 0) & (r.shift(1, fill_value=0) == 1)]
    return [(s, next((e for e in ends if e > s), None)) for s in starts if s > P.index[0]]


def recession_detection(P, economy):
    tag = P.regime_realtime == "recessionary"
    onset = tag & ~tag.shift(1, fill_value=False)
    rows = []
    for s, e in dated_recessions(P):
        # The first onset of the tag from six months before the recession's first day to its end. A tag
        # carried over from the previous recession is not an onset.
        sub = onset.loc[s - pd.DateOffset(months=6):(e or P.index[-1])]
        hit = sub.index[sub.to_numpy()]
        first = hit[0] if len(hit) else None
        rows.append(dict(economy=economy, recession_start=s.date().isoformat(),
                         recession_end=None if e is None else e.date().isoformat(),
                         first_realtime_tag=None if first is None else first.date().isoformat(),
                         days_after_start=None if first is None else int((first - s).days)))
    return rows


def confusion(P, economy):
    k = P[(P.regime_realtime != "unknown") & P.recession_expost.notna()]
    rt, ex = (k.regime_realtime == "recessionary"), k.recession_expost.astype(int) == 1
    after = pd.Series(False, index=P.index)
    for _, e in dated_recessions(P):
        if e is not None:
            after.loc[e:e + pd.DateOffset(months=24)] = True
    return dict(economy=economy, tp=int((rt & ex).sum()), fp=int((rt & ~ex).sum()), fn=int((~rt & ex).sum()),
                tn=int((~rt & ~ex).sum()), fp_after_trough=int((rt & ~ex & after.reindex(k.index)).sum()))


def main():
    cfg = yaml.safe_load(open(_hash("weathervane-macro-conditioning/economies.yaml")))
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "fixtures"), exist_ok=True)
    built = dict(us=build_us(), uk=build_uk(), ea=build_ea(cfg))
    panels = {e: finish(P, os.path.join(HERE, cfg["economies"][e]["panel"]), cfg["economies"][e]["activity"])
              for e, P in built.items()}

    conf = pd.DataFrame([confusion(P, e) for e, P in panels.items()])
    conf.to_csv(os.path.join(HERE, "checks", "regime_vs_dating.csv"), index=False, lineterminator="\n")
    det = pd.DataFrame([r for e, P in panels.items() for r in recession_detection(P, e)])
    det.to_csv(os.path.join(HERE, "checks", "recession_detection.csv"), index=False, lineterminator="\n")

    # State just before each corpus event, in its economy.
    ev = pd.read_csv(_hash("weathervane-event-corpus/events.csv"))
    rows = []
    for r in ev.itertuples():
        e = economy_of(cfg, r.region)
        P = panels[e]
        sd = state_date(P, r.event_date, before=True)
        row = dict(event_id=r.event_id, event_date=r.event_date, region=r.region, economy=e,
                   state_date=None if sd is None else sd.date().isoformat())
        for c in STATE_COLS + ["regime_realtime", "recession_expost"]:
            v = None if sd is None or c not in P.columns else P.at[sd, c]
            row[c] = None if v is None or (not isinstance(v, str) and pd.isna(v)) else (v if isinstance(v, str) else float(v))
        if sd is None:
            row["regime_realtime"] = "unknown"
        rows.append(row)
    states = pd.DataFrame(rows)
    states.to_csv(os.path.join(HERE, "event_macro_state.csv"), index=False, lineterminator="\n")
    dates = dict(zip(ev.event_id, ev.event_date))
    region = dict(zip(ev.event_id, ev.region))

    # Rules.
    rcfg = yaml.safe_load(open(_hash("weathervane-macro-conditioning/cascade_rules.yaml")))
    st = states.set_index("event_id")
    recon = [dict(event_id=c["event_id"], economy=st.at[c["event_id"], "economy"], expected=c["expected_regime"],
                  realtime=st.at[c["event_id"], "regime_realtime"]) for c in rcfg["reconciliation"]]
    for r in recon:
        r["ok"] = r["realtime"] == r["expected"]
    recon_ok = all(r["ok"] for r in recon) and {r["economy"] for r in recon} >= set(panels)

    edges = pd.read_csv(_hash("weathervane-event-corpus/edges.csv")).to_dict("records")
    nm = pd.read_csv(_hash("weathervane-event-corpus/near_misses.csv")).drop_duplicates("near_miss_id").to_dict("records")
    val_rows, gate_rows = [], []
    g = rcfg["gate"]
    for rule in rcfg["rules"]:
        econ = set(rule.get("economies", list(panels)))
        # An instance is a source event in an economy: an edge counts in the economy of the event it leads
        # to, a near-miss (which leads nowhere) in its source event's. Edges or near-misses that share a
        # source event and an economy count once.
        inst = {}
        for e in edges:
            x = economy_of(cfg, region[e["target_event_id"]])
            if in_scope(rule, e) and x in econ:
                inst.setdefault(("positive", e["source_event_id"], x), []).append(e["edge_id"])
        if "mechanism_type" in rule.get("scope", {}):
            for n in nm:
                x = economy_of(cfg, region[n["source_event_id"]])
                if n["mechanism_type"] == rule["scope"]["mechanism_type"] and x in econ:
                    inst.setdefault(("negative", n["source_event_id"], x), []).append(n["near_miss_id"])
        for (kind, eid, x), ids in inst.items():
            res = evaluate_rule(panels[x], rule, dates[eid], before=True)
            val_rows.append(dict(rule_id=rule["rule_id"], instance=kind, instance_id=";".join(ids), event_id=eid,
                                 economy=x, event_date=dates[eid], state_date=res["state_date"], value=res["value"],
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
                              economies=";".join(sorted(econ)),
                              positives=len(pos), positives_fired=sum(v["fired"] for v in pos),
                              negatives=len(neg), negatives_fired=sum(v["fired"] for v in neg),
                              hit_rate=None if hit is None else round(hit, 4),
                              false_alarm_rate=None if fa is None else round(fa, 4),
                              passes_gate=not reasons, reasons="; ".join(reasons)))
    pd.DataFrame(val_rows).to_csv(os.path.join(HERE, "checks", "rule_validation.csv"), index=False, lineterminator="\n")
    gate = pd.DataFrame(gate_rows)
    gate.to_csv(os.path.join(HERE, "checks", "rule_gate.csv"), index=False, lineterminator="\n")

    # Fixtures for the engine: the regime and every rule in every economy at fixed dates (the
    # reconciliation and validation instances, and every seventh month-end), at the date and just before.
    fx_dates = sorted({v["event_date"] for v in val_rows} | {dates[c["event_id"]] for c in rcfg["reconciliation"]}
                      | {d.date().isoformat() for d in pd.date_range("1975-01-31", "2026-11-30", freq="7ME")})
    fx = []
    for x, P in panels.items():
        for d in fx_dates:
            for before in (True, False):
                sd = state_date(P, d, before=before)
                reg = "unknown" if sd is None else P.at[sd, "regime_realtime"]
                for rule in rcfg["rules"]:
                    res = evaluate_rule(P, rule, d, before=before)
                    fx.append(dict(economy=x, date=d, before=before, regime=reg,
                                   **{k: res[k] for k in ("rule_id", "state_date", "value", "fired")}))
    pd.DataFrame(fx).to_csv(os.path.join(HERE, "fixtures", "rule_evaluations.csv"), index=False, lineterminator="\n")

    bad = gate[(gate.status == "validated") & ~gate.passes_gate]
    write_summary(cfg, panels, conf, det, states, recon, gate)
    write_meta()
    if not recon_ok:
        sys.exit("regime reconciliation failed: " + json.dumps(recon, default=str))
    if len(bad):
        sys.exit("rules marked validated fail the gate: " + ", ".join(bad.rule_id))


def write_summary(cfg, panels, conf, det, states, recon, gate):
    L = ["# Real-time macro conditioning: build summary", ""]
    for e, P in panels.items():
        L.append(f"- {cfg['economies'][e]['name']}: {len(P)} business days, {P.index[0].date()} to {P.index[-1].date()}.")
    L += ["", "## Regime tags against recession dating", "",
          "Days on which both the real-time tag and the dating are known. Dating: " +
          "; ".join(f"{cfg['economies'][e]['name']}, {' '.join(cfg['economies'][e]['recession_dating'].split())}" for e in panels) + ".", "",
          "| Economy | Recession days tagged | Expansion days tagged | Agreement | Expansion tags within 24 months of a trough |",
          "|---|---|---|---|---|"]
    for r in conf.itertuples():
        n = r.tp + r.fp + r.fn + r.tn
        L.append(f"| {cfg['economies'][r.economy]['name']} | {r.tp} of {r.tp + r.fn} ({100 * r.tp / max(r.tp + r.fn, 1):.1f}%) | "
                 f"{r.fp} of {r.fp + r.tn} ({100 * r.fp / max(r.fp + r.tn, 1):.1f}%) | {100 * (r.tp + r.tn) / max(n, 1):.1f}% | "
                 f"{r.fp_after_trough} of {r.fp} ({100 * r.fp_after_trough / max(r.fp, 1):.0f}%) |")
    L += ["", "Days from each dated recession's first day to the first real-time recessionary tag (negative: before it):", "",
          "| Economy | Recession start | End | First real-time tag | Days after start |", "|---|---|---|---|---|"]
    for r in det.itertuples():
        L.append(f"| {cfg['economies'][r.economy]['name']} | {r.recession_start} | {r.recession_end or 'open'} | "
                 f"{r.first_realtime_tag or 'none'} | {'' if pd.isna(r.days_after_start) else int(r.days_after_start)} |")
    L += ["", "## Corpus events", "", "| Economy | Events | Recessionary | Non-recessionary | Unknown |", "|---|---|---|---|---|"]
    for e in panels:
        k = states[states.economy == e].regime_realtime.value_counts()
        L.append(f"| {cfg['economies'][e]['name']} | {int(k.sum())} | {int(k.get('recessionary', 0))} | "
                 f"{int(k.get('non_recessionary', 0))} | {int(k.get('unknown', 0))} |")
    L += ["", "Unknown: before the economy's real-time panel starts, or data missing.", "",
          "Reconciliation (addendum B.3 ingestion gate):", "", "| Event | Economy | Expected | Real-time | OK |", "|---|---|---|---|---|"]
    for r in recon:
        L.append(f"| {r['event_id']} | {r['economy']} | {r['expected']} | {r['realtime']} | {'yes' if r['ok'] else 'no'} |")
    L += ["", "## Cascade-detection rules", "",
          "| Rule | Indicator | Economies | Status | Positives fired | Negatives fired | Passes gate | Why not |",
          "|---|---|---|---|---|---|---|---|"]
    for r in gate.itertuples():
        L.append(f"| {r.rule_id} | {r.indicator} | {r.economies.replace(';', ', ')} | {r.status} | {r.positives_fired} of {r.positives} | "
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
