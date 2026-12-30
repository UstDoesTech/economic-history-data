#!/usr/bin/env python3
"""Build event impact durations for the persistence advisory (uplift H).

For each corpus event, two measures of how long its effects keep building:

  market        the event's primary factor (the hindcast's rule, weathervane-hindcast/hindcast.yaml),
                followed daily for up to 24 months from the close before the anchor session. The
                adverse direction is the sign of the first month's move. Reported: the month in which
                the cumulative adverse move peaks, the size of the peak in trailing-volatility units,
                and the month by which half of the peak has been recovered.
  real economy  US industrial production (log deviation from its trend over the five years before
                the event) and the US unemployment rate (change from the month before the event),
                followed monthly for up to 36 months. Reported: the month of the deepest shortfall
                and of the highest unemployment, and whether either is material.

A measure that is still building at the end of its span is censored: its duration is at least the
span. Category tables give the median duration with censored values counted at the span, so a
median that reaches the span is a lower bound.

Outputs (in this folder):
  event_durations.csv     one row per event
  real_paths.csv          per event and month 0 to 36: industrial production shortfall and unemployment change
  category_durations.csv  per group (scenario category, shock type, window profile): n, medians, quartiles,
                          censored and immaterial shares
  checks/window_profile.csv  durations of events marked long against standard
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv
  python weathervane-persistence/code/build_persistence.py
"""
import csv, glob, hashlib, json, os

import numpy as np
import pandas as pd
import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
PANEL = os.path.join(ROOT, "weathervane-factor-panel")
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
INPUTS = {}


def track(p):
    INPUTS[os.path.relpath(p, ROOT)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return p


def daily_changes():
    fs = sorted(glob.glob(os.path.join(PANEL, "daily", "changes_*.csv")))
    return pd.concat([pd.read_csv(track(f), index_col=0, parse_dates=True) for f in fs]).sort_index()


def primary_for(e, hcfg, available):
    rule = hcfg["primary_by_shock_type"][e.shock_type.split(";")[0]]
    if isinstance(rule, dict):
        rule = rule.get(e.region, rule["default"])
    eq = hcfg["equity_by_region"]
    for c in [eq.get(e.region, eq["default"]) if c == "equity" else c for c in rule]:
        if c in available:
            return c
    return None


def retention(moves_e, p, cfg):
    """Adverse-signed retention of the primary's first-month move at 3, 12 and 24 months (corpus windows)."""
    ch = moves_e[moves_e.factor_id == p].set_index("window").change
    if "1m" not in ch or not np.isfinite(ch["1m"]) or ch["1m"] == 0:
        return None
    out = dict(primary=p, direction=int(np.sign(ch["1m"])), change_1m=float(ch["1m"]))
    for w in ("3m", "12m", "24m"):
        out[f"change_{w}"] = float(ch[w]) if w in ch else np.nan
        out[f"retention_{w}"] = float(ch[w] / ch["1m"]) if w in ch else np.nan
    return out


def real_path(month0, macro, cfg):
    tm, mm = cfg["trend_months"], cfg["max_months"]
    ip = np.log(macro.INDPRO)
    pre = ip.loc[:month0].dropna().iloc[-tm:]
    if len(pre) < tm:
        return None
    t = np.arange(len(pre))
    b, a = np.polyfit(t, pre.to_numpy(), 1)
    fut = ip.loc[month0:].iloc[:mm + 1]
    trend = a + b * (len(pre) - 1 + np.arange(len(fut)))
    gap = fut.to_numpy() - trend
    gap = gap - gap[0]
    ur = macro.UNRATE.loc[month0:].iloc[:mm + 1]
    du = ur.to_numpy() - ur.iloc[0]
    return pd.DataFrame({"month": np.arange(len(fut)), "indpro_gap": gap, "unrate_change": du[:len(fut)]})


def real_points(p, cfg):
    out = {}
    for h in cfg["report_months"]:
        q = p[p.month == h]
        out[f"indpro_gap_{h}m"] = float(q.indpro_gap.iloc[0]) if len(q) else np.nan
        out[f"unrate_change_{h}m"] = float(q.unrate_change.iloc[0]) if len(q) else np.nan
    return out


def all_month_paths(macro, cfg):
    """Real-economy paths from every month that has the full trend history and span: the null."""
    mm = cfg["max_months"]
    starts = macro.index[cfg["trend_months"]:len(macro) - mm]
    ip, ur = [], []
    for m0 in starts:
        p = real_path(m0, macro, cfg)
        if p is not None and len(p) == mm + 1:
            ip.append(p.indpro_gap.to_numpy())
            ur.append(p.unrate_change.to_numpy())
    return pd.DatetimeIndex(starts[:len(ip)]), np.array(ip), np.array(ur)


def category_paths(name, months, starts, IP, UR, cfg, seed):
    """Mean real-economy path of a group's event months against random months (bootstrap null)."""
    pos = starts.get_indexer(pd.DatetimeIndex(sorted(set(months))))
    pos = pos[pos >= 0]
    n = len(pos)
    if n < cfg["min_events"]:
        return None, None
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(starts), (cfg["null_draws"], n))
    rows = []
    res = dict(group=name, event_months=n)
    for lab, M, adverse in (("indpro_gap", IP, -1.0), ("unrate_change", UR, 1.0)):
        ev = M[pos].mean(0)
        null = M[draws].mean(1)
        lo, mid, hi = np.quantile(null, [0.05, 0.5, 0.95], axis=0)
        excess = ev - mid
        sig = (adverse * ev) > (adverse * np.where(adverse > 0, hi, lo))
        for h in range(M.shape[1]):
            rows.append(dict(group=name, series=lab, month=h, event_mean=ev[h], null_median=mid[h], null_lo=lo[h],
                             null_hi=hi[h], excess=excess[h], adverse_significant=bool(sig[h])))
        a = adverse * excess
        res[f"{lab}_peak_excess_month"] = int(np.argmax(a))
        res[f"{lab}_peak_excess"] = float(excess[int(np.argmax(a))])
        res[f"{lab}_last_significant_month"] = int(np.nonzero(sig)[0].max()) if sig.any() else 0
        res[f"{lab}_significant_months"] = int(sig.sum())
    res["persistence_month"] = max(res["indpro_gap_last_significant_month"], res["unrate_change_last_significant_month"])
    return res, rows


def summarise_market(df, groups):
    rows = []
    for gname, ids in groups:
        g = df[df.event_id.isin(ids) & df.change_1m.notna()]
        r = dict(group=gname, events=int(df.event_id.isin(ids).sum()), market_n=len(g))
        for w in ("3m", "12m", "24m"):
            x = g[f"retention_{w}"].dropna()
            r[f"retention_{w}_median"] = x.median() if len(x) else np.nan
            r[f"reversed_{w}_share"] = float((x < 0.5).mean()) if len(x) else np.nan
            r[f"compounded_{w}_share"] = float((x > 1.5).mean()) if len(x) else np.nan
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    cfg = yaml.safe_load(open(track(os.path.join(HERE, "persistence.yaml"))))
    hcfg = yaml.safe_load(open(track(os.path.join(ROOT, "weathervane-hindcast", "hindcast.yaml"))))
    tcfg = yaml.safe_load(open(track(os.path.join(ROOT, "weathervane-tail-asymmetry", "groups.yaml"))))
    events = pd.read_csv(track(os.path.join(CORPUS, "events.csv"))).sort_values(["anchor_session", "event_id"])
    moves = pd.read_csv(track(os.path.join(CORPUS, "observed", "daily_moves.csv")))
    macro = pd.read_csv(track(os.path.join(PANEL, "conditioning", "monthly.csv")), index_col=0, parse_dates=True)
    macro = macro[["INDPRO", "UNRATE"]].dropna()
    mv_by = {k: g for k, g in moves.groupby("event_id")}

    rows, paths, month0s = [], [], {}
    for _, e in events.iterrows():
        anchor = pd.Timestamp(e.anchor_session)
        rec = dict(event_id=e.event_id, anchor_session=e.anchor_session, region=e.region, shock_type=e.shock_type,
                   window_profile=e.window_profile, us_relevant=e.region in cfg["us_relevant_regions"])
        g = mv_by.get(e.event_id)
        if g is not None:
            p = primary_for(e, hcfg, set(g[g.window == "1m"].factor_id))
            if p is not None:
                r = retention(g, p, cfg)
                if r:
                    rec.update(r)
        month0 = (anchor.to_period("M") - 1).to_timestamp()   # the month before the event
        rec["month0"] = month0.strftime("%Y-%m")
        if month0 >= macro.index[0]:
            rp = real_path(month0, macro, cfg)
            if rp is not None and len(rp) > 1:
                rec.update(real_points(rp, cfg))
                rp.insert(0, "event_id", e.event_id)
                paths.append(rp)
                if rec["us_relevant"]:
                    month0s[e.event_id] = month0
        rows.append(rec)
    df = pd.DataFrame(rows)
    cols = ["event_id", "anchor_session", "month0", "region", "shock_type", "window_profile", "us_relevant", "primary",
            "direction", "change_1m", "change_3m", "change_12m", "change_24m", "retention_3m", "retention_12m",
            "retention_24m"] + [f"{s_}_{h}m" for h in cfg["report_months"] for s_ in ("indpro_gap", "unrate_change")]
    df = df.reindex(columns=cols)
    df.to_csv(os.path.join(HERE, "event_durations.csv"), index=False, float_format="%.5f", lineterminator="\n")
    pd.concat(paths).to_csv(os.path.join(HERE, "real_paths.csv"), index=False, float_format="%.5f", lineterminator="\n")

    cats = events.categories.fillna("").str.split(";")
    groups = [("all", list(events.event_id)),
              ("risk_off", list(events.event_id[events.market_direction == "risk_off"]))]
    groups += [(f"category:{n}", list(events.event_id[cats.apply(lambda c: bool(set(c) & set(s_["corpus_categories"])))]))
               for n, s_ in tcfg["scenario_categories"].items()]
    st = events.shock_type.str.split(";")
    groups += [(f"shock_type:{t}", list(events.event_id[st.apply(lambda s_: t in s_)]))
               for t in sorted({x for s_ in st for x in s_})]
    groups += [(f"window_profile:{w}", list(events.event_id[events.window_profile == w]))
               for w in sorted(events.window_profile.unique())]

    market = summarise_market(df, groups)
    starts, IP, UR = all_month_paths(macro, cfg)
    real, prows = [], []
    for gname, ids in groups:
        months = [month0s[i] for i in ids if i in month0s]
        res, pr = category_paths(gname, months, starts, IP, UR, cfg, seed=stable_seed(gname))
        if res:
            real.append(res)
            prows += pr
    real = pd.DataFrame(real)
    cat = market.merge(real, on="group", how="left")
    cat.to_csv(os.path.join(HERE, "category_durations.csv"), index=False, float_format="%.5f", lineterminator="\n")
    pd.DataFrame(prows).to_csv(os.path.join(HERE, "category_paths.csv"), index=False, float_format="%.5f",
                               lineterminator="\n")
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    cat[cat.group.str.startswith("window_profile:")].to_csv(os.path.join(HERE, "checks", "window_profile.csv"),
                                                            index=False, float_format="%.5f", lineterminator="\n")
    write_summary(cat, cfg, len(starts))
    finish()
    print(f"{len(df)} events; retention for {df.change_1m.notna().sum()}; real-economy paths for {len(month0s)} US-relevant "
          f"events against {len(starts)} random months")


def stable_seed(*parts):
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")


def f2(v):
    return "" if pd.isna(v) else f"{v:.2f}"


def fi(v):
    return "" if pd.isna(v) else f"{int(v)}"


def write_summary(cat, cfg, nnull):
    L = ["# Persistence: current build", "",
         "Generated by `code/build_persistence.py`. The README explains the measures.", "",
         "## Market retention", "",
         "Retention is the primary factor's move over the window divided by its first-month move (1 = the first month's "
         "move is kept, below 0.5 = mostly reversed, above 1.5 = compounded).", "",
         "| group | events | retention 3m | 12m | 24m | reversed by 24m | compounded by 24m |", "|---|---|---|---|---|---|---|"]
    for r in cat.itertuples():
        L.append(f"| {r.group} | {r.market_n} | {f2(r.retention_3m_median)} | {f2(r.retention_12m_median)} | "
                 f"{f2(r.retention_24m_median)} | {f2(r.reversed_24m_share)} | {f2(r.compounded_24m_share)} |")
    L += ["", "## Real economy against random months", "",
          f"Mean path of US industrial production (against its pre-event trend) and the US unemployment rate after the "
          f"group's event months, against the same number of months drawn at random from {nnull} ({cfg['null_draws']} draws). "
          "Significant: beyond the null's 90% band in the adverse direction. Persistence month: the last significant month "
          f"(0 if none), within {cfg['max_months']} months.", "",
          "| group | event months | IP peak excess (month) | IP last significant | unemployment peak excess (month) | "
          "unemployment last significant | persistence month |", "|---|---|---|---|---|---|---|"]
    for r in cat.dropna(subset=["event_months"]).itertuples():
        L.append(f"| {r.group} | {fi(r.event_months)} | {100 * r.indpro_gap_peak_excess:+.1f}% ({fi(r.indpro_gap_peak_excess_month)}) | "
                 f"{fi(r.indpro_gap_last_significant_month)} | {r.unrate_change_peak_excess:+.2f}pp "
                 f"({fi(r.unrate_change_peak_excess_month)}) | {fi(r.unrate_change_last_significant_month)} | "
                 f"{fi(r.persistence_month)} |")
    L.append("")
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(L))


def finish():
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-persistence/code/build_persistence.py", pandas=pd.__version__,
                       numpy=np.__version__, inputs=dict(sorted(INPUTS.items()))), fh, indent=1, sort_keys=True)
        fh.write("\n")
    rows = []
    for dp, _, fs in os.walk(HERE):
        if os.path.relpath(dp, HERE).split(os.sep)[0] in ("code", "fixtures"):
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
