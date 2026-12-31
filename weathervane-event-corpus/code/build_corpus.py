#!/usr/bin/env python3
"""Build the Weathervane event corpus from its editorial files and the factor panel.

Reads events.yaml, edges.yaml, near_misses.yaml, adaptation.yaml, taxonomy.yaml and references.yaml
in this folder, validates them, and computes from weathervane-factor-panel:

  events.csv                    one row per event, with anchor date and computed data coverage
  observed/daily_moves.csv      each event x daily factor x window: start and end levels, change, z
  observed/sector_moves.csv     each event x US industry x window
  observed/monthly_moves.csv    each event x monthly factor x window (long history, back to 1871)
  context.csv                   financial conditions, uncertainty and recession state at each event
  edges.csv                     edges with lag_days computed from the two events' dates
  near_misses.csv               each near-miss check measured, and whether it materialised
  composition.csv               counts by region, shock type, decade and mechanism
  edge_candidates.csv           pairs of events within 400 days sharing a region or shock type, and whether linked
  checks/anchor_check.csv       the day around each anchor with the largest cross-factor move
  checks/direction_check.csv    editorial market_direction against the measured moves
  SUMMARY.md (current counts, check results and composition, generated on every build)
  BUILD_INFO.json, MANIFEST.csv

Stops with an error if an editorial file fails validation. Needs pandas, numpy and pyyaml.
  python weathervane-event-corpus/code/build_corpus.py
"""
import csv, glob, hashlib, json, math, os, sys
import numpy as np
import pandas as pd
import yaml

import build_elections

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
PANEL = os.path.join(ROOT, "weathervane-factor-panel")
INPUTS = {}

DAILY_WINDOWS = [("d1", None), ("d5", 5), ("1m", 21), ("3m", 63), ("12m", 252), ("24m", 504)]
MONTHLY_WINDOWS = [("1mo", 0), ("3mo", 2), ("12mo", 11), ("24mo", 23)]
TRAIL_DAILY, MIN_TRAIL_DAILY = 252, 120
TRAIL_MONTHLY, MIN_TRAIL_MONTHLY = 36, 24
MAX_GAP = 10          # business days allowed between a factor's last observation and the anchor
Z_MATERIAL = 2.0      # near-miss threshold
CANDIDATE_MAX_DAYS = 400   # edge candidates: events at most this far apart that share a region or shock type
CORE = ["EQ_US", "EQ_EUROPE", "RATE_US_10Y", "CR_US_BAA_10Y", "FX_USD_BROAD", "CM_BRENT", "VOL_US_EQUITY"]
GROUPS = {
    "equity": ["EQ_US", "EQ_DEVELOPED", "EQ_EUROPE"],
    "rates": ["RATE_US_10Y", "RATE_US_3M", "RATE_UK_10Y"],
    "credit": ["CR_US_BAA_10Y", "CR_US_HY_OAS", "CR_US_IG_OAS"],
    "fx": ["FX_GBPUSD", "FX_USD_BROAD", "FX_EURUSD"],
    "commodities": ["CM_BRENT", "CM_WTI", "CM_HENRY_HUB"],
    "volatility": ["VOL_US_EQUITY", "VOL_OIL"],
}


def path(rel, base=ROOT):
    p = os.path.join(base, rel)
    r = os.path.relpath(p, ROOT)
    if r not in INPUTS:
        INPUTS[r] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return p


def load_yaml(name):
    with open(path(name, HERE)) as fh:
        return yaml.safe_load(fh)


def read_frames(pattern):
    files = sorted(glob.glob(os.path.join(PANEL, pattern)))
    if not files:
        sys.exit(f"no panel files match {pattern}: build weathervane-factor-panel first")
    return pd.concat([pd.read_csv(path(os.path.relpath(f, ROOT)), index_col=0, parse_dates=True) for f in files]).sort_index()


# ───────────────────────────── validation ─────────────────────────────

def validate(tax, refs, events, edges, nms, adapt, daily_ids, industries):
    err = []

    def chk(cond, msg):
        if not cond:
            err.append(msg)

    def vocab(field, value, where):
        chk(value in tax[field], f"{where}: {field} '{value}' is not in taxonomy.yaml")

    ids = [e.get("event_id") for e in events]
    chk(len(ids) == len(set(ids)), "events.yaml: duplicate event_id")
    for e in events:
        w = e.get("event_id", "?")
        for k in ("event_id", "title", "event_date", "region", "categories", "shock_type",
                  "market_direction", "description", "curation_status"):
            chk(k in e and e[k] not in (None, "", []), f"{w}: missing {k}")
        try:
            pd.Timestamp(str(e.get("event_date")))
        except Exception:
            err.append(f"{w}: bad event_date {e.get('event_date')}")
        vocab("region", e.get("region"), w)
        vocab("market_direction", e.get("market_direction"), w)
        vocab("window_profile", e.get("window_profile", "standard"), w)
        vocab("curation_status", e.get("curation_status"), w)
        for c in e.get("categories") or []:
            vocab("categories", c, w)
        st = e.get("shock_type") or []
        chk(len(st) <= 2, f"{w}: more than two shock types")
        el = e.get("election")
        if el is not None:
            for k in ("country", "vote_type", "wikidata", "incumbent_outcome", "poll_surprise"):
                chk(k in el and el[k] not in (None, ""), f"{w}: election block missing {k}")
            vocab("vote_type", el.get("vote_type"), w)
            vocab("election_round", el.get("round", "single"), w)
            vocab("incumbent_outcome", el.get("incumbent_outcome"), w)
            vocab("poll_surprise", {True: "yes", False: "no"}.get(el.get("poll_surprise"), el.get("poll_surprise")), w)
            chk("election" in (e.get("categories") or []), f"{w}: election block without the election category")
        for s in st:
            vocab("shock_type", s, w)
        for r in e.get("references") or []:
            chk(r in refs, f"{w}: reference '{r}' not in references.yaml")
    known = set(ids)
    dates = {e["event_id"]: pd.Timestamp(str(e["event_date"])) for e in events if "event_date" in e}

    eids = [x.get("edge_id") for x in edges]
    chk(len(eids) == len(set(eids)), "edges.yaml: duplicate edge_id")
    for x in edges:
        w = x.get("edge_id", "?")
        for k in ("source_event_id", "target_event_id"):
            chk(x.get(k) in known, f"{w}: {k} '{x.get(k)}' is not an event")
        vocab("mechanism_type", x.get("mechanism_type"), w)
        vocab("evidence_strength", x.get("evidence_strength"), w)
        vocab("policy_response_tag", x.get("policy_response_tag"), w)
        cm = x.get("conditional_magnitude") or {}
        vocab("magnitude_basis", cm.get("basis"), w)
        chk(cm.get("basis") != "narrative" or cm.get("value") is None, f"{w}: narrative magnitude must have value null")
        ra = x.get("regime_adjustment")
        chk(isinstance(ra, dict) and isinstance(ra.get("applicable"), bool) and "notes" in ra,
            f"{w}: regime_adjustment needs applicable (true/false) and notes")
        for r in x.get("source_refs") or []:
            chk(r in refs, f"{w}: source_ref '{r}' not in references.yaml")
        s, t = dates.get(x.get("source_event_id")), dates.get(x.get("target_event_id"))
        chk(s is None or t is None or s <= t, f"{w}: target event is before source event")

    nids = [x.get("near_miss_id") for x in nms]
    chk(len(nids) == len(set(nids)), "near_misses.yaml: duplicate near_miss_id")
    for x in nms:
        w = x.get("near_miss_id", "?")
        chk(x.get("source_event_id") in known, f"{w}: source_event_id '{x.get('source_event_id')}' is not an event")
        vocab("mechanism_type", x.get("mechanism_type"), w)
        vocab("policy_response_tag", x.get("policy_response_tag"), w)
        chk(len(x.get("checks") or []) > 0, f"{w}: no checks")
        for c in x.get("checks") or []:
            f = c.get("factor", "")
            ok = f in daily_ids or (f.startswith("IND_") and f[4:] in industries)
            chk(ok, f"{w}: check factor '{f}' is not a daily factor or IND_<industry>")
            vocab("check_window", c.get("window"), w)
            chk(c.get("adverse") in ("up", "down"), f"{w}: check adverse must be up or down")
        for r in x.get("source_refs") or []:
            chk(r in refs, f"{w}: source_ref '{r}' not in references.yaml")

    for a in adapt:
        w = a.get("adaptation_id", "?")
        chk(a.get("event_id") in known, f"{w}: event_id '{a.get('event_id')}' is not an event")
        vocab("evidence_type", a.get("evidence_type"), w)
        vocab("curation_status", a.get("curation_status"), w)
        for r in a.get("references") or []:
            chk(r in refs, f"{w}: reference '{r}' not in references.yaml")

    if err:
        print("Validation failed:")
        for m in err:
            print("  -", m)
        sys.exit(1)


# ───────────────────────────── window arithmetic ─────────────────────────────

def chg(a, b, conv):
    if a is None or b is None or not (np.isfinite(a) and np.isfinite(b)):
        return np.nan
    if conv == "log":
        return math.log(b) - math.log(a) if a > 0 and b > 0 else np.nan
    return b - a


def trailing_sd(c, before, n, nmin):
    x = c[c.index < before].dropna().iloc[-n:]
    return float(x.std(ddof=1)) if len(x) >= nmin else np.nan


def daily_windows(cal, E, s, conv, c, levels=True):
    """Yield window rows for one factor series s (levels, or returns if levels=False)."""
    s = s.dropna()
    pos = cal.searchsorted(E)
    if pos >= len(cal):
        return []
    before = s[s.index < E]
    if before.empty:
        return []
    bd = before.index[-1]
    if pos - cal.searchsorted(bd) > MAX_GAP:
        return []
    base = float(before.iloc[-1])
    sd = trailing_sd(c, E, TRAIL_DAILY, MIN_TRAIL_DAILY)
    rows = []

    def row(win, start_d, end_d, a, b, n):
        if levels:
            ch = chg(a, b, conv)
        else:
            ch = b
        z = ch / (sd * math.sqrt(n)) if (np.isfinite(ch) and sd and np.isfinite(sd) and n > 0) else np.nan
        rows.append(dict(window=win, start_date=start_d.date(), end_date=end_d.date(),
                         start_level=a if levels else np.nan, end_level=b if levels else np.nan,
                         change=ch, n_obs=n, trailing_sd=sd, z=z))

    after = s[s.index > bd]
    # pre-event: five business days before the anchor's previous day
    if pos - 6 >= 0:
        pre = s[s.index <= cal[pos - 6]]
        if not pre.empty and cal.searchsorted(pre.index[-1]) >= pos - 6 - MAX_GAP:
            seg = s[(s.index > pre.index[-1]) & (s.index <= bd)]
            if levels:
                row("pre5", pre.index[-1], bd, float(pre.iloc[-1]), base, len(seg))
            else:
                row("pre5", pre.index[-1], bd, np.nan, float(seg.sum()), len(seg))
    for win, n in DAILY_WINDOWS:
        if win == "d1":
            if after.empty or cal.searchsorted(after.index[0]) > pos + MAX_GAP - 1:
                continue
            seg = after.iloc[:1]
        else:
            if pos + n - 1 >= len(cal):
                continue
            seg = after[after.index <= cal[pos + n - 1]]
            if seg.empty:
                continue
        if levels:
            row(win, bd, seg.index[-1], base, float(seg.iloc[-1]), len(seg))
        else:
            row(win, bd, seg.index[-1], np.nan, float(seg.sum()), len(seg))
    return rows


def md_table(df, floatfmt="{:.2f}"):
    def cell(v):
        if isinstance(v, float):
            return "" if np.isnan(v) else floatfmt.format(v)
        return str(v)
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    rule = "|" + "|".join("---" for _ in df.columns) + "|"
    return "\n".join([head, rule] + ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)])


def election_summary(EL):
    imp = EL.observed_impact.value_counts().rename_axis("observed_impact").reset_index(name="votes")
    by = EL.pivot_table(index="country", columns="observed_impact", values="election_id", aggfunc="count",
                        fill_value=0).reset_index()
    by.columns.name = None
    by.insert(1, "votes", EL.groupby("country").size().values)
    top = EL[EL.observed_impact == "significant"].copy()
    top["max_abs_z"] = top[["max_abs_z_d1", "max_abs_z_d5"]].max(axis=1)
    top = top.sort_values("max_abs_z", ascending=False)[
        ["election_id", "title", "vote_type", "round", "market_date", "observed_direction", "max_abs_z",
         "curated_event_id"]]
    return [
        "## Elections", "",
        f"{len(EL)} national votes in {EL.country.nunique()} countries, {EL.vote_date.min()} to {EL.vote_date.max()} "
        f"(`elections/elections.csv`). Impact is the largest |z| of the country's factors over one or five "
        "sessions from the market date: significant from 3, notable from 2.", "",
        md_table(imp), "", md_table(by), "",
        "Votes with a significant impact (curated_event_id is blank where the vote has no curated event):", "",
        md_table(top) if len(top) else "None.", "",
    ]


def write_summary(path, EV, DC, AC, NM, CO, n_edges, n_nms, n_adapt, EL=None):
    title = dict(zip(EV.event_id, EV.title))
    verdicts = DC.verdict.value_counts().rename_axis("verdict").reset_index(name="events")
    odd = DC[DC.verdict.isin(["disagree", "weak"])][["event_id", "market_direction", "risk_off_score_d1",
                                                      "risk_off_score_d5", "verdict"]].copy()
    odd.insert(1, "title", odd.event_id.map(title))
    rev = AC[AC.review][["event_id", "anchor_session", "max_session", "offset_sessions", "factors_on_max"]].copy()
    rev.insert(1, "title", rev.event_id.map(title))
    nm = NM.groupby(["near_miss_id", "source_event_id"]).near_miss_status.first().reset_index()
    cov = EV.data_coverage.str.split(":").str[0].value_counts().rename_axis("data_coverage").reset_index(name="events")
    comp = CO[["dimension", "value", "events"]].dropna(subset=["events"]).copy()
    comp["events"] = comp["events"].astype(int)
    parts = [
        "# Event corpus: current build", "",
        "Generated by `code/build_corpus.py` on every build. The README explains the method; this file gives the figures.", "",
        f"{len(EV)} events, {n_edges} edges, {n_nms} near-misses, {n_adapt} adaptation entries.", "",
        "## Data coverage", "", md_table(cov), "",
        "## Direction check", "", md_table(verdicts), "",
        "Events that disagree or are weak (each should have an explanation in its notes):", "",
        md_table(odd) if len(odd) else "None.", "",
        "## Anchor check: events flagged for review", "",
        md_table(rev) if len(rev) else "None.", "",
        "## Near-misses", "", md_table(nm), "",
        "## Composition", "", md_table(comp), "",
    ] + (election_summary(EL) if EL is not None else [])
    with open(path, "w") as fh:
        fh.write("\n".join(parts))


def main():
    tax = load_yaml("taxonomy.yaml")
    refs = load_yaml("references.yaml")["references"]
    events = load_yaml("events.yaml")["events"]
    edges = load_yaml("edges.yaml")["edges"]
    nms = load_yaml("near_misses.yaml")["near_misses"]
    adapt = load_yaml("adaptation.yaml")["adaptation"]

    cat = pd.read_csv(path("weathervane-factor-panel/catalogue.csv"))
    conv = {(r.factor_id, r.frequency): ("log" if r.change == "log change" else "pp") for r in cat.itertuples()}
    lv = read_frames("daily/levels_*.csv")
    ch = read_frames("daily/changes_*.csv")
    ind = read_frames("daily/us_industry12_*.csv")
    ml = pd.read_csv(path("weathervane-factor-panel/monthly/levels.csv"), index_col=0, parse_dates=True)
    mc = pd.read_csv(path("weathervane-factor-panel/monthly/changes.csv"), index_col=0, parse_dates=True)
    wk = pd.read_csv(path("weathervane-factor-panel/conditioning/weekly.csv"), index_col=0, parse_dates=True)
    cd = pd.read_csv(path("weathervane-factor-panel/conditioning/daily.csv"), index_col=0, parse_dates=True)
    cm = pd.read_csv(path("weathervane-factor-panel/conditioning/monthly.csv"), index_col=0, parse_dates=True)

    validate(tax, refs, events, edges, nms, adapt, set(lv.columns), set(ind.columns))

    cal = lv.index.union(ind.index)
    for e in events:
        e["_date"] = pd.Timestamp(str(e["event_date"]))
    events.sort(key=lambda e: (e["_date"], e["event_id"]))

    # ── daily, sector and monthly windows
    drows, srows, mrows = [], [], []
    for e in events:
        E = e["_date"]
        for f in lv.columns:
            for r in daily_windows(cal, E, lv[f], conv[(f, "daily")], ch[f]):
                drows.append(dict(event_id=e["event_id"], factor_id=f, **r))
        for f in ind.columns:
            for r in daily_windows(cal, E, ind[f], None, ind[f], levels=False):
                srows.append(dict(event_id=e["event_id"], industry=f, **r))
        M = E.to_period("M").to_timestamp()
        B = M - pd.DateOffset(months=1)
        for f in ml.columns:
            s = ml[f].dropna()
            if B not in s.index:
                continue
            sd = trailing_sd(mc[f], M, TRAIL_MONTHLY, MIN_TRAIL_MONTHLY)
            win_list = [("pre3mo", -3)] + MONTHLY_WINDOWS
            for win, k in win_list:
                if win == "pre3mo":
                    a_d, b_d, n = B + pd.DateOffset(months=k), B, 3
                else:
                    a_d, b_d, n = B, M + pd.DateOffset(months=k), k + 1
                if a_d not in s.index or b_d not in s.index:
                    continue
                a, b = float(s[a_d]), float(s[b_d])
                c = chg(a, b, conv[(f, "monthly")])
                z = c / (sd * math.sqrt(n)) if np.isfinite(c) and np.isfinite(sd) and sd > 0 else np.nan
                mrows.append(dict(event_id=e["event_id"], factor_id=f, window=win, start_month=a_d.strftime("%Y-%m"),
                                  end_month=b_d.strftime("%Y-%m"), start_level=a, end_level=b, change=c,
                                  n_months=n, trailing_sd=sd, z=z))
    D = pd.DataFrame(drows)
    S = pd.DataFrame(srows)
    Mo = pd.DataFrame(mrows)

    def get(eid, f, win, col="z"):
        x = D[(D.event_id == eid) & (D.factor_id == f) & (D.window == win)]
        return float(x[col].iloc[0]) if len(x) else np.nan

    # ── events.csv with computed coverage
    erows = []
    for e in events:
        eid, E = e["event_id"], e["_date"]
        pos = cal.searchsorted(E)
        have = set(D[(D.event_id == eid) & (D.window == "d5")].factor_id)
        covered = [g for g, fs in GROUPS.items() if have & set(fs)]
        missing = [g for g in GROUPS if g not in covered]
        if not covered:
            cov = "monthly_only" if len(Mo[Mo.event_id == eid]) else "none"
        else:
            cov = "daily_all_groups" if not missing else "daily_partial"
        erows.append(dict(event_id=eid, title=e["title"], event_date=E.date(),
                          anchor_session=cal[pos].date() if pos < len(cal) else "",
                          region=e["region"], categories=";".join(e["categories"]),
                          shock_type=";".join(e["shock_type"]), market_direction=e["market_direction"],
                          window_profile=e.get("window_profile", "standard"), data_coverage=cov,
                          daily_groups_missing=";".join(missing) if covered else "",
                          daily_factors_d5=len(have), references=";".join(e.get("references") or []),
                          sources_n=len(e.get("sources") or []), curation_status=e["curation_status"]))
    EV = pd.DataFrame(erows)

    # ── context
    def last_before(s, t):
        s = s.dropna()
        s = s[s.index < t]
        return (float(s.iloc[-1]), s.index[-1].date()) if len(s) else (np.nan, "")

    def pctile(s, t):
        s = s.dropna()
        on = s[(s.index >= t) & (s.index <= t + pd.Timedelta(days=4))]
        if on.empty:
            return np.nan, np.nan
        v = float(on.iloc[0])
        hist = s[(s.index < t) & (s.index >= t - pd.Timedelta(days=365))]
        return v, (float((hist < v).mean()) if len(hist) >= 200 else np.nan)

    crows = []
    for e in events:
        E = e["_date"]
        M = E.to_period("M").to_timestamp()
        B = M - pd.DateOffset(months=1)
        nf, nfd = last_before(wk["NFCI"], E)
        st, _ = last_before(wk["STLFSI4"], E)
        of, _ = last_before(cd["OFR_FSI"], E)
        g, gp = pctile(cd["GPRD"], E)
        u, up = pctile(cd["EPU_US_DAILY"], E)
        ebp = cm["EBP"].dropna()
        e0 = float(ebp[B]) if B in ebp.index else np.nan
        M2 = M + pd.DateOffset(months=2)
        e2 = float(ebp[M2]) if M2 in ebp.index else np.nan
        rec = cm["USREC"].dropna()
        crows.append(dict(event_id=e["event_id"], event_date=E.date(), nfci=nf, nfci_week=nfd, stlfsi4=st,
                          ofr_fsi=of, gprd_on_anchor=g, gprd_pctile_prior_year=gp, epu_us_on_anchor=u,
                          epu_us_pctile_prior_year=up, ebp_prior_month=e0, ebp_change_3mo=e2 - e0 if np.isfinite(e0) and np.isfinite(e2) else np.nan,
                          gz_spread_prior_month=float(cm["GZ_SPREAD"].dropna().get(B, np.nan)),
                          us_recession=float(rec[M]) if M in rec.index else np.nan))
    CX = pd.DataFrame(crows)

    # ── anchor check: largest cross-factor move within three sessions of the anchor
    arows = []
    for e in events:
        E = e["_date"]
        pos = cal.searchsorted(E)
        if pos >= len(cal):
            continue
        sds = {f: trailing_sd(ch[f], E, TRAIL_DAILY, MIN_TRAIL_DAILY) for f in CORE}
        best, anchor_i, scores = None, np.nan, []
        for k in range(-3, 4):
            if not 0 <= pos + k < len(cal):
                continue
            t = cal[pos + k]
            zs = [ch.at[t, f] / sds[f] for f in CORE if np.isfinite(sds[f]) and pd.notna(ch.at[t, f]) and sds[f] > 0] \
                if t in ch.index else []
            if not zs:
                continue
            inten = float(np.sqrt(np.mean(np.square(zs))))
            scores.append((t, inten, len(zs)))
            if k == 0:
                anchor_i = inten
        if not scores:
            continue
        t_max, i_max, n_max = max(scores, key=lambda r: r[1])
        review = (t_max != cal[pos]) and i_max >= 2.0 and (not np.isfinite(anchor_i) or i_max > 1.5 * anchor_i)
        arows.append(dict(event_id=e["event_id"], anchor_session=cal[pos].date(), anchor_intensity=anchor_i,
                          max_session=t_max.date(), max_intensity=i_max, factors_on_max=n_max,
                          offset_sessions=int(cal.searchsorted(t_max) - pos), review=review))
    AC = pd.DataFrame(arows)

    # ── direction check (five sessions)
    def score_for(eid, eq, win):
        parts = {}
        if eq and np.isfinite(get(eid, eq, win)):
            parts[eq] = -get(eid, eq, win)
        for f in ("VOL_US_EQUITY", "CR_US_BAA_10Y"):
            if np.isfinite(get(eid, f, win)):
                parts[f] = get(eid, f, win)
        if not parts:
            return np.nan, np.nan
        return float(np.mean(list(parts.values()))), float(max(abs(v) for v in parts.values()))

    def judge(md, score, mx):
        if not np.isfinite(score):
            return "insufficient_data"
        if md == "risk_off":
            return "agree" if score > 0.5 else ("disagree" if score < -0.5 else "weak")
        if md == "risk_on":
            return "agree" if score < -0.5 else ("disagree" if score > 0.5 else "weak")
        if md == "negligible":
            return "agree" if mx < 2 else "disagree"
        return "not_tested"

    drows2 = []
    for e in events:
        eid, md = e["event_id"], e["market_direction"]
        order = ("EQ_EUROPE", "EQ_DEVELOPED", "EQ_US") if e["region"] in ("europe", "uk") else ("EQ_US", "EQ_DEVELOPED", "EQ_EUROPE")
        eq = next((f for f in order if np.isfinite(get(eid, f, "d5"))), None)
        s5, m5 = score_for(eid, eq, "d5")
        s1, m1 = score_for(eid, eq, "d1")
        v5, v1 = judge(md, s5, m5), judge(md, s1, m1)
        verdict = "agree_first_session_only" if (v5 in ("disagree", "weak") and v1 == "agree") else v5
        sec = S[(S.event_id == eid) & (S.window == "d5")]["z"].dropna()
        drows2.append(dict(event_id=eid, region=e["region"], market_direction=md, equity_factor=eq or "",
                           equity_z_d1=get(eid, eq, "d1") if eq else np.nan,
                           equity_z_d5=get(eid, eq, "d5") if eq else np.nan,
                           vol_z_d5=get(eid, "VOL_US_EQUITY", "d5"), credit_z_d5=get(eid, "CR_US_BAA_10Y", "d5"),
                           risk_off_score_d1=s1, risk_off_score_d5=s5, max_abs_z_d5=m5,
                           industry_z_dispersion_d5=float(sec.std(ddof=1)) if len(sec) > 2 else np.nan,
                           verdict=verdict))
    DC = pd.DataFrame(drows2)

    # ── edges
    dmap = {e["event_id"]: e for e in events}
    xrows = []
    for x in edges:
        s, t = dmap[x["source_event_id"]], dmap[x["target_event_id"]]
        ra = x["regime_adjustment"]
        xrows.append(dict(edge_id=x["edge_id"], source_event_id=s["event_id"], target_event_id=t["event_id"],
                          source_date=s["_date"].date(), target_date=t["_date"].date(),
                          lag_days=int((t["_date"] - s["_date"]).days), mechanism_type=x["mechanism_type"],
                          evidence_strength=x["evidence_strength"], magnitude_basis=x["conditional_magnitude"]["basis"],
                          magnitude_value=x["conditional_magnitude"]["value"],
                          policy_response_tag=x["policy_response_tag"], source_region=s["region"],
                          target_region=t["region"], regime_adjustment_applicable=ra["applicable"],
                          regime_adjustment_reviewed=bool(str(ra.get("notes") or "").strip()),
                          source_refs=";".join(x.get("source_refs") or [])))
    XE = pd.DataFrame(xrows)

    # ── edge candidates: pairs of events close in time that share a region or a shock type, so that
    # related events can be checked for a link (an edge exists, or the pair is left unlinked)
    linked = {(x["source_event_id"], x["target_event_id"]) for x in edges}
    ce = sorted((e for e in events if e.get("market_direction") != "negligible"), key=lambda e: e["_date"])
    crows = []
    for i, a in enumerate(ce):
        ta = set(str(a["shock_type"]).split(";"))
        for b in ce[i + 1:]:
            lag = int((b["_date"] - a["_date"]).days)
            if lag > CANDIDATE_MAX_DAYS:
                break
            shared = sorted(ta & set(str(b["shock_type"]).split(";")))
            same_region = a["region"] == b["region"]
            if not (shared or same_region):
                continue
            crows.append(dict(source_event_id=a["event_id"], target_event_id=b["event_id"], lag_days=lag,
                              same_region=same_region, shared_shock_types=";".join(shared),
                              linked=(a["event_id"], b["event_id"]) in linked))
    EC = pd.DataFrame(crows)

    # ── near-misses
    nrows = []
    for x in nms:
        eid = x["source_event_id"]
        flags = []
        for c in x["checks"]:
            f, win, adv = c["factor"], c["window"], c["adverse"]
            if f.startswith("IND_"):
                q = S[(S.event_id == eid) & (S.industry == f[4:]) & (S.window == win)]
            else:
                q = D[(D.event_id == eid) & (D.factor_id == f) & (D.window == win)]
            if len(q):
                cval, z = float(q["change"].iloc[0]), float(q["z"].iloc[0])
                az = z if adv == "up" else -z
                mat = bool(np.isfinite(az) and az > Z_MATERIAL)
            else:
                cval = z = az = np.nan
                mat = None
            flags.append(mat)
            nrows.append(dict(near_miss_id=x["near_miss_id"], source_event_id=eid, mechanism_type=x["mechanism_type"],
                              policy_response_tag=x["policy_response_tag"], factor=f, window=win, adverse=adv,
                              change=cval, z=z, adverse_z=az,
                              materialised="" if mat is None else ("yes" if mat else "no")))
        measured = [m for m in flags if m is not None]
        for r in nrows:
            if r["near_miss_id"] == x["near_miss_id"]:
                r["near_miss_status"] = ("review: a check materialised" if any(measured)
                                         else ("confirmed by data" if measured else "not measurable"))
    NM = pd.DataFrame(nrows)

    # ── composition (addendum C.4)
    comp = []
    for col, vals in [("region", [e["region"] for e in events]),
                      ("shock_type", [s for e in events for s in e["shock_type"]]),
                      ("decade", [f"{e['_date'].year // 10 * 10}s" for e in events]),
                      ("market_direction", [e["market_direction"] for e in events])]:
        for k, n in pd.Series(vals).value_counts().sort_index().items():
            comp.append(dict(dimension=col, value=k, events=int(n), edges=np.nan, near_misses=np.nan))
    em = pd.Series([x["mechanism_type"] for x in edges]).value_counts()
    nmm = pd.Series([x["mechanism_type"] for x in nms]).value_counts()
    for k in sorted(tax["mechanism_type"]):
        comp.append(dict(dimension="mechanism_type", value=k, events=np.nan,
                         edges=int(em.get(k, 0)), near_misses=int(nmm.get(k, 0))))
    reg_e = pd.Series([dmap[x["source_event_id"]]["region"] for x in edges]).value_counts()
    reg_n = pd.Series([dmap[x["source_event_id"]]["region"] for x in nms]).value_counts()
    for k in sorted(tax["region"]):
        comp.append(dict(dimension="edge_source_region", value=k, events=np.nan,
                         edges=int(reg_e.get(k, 0)), near_misses=int(reg_n.get(k, 0))))
    CO = pd.DataFrame(comp)

    # ── write
    os.makedirs(os.path.join(HERE, "observed"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    w = dict(index=False, float_format="%.6g", lineterminator="\n")
    EV.to_csv(os.path.join(HERE, "events.csv"), **w)
    D.sort_values(["event_id", "factor_id", "window"]).to_csv(os.path.join(HERE, "observed/daily_moves.csv"), **w)
    S.drop(columns=["start_level", "end_level"]).sort_values(["event_id", "industry", "window"]).to_csv(
        os.path.join(HERE, "observed/sector_moves.csv"), **w)
    Mo.sort_values(["event_id", "factor_id", "window"]).to_csv(os.path.join(HERE, "observed/monthly_moves.csv"), **w)
    CX.to_csv(os.path.join(HERE, "context.csv"), **w)
    XE.to_csv(os.path.join(HERE, "edges.csv"), **w)
    EC.to_csv(os.path.join(HERE, "edge_candidates.csv"), **w)
    NM.to_csv(os.path.join(HERE, "near_misses.csv"), **w)
    CO.to_csv(os.path.join(HERE, "composition.csv"), **w)
    AC.to_csv(os.path.join(HERE, "checks/anchor_check.csv"), **w)
    DC.to_csv(os.path.join(HERE, "checks/direction_check.csv"), **w)

    build_elections.TRACK = lambda rel: path(rel)
    EL = build_elections.build(events)
    write_summary(os.path.join(HERE, "SUMMARY.md"), EV, DC, AC, NM, CO, len(edges), len(nms), len(adapt), EL)

    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-event-corpus/code/build_corpus.py", pandas=pd.__version__,
                       numpy=np.__version__, pyyaml=yaml.__version__, inputs=dict(sorted(INPUTS.items()))), fh, indent=1)
        fh.write("\n")
    files = []
    for dp, _, fs in os.walk(HERE):
        for f in fs:
            rel = os.path.relpath(os.path.join(dp, f), HERE)
            if rel.startswith("code") or rel in ("MANIFEST.csv", "README.md"):
                continue
            b = open(os.path.join(dp, f), "rb").read()
            files.append((rel, len(b), hashlib.sha256(b).hexdigest()))
    with open(os.path.join(HERE, "MANIFEST.csv"), "w", newline="") as fh:
        wr = csv.writer(fh, lineterminator="\n")
        wr.writerow(["file", "bytes", "sha256"])
        wr.writerows(sorted(files))

    print(f"events {len(events)}, edges {len(edges)}, near-misses {len(nms)}, adaptation {len(adapt)}; "
          f"daily rows {len(D)}, sector rows {len(S)}, monthly rows {len(Mo)}; "
          f"anchor reviews {int(AC.review.sum())}; direction disagreements {int((DC.verdict == 'disagree').sum())}; "
          f"near-misses flagged {NM[NM.near_miss_status.str.startswith('review')].near_miss_id.nunique()}; "
          f"elections {len(EL)} ({int((EL.observed_impact == 'significant').sum())} significant)")


if __name__ == "__main__":
    main()
