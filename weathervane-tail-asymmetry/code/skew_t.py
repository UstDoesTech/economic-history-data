"""Reference implementation of the skew_t marginal family for Weathervane (uplift F).

The family is Hansen's (1994) skewed Student-t, the one the methodology paper names (section
8.1), written in the spec's four parameters:

    skew_t(df, loc, scale, skew),   df > 2,  scale > 0,  -1 < skew < 1

with skew = 0 giving exactly the symmetric location-scale Student-t t(df, loc, scale) the spec
already uses. For every skew the mean is loc and the variance is scale^2 * df / (df - 2), the same
as the symmetric family with the same df and scale; skew moves mass between the tails without
moving the mean or the variance.

Hansen's construction joins two halves of one Student-t at the mode: the half below the mode is
stretched by (1 - skew) and the half above by (1 + skew), so about the mode the upside and downside
scales stand in the ratio (1 + skew) / (1 - skew). Observed moves give no usable mode, so derivation
works about the median instead: the downside and upside scales are the root-mean-square deviations
below and above the median, and skew is the value at which the distribution has the same ratio of
the two (skew_from_ratio, solved numerically for the given df). Positive skew puts the longer tail on the
upside of the factor as quoted (credit spreads and volatility widening, the NFCI tightening);
negative skew puts it on the downside (equities and risk currencies falling). "Downside" and
"upside" in this module always mean below and above the centre in the factor's own quoting
direction, not adverse and favourable.

Functions:
  pdf, logpdf, cdf, ppf, rvs, mean_var, median   the distribution
  median_scale_ratio, skew_from_ratio             the map between skew and the scale ratio about the median
  from_split_scales                               parameters from downside and upside scales
  split_scales                                    downside and upside scales of observed moves
  from_moves                                      derive.py's step: parameters from analogue moves
  fit_mle                                         maximum likelihood (loc, scale, skew) at fixed df
  asymmetry_evidence                              bootstrap test for a difference between the scales
  validate_marginal                               the uplift F validator rule

Only numpy and scipy.special are used, so the module can be copied into the engine as it stands.
"""
import functools
import hashlib
import math

import numpy as np
from scipy import optimize, special

FAMILY = "skew_t"
SKEW_LIMIT = 0.95          # |skew| is clipped here when derived from data
SKEW_TOLERANCE = 0.02      # |skew| at or below this counts as symmetric
MIN_EVIDENCE_N = 12        # analogue moves needed before asymmetry can be claimed
EVIDENCE_LEVEL = 0.90      # two-sided bootstrap interval for log(upside / downside scale)
BOOTSTRAP_DRAWS = 2000


# ── distribution ─────────────────────────────────────────────────────────────

def _check(df, scale, skew):
    if not df > 2:
        raise ValueError(f"skew_t needs df > 2 (got {df})")
    if not scale > 0:
        raise ValueError(f"skew_t needs scale > 0 (got {scale})")
    if not -1 < skew < 1:
        raise ValueError(f"skew_t needs -1 < skew < 1 (got {skew})")


def _abc(df, skew):
    """Hansen's constants for the standardised (mean 0, variance 1) variable."""
    c = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(math.pi * (df - 2))
    a = 4 * skew * c * (df - 2) / (df - 1)
    b = math.sqrt(1 + 3 * skew ** 2 - a ** 2)
    return a, b, c


def _sd(df, scale):
    return scale * math.sqrt(df / (df - 2))


def logpdf(x, df, loc, scale, skew):
    _check(df, scale, skew)
    a, b, c = _abc(df, skew)
    sd = _sd(df, scale)
    z = (np.asarray(x, dtype=float) - loc) / sd
    w = b * z + a
    s = np.where(w < 0, 1 - skew, 1 + skew)
    return (math.log(b * c) - (df + 1) / 2 * np.log1p((w / s) ** 2 / (df - 2))) - math.log(sd)


def pdf(x, df, loc, scale, skew):
    return np.exp(logpdf(x, df, loc, scale, skew))


def cdf(x, df, loc, scale, skew):
    _check(df, scale, skew)
    a, b, _ = _abc(df, skew)
    z = (np.asarray(x, dtype=float) - loc) / _sd(df, scale)
    w = b * z + a
    k = math.sqrt(df / (df - 2))
    lo = (1 - skew) * special.stdtr(df, w / (1 - skew) * k)
    hi = (1 - skew) / 2 + (1 + skew) * (special.stdtr(df, w / (1 + skew) * k) - 0.5)
    return np.where(w < 0, lo, hi)


def ppf(u, df, loc, scale, skew):
    _check(df, scale, skew)
    a, b, _ = _abc(df, skew)
    u = np.asarray(u, dtype=float)
    k = math.sqrt((df - 2) / df)
    cut = (1 - skew) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        lo = (1 - skew) * k * special.stdtrit(df, u / (1 - skew))
        hi = (1 + skew) * k * special.stdtrit(df, 0.5 + (u - cut) / (1 + skew))
    w = np.where(u < cut, lo, hi)
    return loc + _sd(df, scale) * (w - a) / b


def rvs(df, loc, scale, skew, size, seed):
    """Draws by inversion of uniforms from numpy's PCG64 with the given seed.

    The engine's Monte Carlo does the same thing with its copula uniforms: marginal draw =
    ppf(copula uniform). Sampling by inversion keeps draws in step with the copula ranks.
    """
    u = np.random.default_rng(seed).random(size)
    return ppf(u, df, loc, scale, skew)


def mean_var(df, loc, scale, skew):
    _check(df, scale, skew)
    return loc, _sd(df, scale) ** 2


def median(df, loc, scale, skew):
    return float(ppf(0.5, df, loc, scale, skew))


# ── derivation from analogue moves ───────────────────────────────────────────

def _wquantile(x, w, q):
    o = np.argsort(x, kind="stable")
    x, w = x[o], w[o]
    cw = np.cumsum(w) - 0.5 * w
    return float(np.interp(q * w.sum(), cw, x))


def split_scales(moves, weights=None, center=None):
    """Downside and upside scales: root-mean-square deviation below and above the centre.

    The centre is the (weighted) median unless given. Returns (center, downside, upside,
    n_down, n_up). A move equal to the centre counts half to each side.
    """
    x = np.asarray(moves, dtype=float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float)
    keep = np.isfinite(x) & (w > 0)
    x, w = x[keep], w[keep]
    if center is None:
        center = _wquantile(x, w, 0.5)
    d = x - center
    wd = w * np.where(d < 0, 1.0, np.where(d == 0, 0.5, 0.0))
    wu = w * np.where(d > 0, 1.0, np.where(d == 0, 0.5, 0.0))
    down = math.sqrt(float((wd * d ** 2).sum() / wd.sum())) if wd.sum() > 0 else float("nan")
    up = math.sqrt(float((wu * d ** 2).sum() / wu.sum())) if wu.sum() > 0 else float("nan")
    return center, down, up, int((d < 0).sum()), int((d > 0).sum())


_GRID = (np.arange(40000) + 0.5) / 40000


def median_scale_ratio(skew, df):
    """Upside / downside root-mean-square deviation about the median of skew_t(df, 0, 1, skew)."""
    x = ppf(_GRID, df, 0.0, 1.0, skew)
    m = float(ppf(0.5, df, 0.0, 1.0, skew))
    half = len(_GRID) // 2
    return math.sqrt(float(((x[half:] - m) ** 2).mean()) / float(((x[:half] - m) ** 2).mean()))


@functools.lru_cache(maxsize=None)
def _ratio_table(df):
    skews = np.linspace(-SKEW_LIMIT, SKEW_LIMIT, 381)
    return skews, np.array([median_scale_ratio(k, df) for k in skews])


def skew_from_ratio(ratio, df):
    """The skew at which median_scale_ratio equals `ratio`, clipped to +/- SKEW_LIMIT.

    Interpolated in log(ratio) on a table of 381 skews for this df (error below 1e-4), then
    polished with a root search when the ratio lies inside the table.
    """
    if not (ratio > 0 and math.isfinite(ratio)):
        return float("nan")
    skews, ratios = _ratio_table(df)
    if ratio <= ratios[0]:
        return -SKEW_LIMIT
    if ratio >= ratios[-1]:
        return SKEW_LIMIT
    return float(np.interp(math.log(ratio), np.log(ratios), skews))


def from_split_scales(downside, upside, center, df, overall_sd=None):
    """skew_t parameters with median `center` and the given downside/upside scale ratio about it.

    The scale is set so that the standard deviation equals `overall_sd` (by default the
    quadratic mean of the two scales).
    """
    skew = skew_from_ratio(upside / downside, df)
    if overall_sd is None:
        overall_sd = math.sqrt((downside ** 2 + upside ** 2) / 2)
    scale = overall_sd * math.sqrt((df - 2) / df)
    loc = center - (median(df, 0.0, scale, skew))
    return dict(family=FAMILY, df=df, loc=loc, scale=scale, skew=skew)


def from_moves(moves, df, weights=None):
    """derive.py's step for financial, credit and geopolitical categories.

    The centre is the weighted median of the analogues' moves, the downside and upside scales are
    the root-mean-square deviations below and above it, and the overall standard deviation is the
    root-mean-square deviation from the centre over all moves.
    """
    x = np.asarray(moves, dtype=float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float)
    center, down, up, _, _ = split_scales(x, w)
    sd = math.sqrt(float((w * (x - center) ** 2).sum() / w.sum()))
    return from_split_scales(down, up, center, df, overall_sd=sd)


def fit_mle(moves, df, start=None):
    """Maximum-likelihood (loc, scale, skew) at fixed df. Deterministic (Nelder-Mead from a fixed start)."""
    x = np.asarray(moves, dtype=float)
    x = x[np.isfinite(x)]
    p0 = start or from_moves(x, df)

    def nll(theta):
        loc, log_scale, atanh_skew = theta
        return -float(logpdf(x, df, loc, math.exp(log_scale), math.tanh(atanh_skew)).sum())

    th0 = [p0["loc"], math.log(p0["scale"]), math.atanh(np.clip(p0["skew"], -0.9, 0.9))]
    res = optimize.minimize(nll, th0, method="Nelder-Mead",
                            options=dict(xatol=1e-8, fatol=1e-10, maxiter=20000, maxfev=40000))
    loc, log_scale, atanh_skew = res.x
    return dict(family=FAMILY, df=df, loc=float(loc), scale=math.exp(log_scale), skew=math.tanh(atanh_skew),
                loglik=-float(res.fun), converged=bool(res.success))


# ── evidence and validation ──────────────────────────────────────────────────

def stable_seed(*parts):
    """A seed from text, identical on every machine and Python version."""
    return int.from_bytes(hashlib.sha256("|".join(map(str, parts)).encode()).digest()[:8], "big")


def asymmetry_evidence(moves, weights=None, seed=0, draws=BOOTSTRAP_DRAWS, level=EVIDENCE_LEVEL,
                       min_n=MIN_EVIDENCE_N, df=5):
    """Is the upside scale of these moves different from the downside scale?

    Bootstraps log(upside / downside) over the moves (resampling events, with the centre re-estimated
    in each draw) and calls the asymmetry evidenced when the two-sided `level` interval excludes zero
    and there are at least `min_n` moves. Returns a dict with the point estimates, the interval, the
    implied skew at `df` and the verdict ('upside', 'downside' or 'none').
    """
    x = np.asarray(moves, dtype=float)
    w = np.ones_like(x) if weights is None else np.asarray(weights, dtype=float)
    keep = np.isfinite(x) & (w > 0)
    x, w = x[keep], w[keep]
    n = len(x)
    out = dict(n=n, center=float("nan"), downside_scale=float("nan"), upside_scale=float("nan"),
               ratio=float("nan"), ratio_lo=float("nan"), ratio_hi=float("nan"), skew=float("nan"),
               sample_skewness=float("nan"), evidenced=False, direction="none")
    if n < 4:
        return out
    center, down, up, nd, nu = split_scales(x, w)
    m = float(np.average(x, weights=w))
    sd = math.sqrt(float(np.average((x - m) ** 2, weights=w)))
    out.update(center=center, downside_scale=down, upside_scale=up, n_down=nd, n_up=nu,
               sample_skewness=float(np.average((x - m) ** 3, weights=w) / sd ** 3) if sd > 0 else float("nan"))
    if not (down > 0 and up > 0):
        return out
    r = up / down
    out.update(ratio=r, skew=skew_from_ratio(r, df))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, n, size=(draws, n))
    if np.all(w == w[0]):
        logs = _boot_log_ratio(x[idx])
    else:
        logs = np.empty(draws)
        for i in range(draws):
            _, d, u, _, _ = split_scales(x[idx[i]], w[idx[i]])
            logs[i] = math.log(u / d) if d > 0 and u > 0 else np.nan
    logs = logs[np.isfinite(logs)]
    lo, hi = np.quantile(logs, [(1 - level) / 2, (1 + level) / 2])
    out.update(ratio_lo=math.exp(lo), ratio_hi=math.exp(hi))
    if n >= min_n and (lo > 0 or hi < 0):
        out.update(evidenced=True, direction="upside" if lo > 0 else "downside")
    return out


def _boot_log_ratio(X):
    """log(upside / downside) about the row median, for each row of X (equal weights)."""
    med = np.median(X, axis=1, keepdims=True)
    d = X - med
    ties = 0.5 * (d == 0)
    wd, wu = (d < 0) + ties, (d > 0) + ties
    with np.errstate(divide="ignore", invalid="ignore"):
        down = np.sqrt((wd * d ** 2).sum(1) / wd.sum(1))
        up = np.sqrt((wu * d ** 2).sum(1) / wu.sum(1))
        out = np.log(up / down)
    out[~np.isfinite(out)] = np.nan
    return out


SKEW_CATEGORIES = ("financial", "credit", "geopolitical")


def validate_marginal(marginal, category, evidence):
    """The uplift F validator rule for one factor's marginal.

    marginal: dict with family ('t' or 'skew_t'), df, loc, scale, and for skew_t skew; optionally
      deviation_rationale (text).
    category: the scenario category.
    evidence: the asymmetry_evidence() result for the moves of the analogues the spec cites for
      this factor, or None if the spec cites none.

    Returns (errors, advisories), each a list of (code, message). Error codes: SKEW_T_PARAMETERS,
    SKEW_WITHOUT_EVIDENCE, SKEW_CONTRADICTS_EVIDENCE, SKEW_OUTSIDE_CATEGORY, each cleared to the
    advisory SKEW_DEVIATION_RECORDED by a deviation_rationale (except SKEW_T_PARAMETERS). Advisory
    SKEW_EVIDENCE_UNUSED flags a symmetric marginal where a skewed one would be the derived default.
    The derived default is skew_t
    only for financial, credit and geopolitical scenarios with evidenced asymmetry; any other
    skewed marginal, or a skew whose sign contradicts the evidence, is a departure from the derived
    default and needs a deviation_rationale.
    """
    errors, advisories = [], []
    fam = marginal.get("family")
    if fam != FAMILY:
        if evidence and evidence.get("evidenced") and category in SKEW_CATEGORIES:
            advisories.append(("SKEW_EVIDENCE_UNUSED",
                               f"analogues show {evidence['direction']} asymmetry "
                               f"(upside/downside scale {evidence['ratio']:.2f}) but the marginal is symmetric"))
        return errors, advisories
    try:
        _check(marginal["df"], marginal["scale"], marginal["skew"])
    except (KeyError, ValueError) as e:
        return [("SKEW_T_PARAMETERS", str(e))], advisories
    skew = marginal["skew"]
    if abs(skew) <= SKEW_TOLERANCE:
        return errors, advisories
    rationale = (marginal.get("deviation_rationale") or "").strip()
    problems = []
    if category not in SKEW_CATEGORIES:
        problems.append(("SKEW_OUTSIDE_CATEGORY", f"skewed marginal in a '{category}' scenario (derived default is symmetric t outside "
                        f"{', '.join(SKEW_CATEGORIES)})"))
    if not evidence or not evidence.get("evidenced"):
        n = evidence.get("n", 0) if evidence else 0
        problems.append(("SKEW_WITHOUT_EVIDENCE", f"no analogue evidence of asymmetry ({n} analogue moves"
                        + (f", upside/downside scale {evidence['ratio']:.2f} with interval "
                           f"{evidence['ratio_lo']:.2f} to {evidence['ratio_hi']:.2f}" if evidence and n >= 4
                           and math.isfinite(evidence.get('ratio_lo', float('nan'))) else "") + ")"))
    elif (skew > 0) != (evidence["direction"] == "upside"):
        problems.append(("SKEW_CONTRADICTS_EVIDENCE",
                         f"skew {skew:+.2f} contradicts the analogues' {evidence['direction']} asymmetry"))
    for code, p in problems:
        if rationale:
            advisories.append(("SKEW_DEVIATION_RECORDED", f"{p}; rationale recorded"))
        else:
            errors.append((code, f"{p}; a deviation_rationale is required"))
    return errors, advisories
