#!/usr/bin/env python3
"""Build Weathervane's regime-tagged covariance references from the factor panel and the event corpus.

For each frequency (daily, weekly, monthly) the build estimates:

  full                  every period
  calm                  periods with no corpus event in play
  stress                periods inside the windows of the corpus's risk-off events
  type_<shock_type>     periods inside the windows of events of one shock type, any direction,
                        where the corpus gives enough periods

The masks are mechanical: they come from the corpus's event dates, market_direction, shock_type
and window_profile, so the definition of stress is the corpus's editorial record and nothing else.

Each reference is a Ledoit-Wolf constant-correlation shrinkage of the pairwise sample correlation
matrix (intensity computed analytically from pairwise-complete moments), repaired to the nearest
positive definite correlation matrix if needed (Higham 2002), and scaled by each factor's standard
deviation in the mask.

Writes, in weathervane-covariance-references/:
  references.csv           one row per reference: mask, sample size, shrinkage, conditioning
  covariances.csv          reference x factor pair: covariance, correlation, sample correlation, n_obs
  factors.csv              reference x factor: status, n_obs, sd, annualised volatility, mean
  exclusions.csv           factors and observations left out, and why (exact combinations come with their formula)
  mask_events.csv          the events whose windows make up each mask
  masks/daily.csv, masks/weekly.csv, masks/monthly.csv
  checks/gate.csv          stress equity-credit correlation against calm (the build fails if it does not pass)
  checks/regime_contrast.csv   selected correlations and volatility ratios across references
  checks/asynchrony.csv    daily against weekly correlation for pairs that close in different time zones
  checks/unlisted_stress.csv   market stress in the calm mask: candidate events for the corpus
  checks/not_estimated.csv     references with too little data, and why
  BUILD_INFO.json, MANIFEST.csv

  python weathervane-covariance-references/code/build_covariances.py
"""
import csv, glob, hashlib, json, os, sys
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import copula_df  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
PANEL = os.path.join(ROOT, "weathervane-factor-panel")
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
INPUTS = {}

# Event windows, in sessions (daily) and calendar days (monthly), by window_profile.
WINDOW_SESSIONS = {"standard": 21, "long": 63, "slow": 63}
WINDOW_DAYS = {"standard": 30, "long": 91, "slow": 91}
CALM_BUFFER_SESSIONS = 21          # sessions after an event window before calm resumes
CALM_BUFFER_DAYS = 30
MONTH_OVERLAP_DAYS = 10            # a month is in an event window if they share this many days
PERIODS_PER_YEAR = {"daily": 252, "weekly": 52, "monthly": 12}
MIN_MASK = {"daily": 250, "weekly": 52, "monthly": 36}      # periods needed to estimate a reference
MIN_FACTOR = {"daily": 120, "weekly": 52, "monthly": 36}    # observations needed to include a factor
MAX_REGRESSORS = 8                # each factor is regressed on at most this many earlier factors
OBS_PER_REGRESSOR = 10            # a factor's step needs this many periods per factor it is regressed on
ESTIMATION_START = {"daily": "1990-06-29", "weekly": "1990-06-29", "monthly": None}
MIN_SHARE_FACTORS = 0.5           # a reference needs at least this share of its frequency's factors
EIG_FLOOR = 1e-6                   # smallest eigenvalue kept in a correlation matrix

# Observations that are not market moves, set to missing before estimation.
EXCLUDED_OBSERVATIONS = [
    ("daily", "FX_USDCNY", "1994-01-03", "official and swap-market rates unified: a change in what the series measures"),
]

# Factors left out of every reference.
POLICY_RATES = {  # administered or overnight rates: their changes are policy decisions, not market moves
    "RATE_US_FED_FUNDS": "policy rate", "RATE_UK_BANK_RATE": "policy rate",
    "RATE_UK_SONIA": "overnight rate set by the policy rate"}
DERIVED = [  # (frequency, factor, {component: weight}) - checked to hold exactly in the panel
    ("daily", "CR_US_BAA_AAA", {"CR_US_BAA_10Y": 1, "CR_US_AAA_10Y": -1}),
    ("monthly", "CR_US_BAA_YIELD", {"CR_US_BAA_GS10": 1, "RATE_US_10Y": 1}),
    ("monthly", "CR_US_AAA_YIELD", {"CR_US_BAA_GS10": 1, "RATE_US_10Y": 1, "CR_US_BAA_AAA": -1}),
]

# The uplift E gate: stress must show a materially stronger (more negative) equity-credit correlation than calm.
# Enforced on the daily and weekly references the engine propagates through; reported for monthly, where both
# series are monthly averages and the calm correlation is already strong.
GATE_ENFORCED = {"daily", "weekly"}
GATE_PAIR = {"daily": ("EQ_US", "CR_US_BAA_10Y"), "weekly": ("EQ_US", "CR_US_BAA_10Y"),
             "monthly": ("EQ_US_SP_COMPOSITE", "CR_US_BAA_GS10")}
GATE_MARGIN = 0.10

CONTRAST_PAIRS = [
    ("EQ_US", "CR_US_BAA_10Y"), ("EQ_US", "RATE_US_10Y"), ("EQ_US", "VOL_US_EQUITY"),
    ("EQ_US", "CM_BRENT"), ("CM_BRENT", "VOL_US_EQUITY"), ("EQ_US", "FX_USDJPY"), ("EQ_US", "FX_USD_BROAD"),
    ("EQ_US", "EQ_EUROPE"), ("RATE_US_10Y", "RATE_UK_10Y"), ("EQ_EUROPE", "RATE_UK_10Y"),
    ("EQ_US_SP_COMPOSITE", "CR_US_BAA_GS10"), ("EQ_US_SP_COMPOSITE", "CM_GOLD"), ("CM_BRENT", "CM_GOLD"),
    ("EQ_US_SP_COMPOSITE", "CM_BRENT"), ("EQ_US_SP_COMPOSITE", "RATE_US_10Y_LONG"),
]
VOL_FACTORS = ["EQ_US", "EQ_EUROPE", "RATE_US_10Y", "CR_US_BAA_10Y", "FX_USD_BROAD", "CM_BRENT", "VOL_US_EQUITY",
               "EQ_US_SP_COMPOSITE", "CR_US_BAA_GS10", "CM_GOLD"]
ASYNC_PAIRS = [("EQ_US", "EQ_EUROPE"), ("EQ_US", "EQ_DEVELOPED"), ("EQ_EUROPE", "VOL_US_EQUITY"),
               ("RATE_US_10Y", "RATE_UK_10Y"), ("EQ_EUROPE", "CR_US_BAA_10Y"), ("RATE_UK_10Y", "CM_BRENT")]

STRESS_VIX, STRESS_RVOL, EPISODE_GAP = 35.0, 0.35, 10   # unlisted-stress screen


def track(p):
    r = os.path.relpath(p, ROOT)
    if r not in INPUTS:
        INPUTS[r] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return p


def read_frames(pattern):
    files = sorted(glob.glob(os.path.join(PANEL, pattern)))
    if not files:
        sys.exit(f"no panel files match {pattern}: build weathervane-factor-panel first")
    df = pd.concat([pd.read_csv(track(f), index_col=0, parse_dates=True) for f in files]).sort_index()
    return df[~df.index.duplicated()]


# ───────────────────────────── masks ─────────────────────────────

def daily_window(sessions, anchor, n):
    i = sessions.searchsorted(pd.Timestamp(anchor))
    return i, min(i + n, len(sessions))          # [start, end) positions


def daily_masks(sessions, events, types):
    n = len(sessions)
    ev = events[events.data_coverage != "monthly_only"]
    masks, members = {}, []
    stress = np.zeros(n, bool)
    for _, e in ev[ev.market_direction == "risk_off"].iterrows():
        a, b = daily_window(sessions, e.anchor_session, WINDOW_SESSIONS[e.window_profile])
        stress[a:b] = True
        members.append(("stress", e.event_id, sessions[a], sessions[b - 1]))
    busy = np.zeros(n, bool)
    for _, e in ev[ev.market_direction != "negligible"].iterrows():
        a, b = daily_window(sessions, e.anchor_session, WINDOW_SESSIONS[e.window_profile])
        busy[a:min(b + CALM_BUFFER_SESSIONS, n)] = True
    masks["full"] = np.ones(n, bool)
    masks["calm"] = ~busy
    masks["stress"] = stress
    for t in types:
        m = np.zeros(n, bool)
        for _, e in ev[(ev.market_direction != "negligible") & ev.shock_types.apply(lambda s: t in s)].iterrows():
            a, b = daily_window(sessions, e.anchor_session, WINDOW_SESSIONS[e.window_profile])
            m[a:b] = True
            members.append((f"type_{t}", e.event_id, sessions[a], sessions[b - 1]))
        masks[f"type_{t}"] = m
    return {k: pd.Series(v, index=sessions) for k, v in masks.items()}, members


def weekly_masks(dmasks):
    week = dmasks["full"].index.to_period("W-FRI")
    out = {}
    for k, m in dmasks.items():
        share = m.groupby(week).mean()
        out[k] = (share == 1.0) if k == "calm" else (share >= 0.5)     # calm weeks are wholly calm
    return out


def monthly_masks(months, events, types):
    """months: DatetimeIndex of month starts. A month is in an event's window if they share
    MONTH_OVERLAP_DAYS calendar days; it is calm if it shares no day with any event window plus buffer."""
    starts = months
    ends = months + pd.offsets.MonthEnd(0)

    def overlap(a, b):
        lo = np.maximum(starts.values, np.datetime64(a))
        hi = np.minimum(ends.values, np.datetime64(b))
        return (hi - lo).astype("timedelta64[D]").astype(int) + 1

    n = len(months)
    masks, members = {"full": np.ones(n, bool)}, []
    stress, busy = np.zeros(n, bool), np.zeros(n, bool)
    tmask = {t: np.zeros(n, bool) for t in types}
    for _, e in events.iterrows():
        d0 = pd.Timestamp(e.event_date)
        d1 = d0 + pd.Timedelta(days=WINDOW_DAYS[e.window_profile] - 1)
        inwin = overlap(d0, d1) >= MONTH_OVERLAP_DAYS
        if e.market_direction == "risk_off":
            stress |= inwin
            if inwin.any():
                members.append(("stress", e.event_id, months[inwin][0], months[inwin][-1]))
        if e.market_direction != "negligible":
            busy |= overlap(d0, d1 + pd.Timedelta(days=CALM_BUFFER_DAYS)) >= 1
            for t in types:
                if t in e.shock_types:
                    tmask[t] |= inwin
                    if inwin.any():
                        members.append((f"type_{t}", e.event_id, months[inwin][0], months[inwin][-1]))
    masks["calm"], masks["stress"] = ~busy, stress
    masks.update({f"type_{t}": v for t, v in tmask.items()})
    return {k: pd.Series(v, index=months) for k, v in masks.items()}, members


# ───────────────────────────── estimation ─────────────────────────────

def monotone_ml(sub, freq):
    """Covariance for histories of different length, after Anderson (1957) and Stambaugh (1997).
    Factors enter in order of first observation. Each is regressed on the earlier factors most
    correlated with it (at most MAX_REGRESSORS, and one per OBS_PER_REGRESSOR periods), over the
    periods where it and they are all observed; its row of the covariance is the regression applied
    to the earlier block, and its variance adds the residual variance. Any choice of regressors keeps
    the matrix positive semi-definite. Using all earlier factors, as the maximum-likelihood estimator
    does, overfits the shortest histories, so the regressor set is limited.
    Returns the covariance, the factors in it, and per factor (status, periods used, regressors)."""
    first = {f: sub[f].first_valid_index() for f in sub.columns}
    counts = sub.notna().sum()
    order = sorted([f for f in sub.columns if first[f] is not None], key=lambda f: (first[f], -counts[f], f))
    inc, S, steps = [], None, {}
    for f in order:
        if counts[f] < MIN_FACTOR[freq]:
            steps[f] = ("left_out_thin", int(counts[f]), "")
            continue
        if not inc:
            x = sub[f].dropna().to_numpy()
            inc, S = [f], np.array([[x.var(ddof=1)]])
            steps[f] = ("included", len(x), "")
            continue
        corr = sub[inc].corrwith(sub[f]).abs()
        m = min(len(inc), MAX_REGRESSORS, int(counts[f] // OBS_PER_REGRESSOR))
        reg = [g for g in corr.sort_values(ascending=False, kind="stable").index[:m] if not np.isnan(corr[g])]
        cc = sub[reg + [f]].dropna()
        T, k = len(cc), len(reg) + 1
        if not reg or T < MIN_FACTOR[freq] or T < OBS_PER_REGRESSOR * len(reg):
            steps[f] = ("left_out_short_overlap", T, " ".join(reg))
            continue
        Z = np.column_stack([np.ones(T), cc[reg].to_numpy()])
        y = cc[f].to_numpy()
        coef = np.linalg.lstsq(Z, y, rcond=None)[0]
        e = y - Z @ coef
        omega = e @ e / (T - k)
        b = np.zeros(len(inc))
        for g, c in zip(reg, coef[1:]):
            b[inc.index(g)] = c
        sx = S @ b
        S = np.block([[S, sx[:, None]], [sx[None, :], np.array([[b @ sx + omega]])]])
        inc.append(f)
        steps[f] = ("included", T, " ".join(reg))
    for f in sub.columns:
        steps.setdefault(f, ("left_out_thin", 0, ""))
    return S, inc, steps


def pairwise_terms(X):
    """Pairwise-complete sample correlations and the Ledoit-Wolf moment terms for each pair."""
    T, N = X.shape
    obs = ~np.isnan(X)
    nobs = obs.T.astype(float) @ obs.astype(float)
    R = np.eye(N)
    terms = []
    for i in range(N):
        for j in range(i + 1, N):
            k = obs[:, i] & obs[:, j]
            a, b = X[k, i], X[k, j]
            a = (a - a.mean()) / a.std()
            b = (b - b.mean()) / b.std()
            ab = a * b
            r = ab.mean()
            R[i, j] = R[j, i] = r
            terms.append((i, j, ((ab - r) ** 2).mean(), ((a * a - 1) * (ab - r)).mean(),
                          ((b * b - 1) * (ab - r)).mean(), int(k.sum())))
    return R, terms, nobs


def lw_intensity(Rhat, terms):
    """Ledoit-Wolf (2004) constant-correlation intensity on the correlation scale. The estimation-noise
    terms use each pair's own observations; the distance to the target uses the matrix being shrunk."""
    N = len(Rhat)
    off = Rhat[~np.eye(N, dtype=bool)]
    rbar = float(off.mean()) if N > 1 else 0.0
    num = sum((pi - rbar / 2 * (ti + tj)) / t for i, j, pi, ti, tj, t in terms)
    den = float(((off - rbar) ** 2).sum() / 2)
    delta = 0.0 if den == 0 else float(min(1.0, max(0.0, num / den)))
    F = np.full((N, N), rbar)
    np.fill_diagonal(F, 1.0)
    return delta, rbar, F


def nearest_correlation(A, floor=EIG_FLOOR, tol=1e-12, maxit=2000):
    """Higham (2002) alternating projections with Dykstra's correction, eigenvalues floored."""
    Y, dS = A.copy(), np.zeros_like(A)
    for _ in range(maxit):
        Rk = Y - dS
        w, V = np.linalg.eigh((Rk + Rk.T) / 2)
        X = (V * np.maximum(w, floor)) @ V.T
        dS = X - Rk
        Yn = X.copy()
        np.fill_diagonal(Yn, 1.0)
        done = np.linalg.norm(Yn - Y) / np.linalg.norm(Yn) < tol
        Y = Yn
        if done:
            break
    w, V = np.linalg.eigh((Y + Y.T) / 2)               # final guarantee after resetting the diagonal
    if w.min() < floor:
        Y = (V * np.maximum(w, floor)) @ V.T
        d = np.sqrt(np.diag(Y))
        Y = Y / np.outer(d, d)
    return (Y + Y.T) / 2


def estimate(freq, ref_id, data, mask, factors, windows=None):
    sub = data.loc[mask[mask].index.intersection(data.index), factors]
    if ESTIMATION_START[freq]:
        sub = sub.loc[ESTIMATION_START[freq]:]
    S, keep, steps = monotone_ml(sub, freq)
    sd = np.sqrt(np.diag(S))
    Rml = S / np.outer(sd, sd)
    Rpair, terms, nobs = pairwise_terms(sub[keep].to_numpy(float))
    delta, rbar, F = lw_intensity(Rml, terms)
    Rs = delta * F + (1 - delta) * Rml
    w0 = float(np.linalg.eigvalsh(Rs).min())
    repaired = w0 < EIG_FLOOR
    Rf = nearest_correlation(Rs) if repaired else Rs
    cov = Rf * np.outer(sd, sd)
    w = np.linalg.eigvalsh(Rf)
    info = dict(n_factors=len(keep), n_factors_left_out=len(factors) - len(keep),
                mean_correlation=rbar, shrinkage_intensity=delta, min_eigenvalue_shrunk=w0,
                nearest_correlation_repair=repaired, repair_distance=float(np.linalg.norm(Rf - Rs)) if repaired else 0.0,
                min_eigenvalue=float(w.min()), condition_number=float(w.max() / w.min()))
    rows = [(ref_id, fa, fb, cov[a, b], Rf[a, b], Rpair[a, b], int(nobs[a, b]))
            for a, fa in enumerate(keep) for b, fb in enumerate(keep)]
    pos = {f: i for i, f in enumerate(keep)}
    frows = []
    for f in factors:
        s = sub[f].dropna()
        status, used, reg = steps[f]
        nev = ""
        if windows is not None and len(s):
            nev = int(sum(((s.index >= a) & (s.index <= b)).any() for a, b in windows))
        frows.append(dict(reference_id=ref_id, factor_id=f, status=status, n_obs=len(s), estimation_obs=used,
                          events_in_sample=nev, regressed_on=reg,
                          first=s.index.min().date() if len(s) else None, last=s.index.max().date() if len(s) else None,
                          sd=sd[pos[f]] if f in pos else np.nan,
                          sample_sd=s.std() if len(s) > 1 else np.nan,
                          annualised_vol=sd[pos[f]] * np.sqrt(PERIODS_PER_YEAR[freq]) if f in pos else np.nan,
                          mean=s.mean() if len(s) else np.nan))
    return info, rows, frows


# ───────────────────────────── checks ─────────────────────────────

def lookup(C, ref, a, b, col="correlation"):
    x = C[(C.reference_id == ref) & (C.factor_i == a) & (C.factor_j == b)]
    return float(x[col].iloc[0]) if len(x) else np.nan


def unlisted_stress(sessions, calm, vix, eq):
    rvol = eq.rolling(21, min_periods=15).std() * np.sqrt(252)
    flag = calm & ((vix >= STRESS_VIX) | (rvol >= STRESS_RVOL))
    pos = np.where(flag.values)[0]
    eps, rows = [], []
    for p in pos:
        if eps and p - eps[-1][-1] <= EPISODE_GAP:
            eps[-1].append(p)
        else:
            eps.append([p])
    for e in eps:
        d = sessions[e]
        rows.append(dict(start=d[0].date(), end=d[-1].date(), flagged_sessions=len(e),
                         max_vix=vix.iloc[e].max(), max_realised_vol_eq_us=rvol.iloc[e].max(),
                         eq_us_change=eq.iloc[e[0]:e[-1] + 1].sum()))
    return pd.DataFrame(rows)


def md_table(df, floatfmt="{:.2f}"):
    def cell(v):
        if isinstance(v, float):
            return "" if np.isnan(v) else floatfmt.format(v)
        return str(v)
    head = "| " + " | ".join(map(str, df.columns)) + " |"
    rule = "|" + "|".join("---" for _ in df.columns) + "|"
    return "\n".join([head, rule] + ["| " + " | ".join(cell(v) for v in row) + " |" for row in df.itertuples(index=False)])


def write_summary(path, R, G, K, A, U, skipped, F):
    vol = K[K.measure == "vol_ratio_to_calm"].pivot(index="factor_i", columns="reference_id", values="value")
    vol = vol[[c for c in ("daily_stress", "weekly_stress", "monthly_stress") if c in vol.columns]].reset_index()
    corr = K[K.measure == "correlation"].assign(pair=lambda d: d.factor_i + ", " + d.factor_j)
    cols = [c for c in ("daily_calm", "daily_stress", "daily_type_supply_scarcity",
                        "weekly_calm", "weekly_stress", "weekly_type_supply_scarcity") if c in set(corr.reference_id)]
    corr = corr.pivot(index="pair", columns="reference_id", values="value")[cols].dropna(how="all").reset_index()
    thin = F[(F.status == "included") & F.reference_id.str.contains("stress|type") & (F.events_in_sample.astype(str) != "")]
    thin = thin[pd.to_numeric(thin.events_in_sample, errors="coerce") < 10][["reference_id", "factor_id", "events_in_sample",
                                                                             "estimation_obs"]]
    refs = R[["reference_id", "periods", "first_period", "last_period", "events", "n_factors",
              "shrinkage_intensity", "condition_number"]].copy()
    refs["events"] = refs["events"].apply(lambda v: "" if v == "" or pd.isna(v) else str(int(v)))
    U2 = U.copy()
    for c in ("max_vix", "max_realised_vol_eq_us", "eq_us_change"):
        if c in U2:
            U2[c] = U2[c].astype(float)
    parts = [
        "# Covariance references: current build",
        "",
        "Generated by `code/build_covariances.py` on every build. The README explains the method; this file gives the figures.",
        "",
        "## References", "", md_table(refs, "{:.3g}"), "",
        "Not estimated: " + "; ".join(f"`{r}` ({why})" for r, n, why in skipped) + ".", "",
        "## Gate: stress against calm equity-credit correlation", "",
        md_table(G[["frequency", "factor_i", "factor_j", "calm", "stress", "difference", "enforced", "result"]]), "",
        "## Volatility relative to calm", "", md_table(vol), "",
        "## Selected correlations", "", md_table(corr), "",
        "## Daily against weekly correlation (asynchrony)", "",
        md_table(A[A.regime == "full"][["factor_i", "factor_j", "daily", "weekly", "weekly_minus_daily"]]), "",
        "## Factors in stress or shock-type references resting on fewer than 10 events", "",
        md_table(thin) if len(thin) else "None.", "",
        "## Calm periods that look stressed (candidate corpus events)", "",
        md_table(U2, "{:.3g}") if len(U2) else "None.", "",
    ]
    with open(path, "w") as fh:
        fh.write("\n".join(parts))


# ───────────────────────────── main ─────────────────────────────

def main():
    cat = pd.read_csv(track(os.path.join(PANEL, "catalogue.csv")))
    events = pd.read_csv(track(os.path.join(CORPUS, "events.csv")))
    events["shock_types"] = events.shock_type.str.split(";")
    types = sorted({t for s in events.shock_types for t in s})

    daily = read_frames("daily/changes_*.csv")
    levels = read_frames("daily/levels_*.csv")
    monthly = pd.read_csv(track(os.path.join(PANEL, "monthly/changes.csv")), index_col=0, parse_dates=True)
    sessions = daily.index
    for fr, f, day, why in EXCLUDED_OBSERVATIONS:
        src = monthly if fr == "monthly" else daily
        src.loc[pd.Timestamp(day), f] = np.nan

    for freq, f, comb in DERIVED:                      # the identities must hold, or the factor stays in
        src = monthly if freq == "monthly" else daily
        resid = (src[f] - sum(w * src[c] for c, w in comb.items())).abs().max()
        if not resid < 1e-9:
            sys.exit(f"{freq} {f} is no longer an exact combination of {list(comb)} (max residual {resid})")
    derived = {(fr, f) for fr, f, _ in DERIVED}

    def universe(freq):
        fr = "monthly" if freq == "monthly" else "daily"
        ids = cat[cat.frequency == fr].factor_id.tolist()
        return [f for f in ids if f not in POLICY_RATES and (fr, f) not in derived]

    weekly = daily.groupby(sessions.to_period("W-FRI")).sum(min_count=1)
    dm, dmembers = daily_masks(sessions, events, types)
    wm = weekly_masks(dm)
    week_end = lambda ix: pd.DatetimeIndex(ix.end_time.normalize(), name="week_ending")
    weekly.index = week_end(weekly.index)
    wm = {k: pd.Series(v.values, index=week_end(v.index)) for k, v in wm.items()}
    mm, mmembers = monthly_masks(monthly.index, events, types)
    data = {"daily": daily, "weekly": weekly, "monthly": monthly}
    masks = {"daily": dm, "weekly": wm, "monthly": mm}

    refs, cov_rows, fac_rows, skipped = [], [], [], []
    order = ["full", "calm", "stress"] + [f"type_{t}" for t in types]
    for freq in ("daily", "weekly", "monthly"):
        facs = universe(freq)
        for regime in order:
            m = masks[freq][regime]
            start = ESTIMATION_START[freq]
            if start:
                m = m.loc[start:]
            n = int(m.sum())
            ref_id = f"{freq}_{regime}"
            if n < MIN_MASK[freq]:
                skipped.append((ref_id, n, f"fewer than {MIN_MASK[freq]} periods"))
                continue
            members = dmembers if freq != "monthly" else mmembers
            windows, in_sample = None, set()
            if regime not in ("full", "calm"):
                windows = []
                for r, e, a, b in members:
                    end = pd.Timestamp(b) + (pd.offsets.MonthEnd(0) if freq == "monthly" else
                                             pd.Timedelta(days=6 if freq == "weekly" else 0))
                    if r == regime and (not start or end >= pd.Timestamp(start)):
                        windows.append((pd.Timestamp(a), end))
                        in_sample.add(e)
            info, rows, frows = estimate(freq, ref_id, data[freq], m, facs, windows)
            if info["n_factors"] < MIN_SHARE_FACTORS * len(facs):
                skipped.append((ref_id, n, f"{info['n_factors']} of {len(facs)} factors have enough history"))
                continue
            idx = m[m].index
            first, last = idx.min(), idx.max()
            nu = copula_df.estimate(data[freq], m, facs) if freq == "daily" else {}
            refs.append(dict(reference_id=ref_id, frequency=freq,
                             regime=regime if not regime.startswith("type_") else "shock_type",
                             shock_type=regime[5:] if regime.startswith("type_") else "",
                             periods=n, first_period=pd.Timestamp(first).date(), last_period=pd.Timestamp(last).date(),
                             events=len(in_sample) if regime not in ("full", "calm") else "",
                             **info, **nu))
            cov_rows += rows
            fac_rows += frows

    R = pd.DataFrame(refs)
    C = pd.DataFrame(cov_rows, columns=["reference_id", "factor_i", "factor_j", "covariance", "correlation",
                                        "pairwise_correlation", "n_obs"])
    F = pd.DataFrame(fac_rows)
    groups = dict(zip(cat.factor_id + "|" + cat.frequency, cat.group))
    F.insert(2, "group", [groups.get(f + "|" + ("monthly" if r.startswith("monthly") else "daily"), "")
                          for r, f in zip(F.reference_id, F.factor_id)])
    left = [dict(frequency=fr, factor_id=f, reason="exact combination", combination=" ".join(
        f"{'+' if w > 0 else '-'} {c}" for c, w in comb.items()).lstrip("+ ")) for fr, f, comb in DERIVED]
    left += [dict(frequency="daily", factor_id=f, reason=why, combination="") for f, why in POLICY_RATES.items()
             if f in daily.columns]
    left += [dict(frequency=fr, factor_id=f, reason=f"observation on {day} set to missing: {why}", combination="")
             for fr, f, day, why in EXCLUDED_OBSERVATIONS]
    D = pd.DataFrame(left)

    me = pd.DataFrame([dict(frequency="daily and weekly", mask=r, event_id=e, window_start=a.date(), window_end=b.date())
                       for r, e, a, b in dmembers] +
                      [dict(frequency="monthly", mask=r, event_id=e, window_start=a.date(),
                            window_end=(b + pd.offsets.MonthEnd(0)).date()) for r, e, a, b in mmembers])

    # checks
    gate = []
    for freq, (a, b) in GATE_PAIR.items():
        calm, stress = lookup(C, f"{freq}_calm", a, b), lookup(C, f"{freq}_stress", a, b)
        ok = bool(stress <= calm - GATE_MARGIN)
        gate.append(dict(frequency=freq, factor_i=a, factor_j=b, calm=calm, stress=stress,
                         difference=stress - calm, required=-GATE_MARGIN, enforced=freq in GATE_ENFORCED,
                         result="pass" if ok else "fail"))
    G = pd.DataFrame(gate)

    contrast = []
    for ref in R.reference_id:
        for a, b in CONTRAST_PAIRS:
            v = lookup(C, ref, a, b)
            if not np.isnan(v):
                contrast.append(dict(reference_id=ref, measure="correlation", factor_i=a, factor_j=b, value=v,
                                     pairwise_value=lookup(C, ref, a, b, "pairwise_correlation"),
                                     n_obs=lookup(C, ref, a, b, "n_obs")))
        for f in VOL_FACTORS:
            base = F[(F.reference_id == ref.split("_")[0] + "_calm") & (F.factor_id == f)]
            cur = F[(F.reference_id == ref) & (F.factor_id == f)]
            if len(base) and len(cur) and base.status.iloc[0] == cur.status.iloc[0] == "included":
                contrast.append(dict(reference_id=ref, measure="vol_ratio_to_calm", factor_i=f, factor_j="",
                                     value=cur.sd.iloc[0] / base.sd.iloc[0], pairwise_value=np.nan,
                                     n_obs=cur.n_obs.iloc[0]))
    K = pd.DataFrame(contrast)

    asyn = []
    for regime in ("full", "calm", "stress"):
        for a, b in ASYNC_PAIRS:
            d, w = lookup(C, f"daily_{regime}", a, b), lookup(C, f"weekly_{regime}", a, b)
            if not (np.isnan(d) or np.isnan(w)):
                asyn.append(dict(regime=regime, factor_i=a, factor_j=b, daily=d, weekly=w, weekly_minus_daily=w - d))
    A = pd.DataFrame(asyn)

    U = unlisted_stress(sessions, dm["calm"], levels["VOL_US_EQUITY"].reindex(sessions), daily["EQ_US"])

    mask_cols = order
    MD = pd.DataFrame({k: dm[k].astype(int) for k in mask_cols if k != "full"}, index=sessions)
    MD.index.name = "date"
    MW = pd.DataFrame({k: wm[k].astype(int) for k in mask_cols if k != "full"})
    MM = pd.DataFrame({k: mm[k].astype(int) for k in mask_cols if k != "full"}, index=monthly.index)
    MM.index.name = "month"

    for d in ("masks", "checks"):
        os.makedirs(os.path.join(HERE, d), exist_ok=True)
    w = dict(index=False, float_format="%.6g", lineterminator="\n")
    R.to_csv(os.path.join(HERE, "references.csv"), **w)
    C.to_csv(os.path.join(HERE, "covariances.csv"), **w)
    F.to_csv(os.path.join(HERE, "factors.csv"), **w)
    D.to_csv(os.path.join(HERE, "exclusions.csv"), **w)
    me.to_csv(os.path.join(HERE, "mask_events.csv"), **w)
    MD.to_csv(os.path.join(HERE, "masks/daily.csv"), lineterminator="\n", date_format="%Y-%m-%d")
    MW.to_csv(os.path.join(HERE, "masks/weekly.csv"), lineterminator="\n", date_format="%Y-%m-%d")
    MM.to_csv(os.path.join(HERE, "masks/monthly.csv"), lineterminator="\n", date_format="%Y-%m-%d")
    G.to_csv(os.path.join(HERE, "checks/gate.csv"), **w)
    K.to_csv(os.path.join(HERE, "checks/regime_contrast.csv"), **w)
    A.to_csv(os.path.join(HERE, "checks/asynchrony.csv"), **w)
    U.to_csv(os.path.join(HERE, "checks/unlisted_stress.csv"), **w)
    pd.DataFrame(skipped, columns=["reference_id", "periods", "reason"]).to_csv(
        os.path.join(HERE, "checks/not_estimated.csv"), **w)

    write_summary(os.path.join(HERE, "SUMMARY.md"), R, G, K, A, U, skipped, F)

    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-covariance-references/code/build_covariances.py",
                       pandas=pd.__version__, numpy=np.__version__, inputs=dict(sorted(INPUTS.items()))), fh, indent=1)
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

    print(f"references {len(R)} (not estimated: {len(skipped)}); covariance rows {len(C)}; "
          f"gate {', '.join(G.frequency + ' ' + G.result)}; repairs {int(R.nearest_correlation_repair.sum())}; "
          f"unlisted stress episodes {len(U)}")
    if ((G.result != "pass") & G.enforced).any():
        sys.exit("gate failed: stress equity-credit correlation is not materially stronger than calm")


if __name__ == "__main__":
    main()
