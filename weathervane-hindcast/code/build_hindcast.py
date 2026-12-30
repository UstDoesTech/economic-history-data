#!/usr/bin/env python3
"""Hindcast harness for Weathervane's shock propagation (uplift I).

For each corpus event with daily factor moves, and each scored window, the harness builds the
hindcast spec the addendum describes: the primary is the event's realised move in one factor (chosen
by hindcast.yaml from the event's shock type and region), and the secondaries are every other factor
with a realised move. It propagates the primary through a covariance reference, as the engine does,
and scores the predicted secondary moves against the realised ones.

Propagation (methodology paper section 7; worked example section 2.3), with p = 1 primary:
  Sigma = h x daily covariance, h = the primary's number of sessions in the window
  mean                   conditional mean, mu_j = Sigma_jP / Sigma_PP x s_P
  quantile               uplift A as written in v0.5/v0.6 (severity-matched push):
                         mu_j + side_j |T^-1_{nu+1}(tau)| sqrt(alpha Sigma_jj.P) |rho_j|,
                         tau = F(s_P) under a Student-t fitted to h-session moves of the primary,
                         kept within [1 - cap, cap]; alpha = (nu + m) / (nu + 1), m = s_P^2 / Sigma_PP
  adverse_quantile       uplift A as revised in v0.7: mu_j + side_j T^-1_{nu+1}(q) sqrt(alpha Sigma_jj.P)
  band                   mu_j +/- T^-1_{nu+1}((1 + band) / 2) sqrt(alpha Sigma_jj.P)
  zero                   predicts no move (benchmark)
The formulas are in code/propagation.py.

Covariance references, each estimated with the covariance build's own code
(weathervane-covariance-references/code/build_covariances.py):
  point_in_time   re-estimated for each event from daily changes before the event's anchor session,
                  with masks from the corpus events anchored before it: nothing after the event is used
  in_sample       the committed references, estimated on the full history (includes the event itself)
Regimes: full, calm, stress, and the reference for the event's first shock type ("shock_type").

Errors are in units of the factor's unconditional h-session standard deviation (from the committed
full daily reference), so they can be averaged across factors.

Outputs (in this folder):
  scores.csv.gz        one row per event, window, regime, method and secondary factor (point in time)
  events.csv           one row per event, window, regime and method: primary, severity, errors (point in time)
  summary.csv          aggregates by estimation, regime, method, window and event group
  checks/comparisons.csv   the uplift A and E tests on risk-off events, paired by event, with bootstrap intervals
  checks/baseline_diff.csv the current results against the committed baseline on the baseline's events
  checks/gates.csv     the revised uplift A gates (the build fails if one fails)
  checks/calibration_slope.csv, push_scaling.csv, band_scale.csv, case_calibration.csv   uplift A diagnostics
  baseline/summary.csv, baseline/events.csv   the committed baseline (written only with --update-baseline)
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv

Fails if a gate fails or the results on the baseline's events move outside the tolerance in hindcast.yaml.
  python weathervane-hindcast/code/build_hindcast.py [--update-baseline]
"""
import csv, gzip, hashlib, io, json, math, os, sys

import numpy as np
import pandas as pd
import yaml
from scipy import stats

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
COVDIR = os.path.join(ROOT, "weathervane-covariance-references")
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
sys.path.insert(0, os.path.join(COVDIR, "code"))
import build_covariances as bc  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import propagation as pg  # noqa: E402

INPUTS = bc.INPUTS            # the covariance module's tracker records the panel files it reads
BOOT = 2000
SEVERE = 0.45      # a primary is severe when its severity percentile is beyond 5% or 95%


def track(p):
    return bc.track(p)


# ── references ───────────────────────────────────────────────────────────────

def matrix(rows):
    df = pd.DataFrame(rows, columns=["ref", "a", "b", "cov", "corr", "pcorr", "n"])
    return df.pivot(index="a", columns="b", values="cov")


def copula_dfs(cfg):
    """Copula degrees of freedom by regime: estimated per daily reference (references.csv), or a fixed number."""
    if cfg["copula_df"] != "estimated":
        return lambda regime: float(cfg["copula_df"])
    R = pd.read_csv(track(os.path.join(COVDIR, "references.csv")))
    R = R[R.reference_id.str.startswith("daily_")].set_index("reference_id").copula_df.dropna()
    return lambda regime: float(R.get(f"daily_{regime}", R["daily_full"]))


def in_sample_refs():
    C = pd.read_csv(track(os.path.join(COVDIR, "covariances.csv")))
    C = C[C.reference_id.str.startswith("daily_")]
    return {r[len("daily_"):]: g.pivot(index="factor_i", columns="factor_j", values="covariance")
            for r, g in C.groupby("reference_id")}


class PointInTime:
    def __init__(self, daily, events, facs):
        self.daily, self.events, self.facs, self.cache = daily, events, facs, {}

    def refs(self, anchor, types):
        key = (anchor, tuple(types))
        if key in self.cache:
            return self.cache[key]
        d = self.daily.loc[self.daily.index < anchor]
        ev = self.events[pd.to_datetime(self.events.anchor_session) < anchor]
        masks, _ = bc.daily_masks(d.index, ev, types)
        out = {}
        for regime in ["full", "calm", "stress"] + [f"type_{t}" for t in types]:
            m = masks[regime].loc[bc.ESTIMATION_START["daily"]:]
            if int(m.sum()) < bc.MIN_MASK["daily"]:
                continue
            info, rows, _ = bc.estimate("daily", regime, d, masks[regime], self.facs)
            if info["n_factors"] < bc.MIN_SHARE_FACTORS * len(self.facs):
                continue
            out[regime] = matrix(rows)
        self.cache[key] = out
        return out


# ── propagation ──────────────────────────────────────────────────────────────

class Severity:
    def __init__(self, daily):
        self.daily, self.cache = daily, {}

    def tau(self, factor, h, s, cutoff, cap):
        key = (factor, h, cutoff)
        if key not in self.cache:
            x = self.daily[factor].loc[bc.ESTIMATION_START["daily"]:]
            if cutoff is not None:
                x = x.loc[x.index < cutoff]
            x = x.dropna().to_numpy()
            n = len(x) // h
            sums = x[len(x) - n * h:].reshape(n, h).sum(1) if n else np.array([])
            self.cache[key] = stats.t.fit(sums) if n >= 30 else None
        p = self.cache[key]
        if p is None:
            return float("nan")
        return float(np.clip(stats.t.cdf(s, *p), 1 - cap, cap))


# ── main ─────────────────────────────────────────────────────────────────────

def pick_primary(cfg, event, moves, available):
    over = cfg.get("primary_overrides") or {}
    if event.event_id in over:
        cands = [over[event.event_id]["factor"]]
    else:
        rule = cfg["primary_by_shock_type"][event.shock_type.split(";")[0]]
        if isinstance(rule, dict):
            rule = rule.get(event.region, rule["default"])
        eq = cfg["equity_by_region"]
        cands = [eq.get(event.region, eq["default"]) if c == "equity" else c for c in rule]
    for c in cands:
        if c in moves and c in available:
            return c
    return None


def second_primary(cfg, event, p1, moves, available):
    """Second primary for the two-primary hindcast: the primary of the event's second shock type if it
    has one and it differs, else the complement of the first primary's class (hindcast.yaml)."""
    types = event.shock_type.split(";")
    cands = []
    if len(types) > 1:
        e2 = event.copy()
        e2["shock_type"] = types[1]
        c = pick_primary(cfg, e2, moves, available)
        if c is not None:
            cands.append(c)
    eq = cfg["equity_by_region"]
    for prefix, comp in cfg["second_primary_by_class"].items():
        if p1.startswith(prefix):
            cands.append(eq.get(event.region, eq["default"]) if comp == "equity" else comp)
    for c in cands:
        if c != p1 and c in moves and c in available:
            return c
    return None


def groups_for(events):
    tcfg = yaml.safe_load(open(track(os.path.join(ROOT, "weathervane-tail-asymmetry", "groups.yaml"))))
    g = {}
    for _, e in events.iterrows():
        cats = set(str(e.categories).split(";"))
        mem = ["all"] + (["risk_off"] if e.market_direction == "risk_off" else [])
        mem += [f"category:{n}" for n, s in tcfg["scenario_categories"].items() if cats & set(s["corpus_categories"])]
        mem += [f"shock_type:{t}" for t in e.shock_type.split(";")]
        g[e.event_id] = mem
    return g


def summarise(scores, groups, keep=None):
    s = scores if keep is None else scores.merge(keep, on=["event_id", "window"])
    zero = s[s.method == "zero"][["event_id", "window", "estimation", "regime", "factor_id", "abs_err"]]
    zero = zero.rename(columns={"abs_err": "zero_abs_err"})
    s = s.merge(zero, on=["event_id", "window", "estimation", "regime", "factor_id"], how="left")
    rows = []
    for gname in sorted({x for v in groups.values() for x in v}):
        ids = {e for e, v in groups.items() if gname in v}
        g = s[s.event_id.isin(ids)]
        for (est, reg, meth, win), x in g.groupby(["estimation", "regime", "method", "window"], sort=True):
            sig = x[x.signed_ok.notna()]
            rows.append(dict(group=gname, estimation=est, regime=reg, method=meth, window=win,
                             events=x.event_id.nunique(), pairs=len(x), mae_sd=x.abs_err.mean(),
                             rmse_sd=math.sqrt((x.abs_err ** 2).mean()), median_abs_err_sd=x.abs_err.median(),
                             mae_vs_zero=x.abs_err.mean() / x.zero_abs_err.mean(),
                             band_coverage=x.inside.mean() if meth != "zero" else np.nan,
                             sign_hit=sig.signed_ok.mean() if len(sig) and meth != "zero" else np.nan,
                             overshoot_share=x.overshoot.mean() if meth == "quantile" else np.nan,
                             claimed_exceedance=(1 - x.claimed_level).mean() if meth != "zero" else np.nan,
                             exceedance=x.exceeded.mean() if meth != "zero" else np.nan,
                             pinball_sd=x.pinball.mean() if meth != "zero" else np.nan))
    return pd.DataFrame(rows)


def compare(per_event, label, window):
    """per_event: one row per event with columns a and b (each variant's MAE on the factors both scored)."""
    if len(per_event) < 5:
        return None
    d = (per_event.a - per_event.b).to_numpy()
    rng = np.random.default_rng(bc_seed(label, window))
    boots = d[rng.integers(0, len(d), (BOOT, len(d)))].mean(1)
    lo, hi = np.quantile(boots, [0.05, 0.95])
    verdict = "first lower error" if hi < 0 else ("first higher error" if lo > 0 else "no clear difference")
    return dict(comparison=label, window=window, events=len(d), mae_first=per_event.a.mean(),
                mae_second=per_event.b.mean(), difference=d.mean(), ci_lo=lo, ci_hi=hi, verdict=verdict)


def diagnostics(scores, evdf, G, cfg):
    """Evidence for the uplift A revision, on risk-off events with point-in-time references.

    calibration_slope: least-squares slope b of realised on the conditional mean (both in standard
      deviations, no intercept). b = 1: linear propagation is right on average; b > 1: secondaries
      move more than the reference implies; b < 1: less.
    push_scaling: mean absolute error of mean + kappa x (severity-matched push), for kappa from -0.5 to 1.
    band_scale: band coverage with the Mahalanobis scale alpha and with alpha = 1.
    case_calibration: for each case construction, the exceedance rate it claims against the rate
      observed (the realised move beyond the case value, on the side of the conditional mean).
    """
    ro = {k for k, v in G.items() if "risk_off" in v}
    x = scores[(scores.estimation == "point_in_time") & scores.event_id.isin(ro)]
    ev = evdf[(evdf.estimation == "point_in_time") & (evdf.method == "mean")]
    tau = ev.drop_duplicates(["event_id", "window"]).set_index(["event_id", "window"]).severity_tau
    alpha = ev.set_index(["event_id", "window", "regime"]).alpha
    k = ["event_id", "window", "regime", "factor_id"]
    mean = x[x.method == "mean"].set_index(k)
    q = x[x.method == "quantile"].set_index(k).predicted.rename("push_pred")
    j = mean.join(q).reset_index()
    j["sd"] = (j.predicted - j.realised).abs() / j.abs_err
    j = j[np.isfinite(j.sd) & (j.sd > 0)].copy()
    j = j.join(tau, on=["event_id", "window"]).join(alpha, on=["event_id", "window", "regime"])
    j["severity"] = np.where((j.severity_tau - 0.5).abs() >= SEVERE, "severe", "other")
    j["y"], j["x"] = j.realised / j.sd, j.predicted / j.sd
    j["push"] = (j.push_pred - j.predicted) / j.sd
    slope, scal, bands = [], [], []
    for (w, r, sv), d in j.groupby(["window", "regime", "severity"], sort=True):
        slope.append(dict(window=w, regime=r, severity=sv, events=d.event_id.nunique(), pairs=len(d),
                          slope=float((d.x * d.y).sum() / (d.x ** 2).sum()), correlation=float(np.corrcoef(d.x, d.y)[0, 1])))
        for kap in (-0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0):
            scal.append(dict(window=w, regime=r, severity=sv, kappa=kap,
                             mae_sd=float(np.abs(d.x + kap * d.push - d.y).mean())))
        mid, half = (d.band_hi + d.band_lo) / 2, (d.band_hi - d.band_lo) / 2
        for lab, hh in (("with alpha", half), ("alpha = 1", half / np.sqrt(d.alpha))):
            bands.append(dict(window=w, regime=r, severity=sv, band=lab, nominal=cfg["band"],
                              coverage=float(((d.realised >= mid - hh) & (d.realised <= mid + hh)).mean())))
    cal = []
    xs = x[x.method != "zero"].merge(j[["event_id", "window", "severity"]].drop_duplicates(), on=["event_id", "window"])
    for (w, r, meth, sv), d in xs.groupby(["window", "regime", "method", "severity"], sort=True):
        cal.append(dict(window=w, regime=r, method=meth, severity=sv, pairs=len(d),
                        claimed_exceedance=float((1 - d.claimed_level).mean()), exceedance=float(d.exceeded.mean()),
                        pinball_sd=float(d.pinball.mean())))
    out = {"calibration_slope": pd.DataFrame(slope), "push_scaling": pd.DataFrame(scal),
           "band_scale": pd.DataFrame(bands), "case_calibration": pd.DataFrame(cal)}
    for name, df in out.items():
        df.to_csv(os.path.join(HERE, "checks", f"{name}.csv"), index=False, float_format="%.6g", lineterminator="\n")
    return out


def nu_sensitivity(sens, cfg):
    """A1 and A2 at fixed copula degrees of freedom (risk-off events, point in time, full and stress)."""
    d = pd.DataFrame(sens)
    rows = []
    for (w, r, nu), g in d.groupby(["window", "regime", "copula_df"], sort=True):
        sv = g[g.severe]
        rows.append(dict(window=w, regime=r, copula_df=nu, events=g.event_id.nunique(),
                         adverse_exceedance=g.exceeded.sum() / g.pairs.sum(),
                         severe_band_coverage=sv.inside.sum() / sv.pairs.sum() if len(sv) else np.nan))
    return pd.DataFrame(rows)


def slope(x, y):
    return float((x * y).sum() / (x * x).sum())


def two_primary_analysis(two, G, cfg):
    """Single primary against two primaries, and the super-additivity test (addendum v0.6 section 9).

    two_primary_comparisons: paired by event, mean absolute error (sd units) of (a) the first primary
      alone, (b) the two primaries jointly, (c) the sum of the two single-primary predictions (adding
      two specs' shock vectors).
    super_additivity: the slope of realised on the joint conditional mean, for compound events (both
      primaries beyond the 10th/90th percentile of their own history) and for the others; a slope above
      1 on compound events, and above the others', would mean joint shocks do more than the linear
      joint propagation implies. Bootstrap over events.
    """
    t = pd.DataFrame(two, columns=["event_id", "window", "regime", "primary", "second_primary", "tau1", "tau2",
                                   "factor_id", "realised", "mu_first", "mu_second", "mu_joint", "band_lo", "band_hi",
                                   "sd"])
    for c in ("realised", "mu_first", "mu_second", "mu_joint"):
        t[c + "_sd"] = t[c] / t.sd
    t["mu_sum_sd"] = t.mu_first_sd + t.mu_second_sd
    t["compound"] = ((t.tau1 - 0.5).abs() >= cfg["compound_threshold"]) & ((t.tau2 - 0.5).abs() >= cfg["compound_threshold"])
    ro = {k for k, v in G.items() if "risk_off" in v}
    comps, sup = [], []
    for subset, ids in (("all events", set(t.event_id)), ("risk-off", ro)):
        x = t[t.event_id.isin(ids)]
        for (w, r), g in x.groupby(["window", "regime"], sort=True):
            per = g.assign(first=(g.mu_first_sd - g.realised_sd).abs(), joint=(g.mu_joint_sd - g.realised_sd).abs(),
                           summed=(g.mu_sum_sd - g.realised_sd).abs()).groupby("event_id")[["first", "joint", "summed"]].mean()
            for lab, a, b in (("two primaries vs first alone", "joint", "first"),
                              ("sum of single-primary predictions vs two primaries", "summed", "joint")):
                res = compare(per.rename(columns={a: "a", b: "b"})[["a", "b"]], f"two|{subset}|{lab}|{r}", w)
                if res:
                    res["comparison"] = lab
                    comps.append(dict(subset=subset, regime=r, **res))
            cov = ((g.realised >= g.band_lo) & (g.realised <= g.band_hi)).mean()
            ev = sorted(g.event_id.unique())
            comp_ids = sorted(g[g.compound].event_id.unique())
            bc_ = slope(g[g.compound].mu_joint_sd, g[g.compound].realised_sd) if comp_ids else np.nan
            bo = slope(g[~g.compound].mu_joint_sd, g[~g.compound].realised_sd)
            diff_lo = diff_hi = np.nan
            if len(comp_ids) >= 5:
                rng = np.random.default_rng(bc_seed("super", subset, w, r))
                q = g.assign(xy=g.mu_joint_sd * g.realised_sd, xx=g.mu_joint_sd ** 2)
                agg = q.groupby(["event_id", "compound"])[["xy", "xx"]].sum().unstack("compound", fill_value=0.0)
                agg = agg.reindex(ev).fillna(0.0)
                xyc, xxc = agg[("xy", True)].to_numpy() if ("xy", True) in agg else 0, agg[("xx", True)].to_numpy()
                xyo, xxo = agg[("xy", False)].to_numpy(), agg[("xx", False)].to_numpy()
                idx = rng.integers(0, len(ev), (BOOT, len(ev)))
                with np.errstate(invalid="ignore", divide="ignore"):
                    diffs = xyc[idx].sum(1) / xxc[idx].sum(1) - xyo[idx].sum(1) / xxo[idx].sum(1)
                diffs = diffs[np.isfinite(diffs)]
                diff_lo, diff_hi = np.quantile(diffs, [0.05, 0.95])
            sup.append(dict(subset=subset, window=w, regime=r, events=len(ev), compound_events=len(comp_ids),
                            slope_compound=bc_, slope_other=bo, difference=bc_ - bo, ci_lo=diff_lo, ci_hi=diff_hi,
                            joint_band_coverage=cov,
                            verdict=("no test (fewer than 5 compound events)" if len(comp_ids) < 5 else
                                     "compound responses larger" if diff_lo > 0 else
                                     "compound responses smaller" if diff_hi < 0 else "no clear difference")))
    return t, pd.DataFrame(comps), pd.DataFrame(sup)


def gate_checks(summary, dg, cfg):
    """Uplift A (revised in addendum v0.7) gates, on risk-off events with point-in-time references,
    under the full and stress references, at every scored window:
      A1  the adverse-quantile case is exceeded at a rate within gate_exceedance_tolerance of 1 - adverse_level
      A2  on events with a severe primary, the band (with the Mahalanobis scale) covers at least
          band - gate_coverage_shortfall of realised moves
    """
    g = cfg["gates"]
    rows = []
    s = summary[(summary.group == "risk_off") & (summary.estimation == "point_in_time")]
    for w in cfg["windows"]:
        for r in ("full", "stress"):
            x = s[(s.window == w) & (s.regime == r) & (s.method == "adverse_quantile")]
            if len(x):
                v, nom = float(x.exceedance.iloc[0]), 1 - cfg["adverse_level"]
                rows.append(dict(gate="A1 adverse-quantile exceedance", window=w, regime=r, value=v,
                                 required=f"{nom - g['exceedance_tolerance']:.3f} to {nom + g['exceedance_tolerance']:.3f}",
                                 result="pass" if abs(v - nom) <= g["exceedance_tolerance"] else "fail"))
            b = dg["band_scale"]
            b = b[(b.window == w) & (b.regime == r) & (b.severity == "severe") & (b.band == "with alpha")]
            if len(b):
                v, need = float(b.coverage.iloc[0]), cfg["band"] - g["coverage_shortfall"]
                rows.append(dict(gate="A2 severe-primary band coverage", window=w, regime=r, value=v,
                                 required=f">= {need:.3f}", result="pass" if v >= need else "fail"))
    return pd.DataFrame(rows)


def bc_seed(*parts):
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")


def main(update_baseline=False):
    cfg = yaml.safe_load(open(track(os.path.join(HERE, "hindcast.yaml"))))
    cap, band, aq = cfg["severity_cap"], cfg["band"], cfg["adverse_level"]
    nu_of = copula_dfs(cfg)
    cat = pd.read_csv(track(os.path.join(bc.PANEL, "catalogue.csv")))
    events = pd.read_csv(track(os.path.join(CORPUS, "events.csv")))
    events["shock_types"] = events.shock_type.str.split(";")
    moves = pd.read_csv(track(os.path.join(CORPUS, "observed", "daily_moves.csv")))
    moves = moves[moves.window.isin(cfg["windows"]) & moves.change.notna()]
    daily = bc.read_frames("daily/changes_*.csv")
    for fr, f, day, _ in bc.EXCLUDED_OBSERVATIONS:
        if fr == "daily":
            daily.loc[pd.Timestamp(day), f] = np.nan
    derived = {(fr, f) for fr, f, _ in bc.DERIVED}
    facs = [f for f in cat[cat.frequency == "daily"].factor_id
            if f not in bc.POLICY_RATES and ("daily", f) not in derived]

    insample = in_sample_refs()
    yard = insample["full"]
    pit = PointInTime(daily, events, facs)
    sev = Severity(daily)

    scored = events[(events.data_coverage != "monthly_only") &
                    (pd.to_datetime(events.anchor_session) >= cfg["first_event"])].sort_values(["anchor_session", "event_id"])
    by_ev = {k: g for k, g in moves.groupby(["event_id", "window"])}
    rows, erows, sens, two = [], [], [], []
    for _, e in scored.iterrows():
        anchor = pd.Timestamp(e.anchor_session)
        refsets = {"in_sample": insample, "point_in_time": pit.refs(anchor, e.shock_types[:1])}
        for w in cfg["windows"]:
            g = by_ev.get((e.event_id, w))
            if g is None:
                continue
            mv = dict(zip(g.factor_id, zip(g.change, g.n_obs)))
            p = pick_primary(cfg, e, mv, set(yard.index))
            if p is None:
                continue
            s, h = mv[p][0], int(mv[p][1])
            for est, refs in refsets.items():
                cutoff = anchor if est == "point_in_time" else None
                tau = sev.tau(p, h, s, cutoff, cap)
                for regime, S in refs.items():
                    if p not in S.index:
                        continue
                    secs = sorted(f for f in mv if f != p and f in S.index and f in yard.index)
                    if not secs:
                        continue
                    nu = nu_of(regime)
                    c = pg.conditional(S, p, s, secs, h, nu)
                    mu, m, alpha = c["mu"], c["m"], c["alpha"]
                    lo, hi = pg.band(c, band)
                    real = np.array([mv[f][0] for f in secs])
                    sd = np.sqrt(h * np.diag(yard.loc[secs, secs].to_numpy()))
                    reg = "shock_type" if regime.startswith("type_") else regime
                    quant = pg.severity_matched(c, tau)
                    push = np.sign(quant - mu)
                    over = np.where(push != 0, np.sign(real - mu) == push, np.nan)
                    inside = (real >= lo) & (real <= hi)
                    big = np.abs(real) >= cfg["sign_min_sd"] * sd
                    side = pg.side(c)
                    for meth, pred in (("mean", mu), ("quantile", quant), ("adverse_quantile", pg.adverse_quantile(c, aq)),
                                       ("zero", np.zeros(len(secs)))):
                        err = (pred - real) / sd
                        ovr = over if meth == "quantile" else np.full(len(secs), np.nan)
                        ok = np.where(big, np.sign(pred) == np.sign(real), np.nan)
                        if meth == "zero":
                            lev = exc = pin = np.full(len(secs), np.nan)
                        else:
                            lev = pg.claimed_level(c, pred)
                            exc = (side * (real - pred) > 0).astype(float)
                            pin = pg.pinball(real, pred, lev, side) / sd
                        for i, f in enumerate(secs):
                            rows.append((e.event_id, w, est, reg, meth, f, real[i], pred[i], lo[i], hi[i],
                                         abs(err[i]), bool(inside[i]), ok[i], ovr[i], lev[i], exc[i], pin[i]))
                        erows.append(dict(event_id=e.event_id, window=w, estimation=est, regime=reg, method=meth,
                                          reference=regime, copula_df=nu, primary=p, primary_move=s, sessions=h, severity_tau=tau,
                                          mahalanobis_m=m, alpha=alpha, secondaries=len(secs),
                                          mae_sd=float(np.mean(np.abs(err))),
                                          band_coverage=float(inside.mean()) if meth != "zero" else np.nan))
                    if est == "point_in_time" and e.market_direction == "risk_off" and reg in ("full", "stress"):
                        sev_flag = bool(np.isfinite(tau) and abs(tau - 0.5) >= SEVERE)
                        for nu_s in cfg["copula_df_sensitivity"]:
                            cs = pg.conditional(S, p, s, secs, h, nu_s)
                            lo_s, hi_s = pg.band(cs, band)
                            adv_s = pg.adverse_quantile(cs, aq)
                            sens.append(dict(event_id=e.event_id, window=w, regime=reg, copula_df=nu_s, severe=sev_flag,
                                             pairs=len(secs), exceeded=int((pg.side(cs) * (real - adv_s) > 0).sum()),
                                             inside=int(((real >= lo_s) & (real <= hi_s)).sum())))
                    p2 = second_primary(cfg, e, p, mv, set(S.index))
                    if est == "point_in_time" and p2 is not None:
                        s2 = mv[p2][0]
                        secs2 = [f for f in secs if f != p2]
                        if secs2:
                            c1 = pg.conditional(S, p, s, secs2, h, nu)
                            c2 = pg.conditional(S, p2, s2, secs2, h, nu)
                            cj = pg.conditional_joint(S, [p, p2], [s, s2], secs2, h, nu)
                            loj, hij = pg.band(cj, band)
                            tau2 = sev.tau(p2, h, s2, cutoff, cap)
                            real2 = np.array([mv[f][0] for f in secs2])
                            sd2 = np.sqrt(h * np.diag(yard.loc[secs2, secs2].to_numpy()))
                            for i, f in enumerate(secs2):
                                two.append((e.event_id, w, reg, p, p2, tau, tau2, f, real2[i], c1["mu"][i], c2["mu"][i],
                                            cj["mu"][i], loj[i], hij[i], sd2[i]))

    scores = pd.DataFrame(rows, columns=["event_id", "window", "estimation", "regime", "method", "factor_id",
                                         "realised", "predicted", "band_lo", "band_hi", "abs_err", "inside",
                                         "signed_ok", "overshoot", "claimed_level", "exceeded", "pinball"])
    evdf = pd.DataFrame(erows)
    G = groups_for(scored)
    summary = summarise(scores, G)
    nus = nu_sensitivity(sens, cfg)
    two_t, two_c, two_s = two_primary_analysis(two, G, cfg)

    # uplift A and E tests: risk-off events, point-in-time, paired by event on common factors
    comps = []
    ro = {k for k, v in G.items() if "risk_off" in v}
    pt_all = scores[(scores.estimation == "point_in_time") & scores.event_id.isin(ro)]
    taus = evdf[(evdf.estimation == "point_in_time") & (evdf.method == "mean")].drop_duplicates(
        ["event_id", "window"]).set_index(["event_id", "window"]).severity_tau
    severe = {k for k, t in taus.items() if np.isfinite(t) and abs(t - 0.5) >= SEVERE}

    def ev_mae(meth, reg, wnd):
        def f(_):
            x = pt[(pt.method == meth) & (pt.regime == reg) & (pt.window == wnd)]
            return x.set_index(["event_id", "factor_id"]).abs_err
        return f

    pt_every = scores[scores.estimation == "point_in_time"]
    for subset, wnd in [(sub, w) for sub in ("all events", "risk-off", "risk-off, severe primary") for w in cfg["windows"]]:
        pt = (pt_every if subset == "all events" else pt_all if subset == "risk-off"
              else pt_all[[(e_, wnd) in severe for e_ in pt_all.event_id]])
        specs = [(f"quantile vs mean, {r} reference", ("quantile", r), ("mean", r)) for r in ("stress", "full", "calm")]
        specs += [(f"stress vs calm reference, {m} conditioning", (m, "stress"), (m, "calm")) for m in ("mean", "quantile")]
        specs += [(f"stress vs full reference, {m} conditioning", (m, "stress"), (m, "full")) for m in ("mean", "quantile")]
        type_specs = [(f"shock-type vs {r} reference, mean conditioning", ("mean", "shock_type"), ("mean", r))
                      for r in ("stress", "full", "calm")]
        if subset == "all events":
            specs = type_specs
        else:
            specs += type_specs
        specs += [] if subset == "all events" else [("quantile + stress vs mean + calm", ("quantile", "stress"), ("mean", "calm")),
                  ("mean + stress vs no move", ("mean", "stress"), ("zero", "stress")),
                  ("mean + full vs no move", ("mean", "full"), ("zero", "full"))]
        for label, A, B in specs:
            a, b = ev_mae(*A, wnd)(None), ev_mae(*B, wnd)(None)
            j = pd.concat([a, b], axis=1, keys=["a", "b"]).dropna()
            per_event = j.groupby(level=0).mean()
            r = compare(per_event, f"{subset}|{label}", wnd)
            if r:
                r["comparison"] = label
                comps.append(dict(subset=subset, **r))
    comps = pd.DataFrame(comps)

    # outputs
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    # factor-level and event-level rows are written for the point-in-time estimation only: they change only
    # when the corpus or past data change, whereas the in-sample references move with every weekly refresh
    buf = io.StringIO()
    scores[scores.estimation == "point_in_time"].to_csv(buf, index=False, float_format="%.6g", lineterminator="\n")
    with open(os.path.join(HERE, "scores.csv.gz"), "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as gz:
            gz.write(buf.getvalue().encode())
    evdf[evdf.estimation == "point_in_time"].to_csv(os.path.join(HERE, "events.csv"), index=False, float_format="%.6g", lineterminator="\n")
    summary.to_csv(os.path.join(HERE, "summary.csv"), index=False, float_format="%.6g", lineterminator="\n")
    comps.to_csv(os.path.join(HERE, "checks", "comparisons.csv"), index=False, float_format="%.6g", lineterminator="\n")
    nus.to_csv(os.path.join(HERE, "checks", "copula_df_sensitivity.csv"), index=False, float_format="%.6g", lineterminator="\n")
    two_c.to_csv(os.path.join(HERE, "checks", "two_primary_comparisons.csv"), index=False, float_format="%.6g",
                 lineterminator="\n")
    two_s.to_csv(os.path.join(HERE, "checks", "super_additivity.csv"), index=False, float_format="%.6g", lineterminator="\n")
    buf2 = io.StringIO()
    two_t.drop(columns=[c for c in two_t.columns if c.endswith("_sd") and c != "sd"]).to_csv(
        buf2, index=False, float_format="%.6g", lineterminator="\n")
    with open(os.path.join(HERE, "two_primary_scores.csv.gz"), "wb") as fh:
        with gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as gz:
            gz.write(buf2.getvalue().encode())

    bdir = os.path.join(HERE, "baseline")
    keys = evdf[["event_id", "window"]].drop_duplicates().sort_values(["event_id", "window"])
    if update_baseline or not os.path.exists(os.path.join(bdir, "summary.csv")):
        os.makedirs(bdir, exist_ok=True)
        keys.to_csv(os.path.join(bdir, "events.csv"), index=False, lineterminator="\n")
        summary.to_csv(os.path.join(bdir, "summary.csv"), index=False, float_format="%.6g", lineterminator="\n")
    base_keys = pd.read_csv(track(os.path.join(bdir, "events.csv")))
    base = pd.read_csv(track(os.path.join(bdir, "summary.csv")))
    now = summarise(scores, G, keep=base_keys)
    cell = ["group", "estimation", "regime", "method", "window"]
    d = base.merge(now, on=cell, how="outer", suffixes=("_baseline", "_now"))
    tol = cfg["baseline_tolerance"]
    d["mae_change_rel"] = d.mae_sd_now / d.mae_sd_baseline - 1
    d["coverage_change"] = d.band_coverage_now - d.band_coverage_baseline
    d["status"] = np.where(d.mae_sd_baseline.isna(), "new",
                  np.where(d.mae_sd_now.isna(), "missing",
                           np.where((d.mae_change_rel > tol["mae_rel"]) |
                                    (d.coverage_change.abs() > tol["coverage_abs"]), "outside tolerance", "ok")))
    d = d[cell + ["events_baseline", "events_now", "mae_sd_baseline", "mae_sd_now", "mae_change_rel",
                  "band_coverage_baseline", "band_coverage_now", "coverage_change", "status"]]
    d.to_csv(os.path.join(HERE, "checks", "baseline_diff.csv"), index=False, float_format="%.6g", lineterminator="\n")
    bad = d[~d.status.isin(["ok", "new"])]

    dg = diagnostics(scores, evdf, G, cfg)
    gates = gate_checks(summary, dg, cfg)
    dg["gates"] = gates
    dg["nu"], dg["two_c"], dg["two_s"] = nus, two_c, two_s
    gates.to_csv(os.path.join(HERE, "checks", "gates.csv"), index=False, float_format="%.6g", lineterminator="\n")
    write_summary(summary, comps, evdf, d, cfg, dg)
    finish(cfg)
    pit_events = evdf[evdf.estimation == "point_in_time"].event_id.nunique()
    print(f"{scored.shape[0]} events in range; scored {evdf.event_id.nunique()} ({pit_events} point in time); "
          f"{len(scores)} factor scores; baseline: {len(d) - len(bad)} of {len(d)} cells within tolerance")
    failed_gates = gates[gates.result != "pass"]
    print(f"gates: {int((gates.result == 'pass').sum())} of {len(gates)} pass")
    if len(failed_gates):
        print(failed_gates.to_string())
    if len(bad):
        print(bad.head(20).to_string())
    if len(bad) or len(failed_gates):
        sys.exit(1)


def f2(v):
    return "" if pd.isna(v) else f"{v:.2f}"


def write_summary(summary, comps, evdf, diff, cfg, dg):
    L = ["# Hindcast: current build", "",
         "Generated by `code/build_hindcast.py`. The README explains the method. Errors are in units of each "
         "factor's unconditional standard deviation over the window; band coverage is the share of realised "
         f"moves inside the predicted {cfg['band']:.0%} band.", ""]
    L += ["## Uplift A and E tests (risk-off events, point-in-time references)", "",
          "Paired by event on the factors both variants score; 90% bootstrap interval over events. A negative "
          "difference means the first variant has the lower error. A severe primary is one whose severity "
          "percentile is beyond 5% or 95%.", "",
          "| events | window | comparison | n | MAE first | MAE second | difference (90% interval) | verdict |",
          "|---|---|---|---|---|---|---|---|"]
    for r in comps.itertuples():
        L.append(f"| {r.subset} | {r.window} | {r.comparison} | {r.events} | {f2(r.mae_first)} | {f2(r.mae_second)} | "
                 f"{r.difference:+.3f} ({r.ci_lo:+.3f} to {r.ci_hi:+.3f}) | {r.verdict} |")
    L += ["", "## Gates", "", "| gate | window | regime | value | required | result |", "|---|---|---|---|---|---|"]
    for r in dg["gates"].itertuples():
        L.append(f"| {r.gate} | {r.window} | {r.regime} | {r.value:.3f} | {r.required} | {r.result} |")
    L += ["", "## Copula degrees of freedom", "",
          "The main results use the degrees of freedom estimated for each daily reference "
          "(weathervane-covariance-references/references.csv, copula_df). The gate quantities at fixed values:", "",
          "| window | regime | df | adverse exceedance (A1) | severe band coverage (A2) |", "|---|---|---|---|---|"]
    for r in dg["nu"].itertuples():
        L.append(f"| {r.window} | {r.regime} | {r.copula_df:g} | {r.adverse_exceedance:.3f} | {r.severe_band_coverage:.3f} |")
    L += ["", "## Two primaries", "", "Paired by event (sd units); a negative difference means the first variant has the lower error.", "",
          "| events | window | regime | comparison | n | MAE first | MAE second | difference (90% interval) | verdict |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in dg["two_c"].itertuples():
        L.append(f"| {r.subset} | {r.window} | {r.regime} | {r.comparison} | {r.events} | {f2(r.mae_first)} | {f2(r.mae_second)} | "
                 f"{r.difference:+.3f} ({r.ci_lo:+.3f} to {r.ci_hi:+.3f}) | {r.verdict} |")
    L += ["", "Super-additivity: slope of realised on the joint conditional mean, compound events (both primaries beyond "
          f"their {50 - 100 * cfg['compound_threshold']:.0f}th/{50 + 100 * cfg['compound_threshold']:.0f}th percentile) against the rest.", "",
          "| events | window | regime | events (compound) | slope compound | slope other | difference (90% interval) | joint band coverage | verdict |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in dg["two_s"].itertuples():
        L.append(f"| {r.subset} | {r.window} | {r.regime} | {r.events} ({r.compound_events}) | {f2(r.slope_compound)} | "
                 f"{f2(r.slope_other)} | {r.difference:+.2f} ({f2(r.ci_lo)} to {f2(r.ci_hi)}) | {f2(r.joint_band_coverage)} | {r.verdict} |")
    L += ["", "## Uplift A diagnostics (risk-off events, point-in-time references)", "",
          "Calibration slope of realised on conditional-mean moves (1 = propagation right on average):", "",
          "| window | regime | severity | events | slope | correlation |", "|---|---|---|---|---|---|"]
    for r in dg["calibration_slope"].itertuples():
        L.append(f"| {r.window} | {r.regime} | {r.severity} | {r.events} | {r.slope:.2f} | {r.correlation:.2f} |")
    ps = dg["push_scaling"]
    best = ps.loc[ps.groupby(["window", "regime", "severity"]).mae_sd.idxmin()]
    L += ["", "Scaling of the severity-matched push that minimises error (0 = no push, 1 = uplift A as written):", "",
          "| window | regime | severity | best kappa | MAE at best | MAE at 1 |", "|---|---|---|---|---|---|"]
    for r in best.itertuples():
        at1 = ps[(ps.window == r.window) & (ps.regime == r.regime) & (ps.severity == r.severity) & (ps.kappa == 1.0)].mae_sd.iloc[0]
        L.append(f"| {r.window} | {r.regime} | {r.severity} | {r.kappa:+.2f} | {r.mae_sd:.2f} | {at1:.2f} |")
    bs = dg["band_scale"].pivot_table(index=["window", "regime", "severity"], columns="band", values="coverage").reset_index()
    L += ["", f"Coverage of the {cfg['band']:.0%} band with and without the Mahalanobis scale alpha:", "",
          "| window | regime | severity | with alpha | alpha = 1 |", "|---|---|---|---|---|"]
    for _, r in bs.iterrows():
        L.append(f"| {r['window']} | {r['regime']} | {r['severity']} | {r['with alpha']:.2f} | {r['alpha = 1']:.2f} |")
    cc = dg["case_calibration"]
    L += ["", "Case calibration: exceedance claimed by each case construction against exceedance observed:", "",
          "| window | regime | severity | method | claimed | observed | pinball |", "|---|---|---|---|---|---|---|"]
    for r in cc[cc.method != "mean"].itertuples():
        L.append(f"| {r.window} | {r.regime} | {r.severity} | {r.method} | {r.claimed_exceedance:.3f} | "
                 f"{r.exceedance:.3f} | {r.pinball_sd:.3f} |")
    L += ["", "## All events and risk-off events", "",
          "Overshoot is the share of secondaries whose realised move lies beyond the mean-conditioned prediction "
          "in the direction quantile conditioning pushes it; 0.5 means the push has no support.", "",
          "| window | events | estimation | regime | method | MAE | vs no move | band coverage | sign hit | overshoot |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    s = summary[summary.group.isin(["all", "risk_off"]) & (summary.method != "zero")]
    for r in s.sort_values(["window", "group", "estimation", "regime", "method"]).itertuples():
        L.append(f"| {r.window} | {r.group} ({r.events}) | {r.estimation} | {r.regime} | {r.method} | {f2(r.mae_sd)} | "
                 f"{f2(r.mae_vs_zero)} | {f2(r.band_coverage)} | {f2(r.sign_hit)} | {f2(r.overshoot_share)} |")
    L += ["", "## By scenario category (point in time, mean conditioning, 1 month)", "",
          "| category | events | full | calm | stress | coverage (stress) |", "|---|---|---|---|---|---|"]
    s = summary[(summary.estimation == "point_in_time") & (summary.method == "mean") & (summary.window == "1m")
                & summary.group.str.startswith("category:")]
    for gname, x in s.groupby("group"):
        v = x.set_index("regime")
        get = lambda r, c: f2(v.loc[r, c]) if r in v.index else ""
        L.append(f"| {gname.split(':')[1]} | {int(v.events.max())} | {get('full', 'mae_sd')} | {get('calm', 'mae_sd')} | "
                 f"{get('stress', 'mae_sd')} | {get('stress', 'band_coverage')} |")
    ok = (diff.status == "ok").sum()
    L += ["", "## Baseline", "", f"{ok} of {len(diff)} cells within tolerance on the baseline's events "
          f"(MAE within +{cfg['baseline_tolerance']['mae_rel']:.0%}, coverage within "
          f"±{cfg['baseline_tolerance']['coverage_abs']:.2f}). Details in `checks/baseline_diff.csv`.", ""]
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(L))


def finish(cfg):
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-hindcast/code/build_hindcast.py", pandas=pd.__version__,
                       numpy=np.__version__, copula_df=cfg["copula_df"], bootstrap_draws=BOOT,
                       inputs=dict(sorted(INPUTS.items()))), fh, indent=1, sort_keys=True)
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
    main(update_baseline="--update-baseline" in sys.argv[1:])
