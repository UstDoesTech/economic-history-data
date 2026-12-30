#!/usr/bin/env python3
"""Build tail-asymmetry evidence from the Weathervane event corpus (uplift F).

For each group of corpus events (scenario category, shock type, all), each factor and each
window, takes the events' observed moves in trailing-volatility units (the z column of
weathervane-event-corpus/observed/daily_moves.csv) and measures the downside and upside scales
about the median, with a bootstrap interval for their ratio. This is what derive.py does for the
analogues a spec cites; the table here gives the same measurement for whole categories, so that
the default for each category and factor can be read off and the uplift's premise checked.

Outputs (in this folder):
  evidence.csv          group, factor, window: n, centre, downside and upside scale, ratio and
                        bootstrap interval, implied skew, sample skewness, verdict, derived family
  group_members.csv     the events in each group
  checks/pooled_adverse.csv  per group and window: moves of equity, volatility and credit factors
                        signed so that adverse is positive and pooled, bootstrapped over events
  checks/nfci_skewness.csv   the NFCI's skewness on the current vintage against the published 1.77
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv

Fails if the NFCI check fails (see groups.yaml). Usage:
  python weathervane-tail-asymmetry/code/build_tail_asymmetry.py
"""
import csv, hashlib, json, math, os, sys

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skew_t  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
INPUTS = {}


def track(path):
    INPUTS[os.path.relpath(path, ROOT)] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return path


def groups(cfg, events):
    out = {}
    cats = events.categories.fillna("").str.split(";")
    for name, spec in cfg["scenario_categories"].items():
        m = cats.apply(lambda c: bool(set(c) & set(spec["corpus_categories"])))
        out[("scenario_category", name)] = sorted(events.event_id[m])
    if cfg.get("include_shock_types"):
        st = events.shock_type.fillna("").str.split(";")
        for t in sorted({x for s in st for x in s if x}):
            out[("shock_type", t)] = sorted(events.event_id[st.apply(lambda s: t in s)])
    if cfg.get("include_all"):
        out[("all", "all")] = sorted(events.event_id)
    return out


def adverse_sign(factor, cfg):
    for prefix, d in cfg["adverse_direction"].items():
        if factor.startswith(prefix):
            return 1.0 if d == "up" else -1.0
    return 0.0


def nfci_check(cfg):
    p = track(os.path.join(ROOT, "fred-alfred-macro-series", "fred", "NFCI.csv"))
    s = pd.read_csv(p, index_col=0, parse_dates=True)["NFCI"].dropna()
    q = s.resample("QE").mean()
    rows = []

    def sk(x):
        x = np.asarray(x, dtype=float)
        m, sd = x.mean(), x.std()
        return float(((x - m) ** 3).mean() / sd ** 3)

    c = cfg["nfci_check"]
    for a, b in c["samples"]:
        rows.append(dict(series="NFCI level, quarterly mean", sample=f"{a} to {b}", n=len(q[a:b]),
                         skewness=sk(q[a:b]), published=c["published_skewness"]))
    for a, b in c["samples"][:1]:
        w = s[a:b]
        rows.append(dict(series="NFCI level, weekly", sample=f"{a} to {b}", n=len(w), skewness=sk(w),
                         published=np.nan))
        dq = q[a:b].diff().dropna()
        rows.append(dict(series="NFCI quarterly change", sample=f"{a} to {b}", n=len(dq), skewness=sk(dq),
                         published=np.nan))
        y, x = q[a:b].values[1:], q[a:b].values[:-1]
        X = np.column_stack([np.ones_like(x), x])
        res = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]
        rows.append(dict(series="NFCI quarterly AR(1) innovation", sample=f"{a} to {b}", n=len(res),
                         skewness=sk(res), published=np.nan))
    rows.append(dict(series="NFCI level, weekly", sample=f"{s.index[0].date()} to {s.index[-1].date()}",
                     n=len(s), skewness=sk(s), published=np.nan))
    df = pd.DataFrame(rows)
    ok = bool(df.skewness.iloc[0] >= c["min_skewness"])
    return df, ok


def main():
    cfg = yaml.safe_load(open(track(os.path.join(HERE, "groups.yaml"))))
    events = pd.read_csv(track(os.path.join(CORPUS, "events.csv")))
    moves = pd.read_csv(track(os.path.join(CORPUS, "observed", "daily_moves.csv")))
    moves = moves[moves.window.isin(cfg["windows"]) & np.isfinite(moves.z)]
    G = groups(cfg, events)
    skew_groups = {n for n, s in cfg["scenario_categories"].items() if s["skew_default"]}
    df_skew = cfg["df_for_skew"]
    by = {k: g for k, g in moves.groupby(["factor_id", "window"])}

    rows = []
    for (kind, name), members in G.items():
        mem = set(members)
        for (factor, window), g in sorted(by.items()):
            g = g[g.event_id.isin(mem)].sort_values("event_id")
            if len(g) < 4:
                continue
            ev = skew_t.asymmetry_evidence(g.z.values, seed=skew_t.stable_seed(kind, name, factor, window),
                                           df=df_skew)
            derived = "skew_t" if (kind == "scenario_category" and name in skew_groups and ev["evidenced"]) else "t"
            rows.append(dict(group_kind=kind, group=name, factor_id=factor, window=window, n=ev["n"],
                             center_z=ev["center"], downside_scale_z=ev["downside_scale"],
                             upside_scale_z=ev["upside_scale"], ratio=ev["ratio"], ratio_lo=ev["ratio_lo"],
                             ratio_hi=ev["ratio_hi"], skew=ev["skew"], sample_skewness=ev["sample_skewness"],
                             asymmetry=ev["direction"], derived_family=derived))
    order = {w: i for i, w in enumerate(cfg["windows"])}
    ev_df = pd.DataFrame(rows)
    ev_df["_w"] = ev_df.window.map(order)
    ev_df = ev_df.sort_values(["group_kind", "group", "factor_id", "_w"]).drop(columns="_w")
    ev_df.to_csv(os.path.join(HERE, "evidence.csv"), index=False, float_format="%.4f", lineterminator="\n")

    with open(os.path.join(HERE, "group_members.csv"), "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["group_kind", "group", "event_id"])
        for (kind, name), members in G.items():
            for e in members:
                w.writerow([kind, name, e])

    # pooled adverse check, bootstrapped over events
    moves["sign"] = moves.factor_id.map(lambda f: adverse_sign(f, cfg))
    pm = moves[moves.sign != 0].copy()
    pm["y"] = pm.z * pm.sign
    prow = []
    for (kind, name), members in G.items():
        if kind == "shock_type":
            continue
        for window in cfg["windows"]:
            g = pm[(pm.window == window) & pm.event_id.isin(set(members))]
            if g.event_id.nunique() < 4:
                continue
            ids = sorted(g.event_id.unique())
            per = [g[g.event_id == e].y.values for e in ids]
            y = np.concatenate(per)
            c, d, u, nd, nu = skew_t.split_scales(y)
            rng = np.random.default_rng(skew_t.stable_seed("pooled", kind, name, window))
            logs = []
            for _ in range(skew_t.BOOTSTRAP_DRAWS):
                pick = rng.integers(0, len(ids), len(ids))
                yy = np.concatenate([per[i] for i in pick])
                _, dd, uu, _, _ = skew_t.split_scales(yy)
                logs.append(math.log(uu / dd))
            lo, hi = np.quantile(logs, [0.05, 0.95])
            m, sd = y.mean(), y.std()
            prow.append(dict(group_kind=kind, group=name, window=window, events=len(ids), moves=len(y),
                             adverse_scale_z=u, favourable_scale_z=d, ratio=u / d, ratio_lo=math.exp(lo),
                             ratio_hi=math.exp(hi), sample_skewness=float(((y - m) ** 3).mean() / sd ** 3),
                             verdict="adverse tail longer" if lo > 0 else ("favourable tail longer" if hi < 0
                                                                           else "no difference")))
    pooled = pd.DataFrame(prow)
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    pooled.to_csv(os.path.join(HERE, "checks", "pooled_adverse.csv"), index=False, float_format="%.4f",
                  lineterminator="\n")

    nfci, nfci_ok = nfci_check(cfg)
    nfci.to_csv(os.path.join(HERE, "checks", "nfci_skewness.csv"), index=False, float_format="%.4f",
                lineterminator="\n")

    write_summary(ev_df, pooled, nfci, nfci_ok, G, cfg)
    finish()
    sc = ev_df[ev_df.group_kind == "scenario_category"]
    print(f"{len(ev_df)} evidence rows; skew_t derived for {int((sc.derived_family == 'skew_t').sum())} "
          f"category-factor-window cells; NFCI quarterly skewness {nfci.skewness.iloc[0]:.2f} "
          f"(published {cfg['nfci_check']['published_skewness']}): {'pass' if nfci_ok else 'FAIL'}")
    if not nfci_ok:
        sys.exit(1)


def write_summary(ev, pooled, nfci, nfci_ok, G, cfg):
    L = ["# Tail asymmetry: current build", "",
         "Generated by `code/build_tail_asymmetry.py`. The README explains the method; this file gives the figures.", ""]
    L += ["## NFCI", "", f"Check: **{'pass' if nfci_ok else 'FAIL'}** (quarterly level over the paper's sample "
          f"at least {cfg['nfci_check']['min_skewness']}).", "", "| series | sample | n | skewness | published |",
          "|---|---|---|---|---|"]
    for r in nfci.itertuples():
        L.append(f"| {r.series} | {r.sample} | {r.n} | {r.skewness:.2f} | "
                 f"{'' if pd.isna(r.published) else f'{r.published:.2f}'} |")
    L += ["", "## Pooled adverse moves (equity, volatility, credit; adverse signed positive)", "",
          "| group | window | events | adverse / favourable scale | 90% interval | verdict |", "|---|---|---|---|---|---|"]
    for r in pooled.itertuples():
        L.append(f"| {r.group} | {r.window} | {r.events} | {r.ratio:.2f} | {r.ratio_lo:.2f} to {r.ratio_hi:.2f} | {r.verdict} |")
    L += ["", "## Evidenced asymmetry by scenario category (cells with a verdict, of all cells)", "",
          "| category | events | skew default | cells | upside | downside | none |", "|---|---|---|---|---|---|---|"]
    sc = ev[ev.group_kind == "scenario_category"]
    for name, spec in cfg["scenario_categories"].items():
        g = sc[sc.group == name]
        L.append(f"| {name} | {len(G[('scenario_category', name)])} | {'yes' if spec['skew_default'] else 'no'} | {len(g)} | "
                 f"{int((g.asymmetry == 'upside').sum())} | {int((g.asymmetry == 'downside').sum())} | "
                 f"{int((g.asymmetry == 'none').sum())} |")
    L += ["", "## Selected factors, 1-month window", "",
          "| category | factor | n | downside scale | upside scale | ratio (90% interval) | skew | verdict |",
          "|---|---|---|---|---|---|---|---|"]
    for name in cfg["scenario_categories"]:
        for f in ("EQ_US", "VOL_US_EQUITY", "CR_US_BAA_10Y", "RATE_US_10Y", "CM_BRENT", "FX_USD_BROAD"):
            r = sc[(sc.group == name) & (sc.factor_id == f) & (sc.window == "1m")]
            if len(r):
                r = r.iloc[0]
                L.append(f"| {name} | {f} | {r.n} | {r.downside_scale_z:.2f} | {r.upside_scale_z:.2f} | "
                         f"{r.ratio:.2f} ({r.ratio_lo:.2f} to {r.ratio_hi:.2f}) | {r["skew"]:+.2f} | {r.asymmetry} |")
    L.append("")
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(L))


def finish():
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-tail-asymmetry/code/build_tail_asymmetry.py", pandas=pd.__version__,
                       numpy=np.__version__, bootstrap_draws=skew_t.BOOTSTRAP_DRAWS, evidence_level=skew_t.EVIDENCE_LEVEL,
                       min_evidence_n=skew_t.MIN_EVIDENCE_N, inputs=dict(sorted(INPUTS.items()))),
                  fh, indent=1, sort_keys=True)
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
