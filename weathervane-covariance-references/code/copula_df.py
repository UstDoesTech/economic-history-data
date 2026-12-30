"""Degrees of freedom of the t copula, estimated from a reference sample (uplift A, addendum v0.7 open item 3).

The engine couples factor marginals with a t copula whose degrees of freedom nu set how often factors
are extreme together (tail dependence). For a reference sample, nu is estimated by pairwise composite
likelihood over a fixed set of core factors:

  for each pair with at least MIN_PAIR_OBS joint observations in the sample:
    pseudo-observations u = rank / (n + 1) of each factor's daily changes,
    correlation rho = sin(pi tau / 2) from Kendall's tau,
  nu maximises the sum over pairs of the bivariate t-copula log density (rho held fixed).

nu is searched on log scale between NU_MIN and NU_MAX by a bounded scalar minimisation; an estimate
at NU_MAX means the sample shows no more joint extremes than a Gaussian copula would give. The
implied lower-tail dependence for a pair is 2 T_{nu+1}(-sqrt((nu + 1)(1 - rho) / (1 + rho))).
"""
import math

import numpy as np
from scipy import optimize, special, stats

CORE = ["EQ_US", "EQ_EUROPE", "EQ_DEVELOPED", "VOL_US_EQUITY", "CR_US_BAA_10Y", "CR_US_HY_OAS", "RATE_US_2Y",
        "RATE_US_10Y", "RATE_UK_10Y", "FX_USD_BROAD", "FX_EURUSD", "FX_USDJPY", "CM_BRENT", "CM_HENRY_HUB"]
MIN_PAIR_OBS = 250
NU_MIN, NU_MAX = 2.05, 60.0


def _pairs(data, mask, factors):
    x = data.loc[mask[mask].index.intersection(data.index), [f for f in CORE if f in factors and f in data.columns]]
    out = []
    cols = list(x.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            d = x[[a, b]].dropna()
            if len(d) < MIN_PAIR_OBS:
                continue
            u = d.rank(method="average").to_numpy() / (len(d) + 1)
            tau = stats.kendalltau(d[a].to_numpy(), d[b].to_numpy()).statistic
            out.append((a, b, u[:, 0], u[:, 1], float(np.sin(np.pi * tau / 2))))
    return out


def _loglik(nu, pairs):
    total = 0.0
    c2 = special.gammaln((nu + 2) / 2) - special.gammaln(nu / 2) - math.log(nu * math.pi)
    c1 = special.gammaln((nu + 1) / 2) - special.gammaln(nu / 2) - 0.5 * math.log(nu * math.pi)
    for _, _, u1, u2, rho in pairs:
        x1, x2 = special.stdtrit(nu, u1), special.stdtrit(nu, u2)
        r2 = 1 - rho * rho
        q = (x1 * x1 - 2 * rho * x1 * x2 + x2 * x2) / (nu * r2)
        ld2 = c2 - 0.5 * math.log(r2) - (nu + 2) / 2 * np.log1p(q)
        ld1 = 2 * c1 - (nu + 1) / 2 * (np.log1p(x1 * x1 / nu) + np.log1p(x2 * x2 / nu))
        total += float((ld2 - ld1).sum())
    return total


def tail_dependence(nu, rho):
    return 2 * stats.t.cdf(-math.sqrt((nu + 1) * (1 - rho) / (1 + rho)), nu + 1)


def estimate(data, mask, factors):
    """Returns dict(copula_df, copula_df_pairs, copula_df_median_abs_rho, copula_df_tail_dependence)."""
    pairs = _pairs(data, mask, factors)
    if not pairs:
        return dict(copula_df=np.nan, copula_df_pairs=0, copula_df_median_abs_rho=np.nan,
                    copula_df_tail_dependence=np.nan)
    res = optimize.minimize_scalar(lambda ln: -_loglik(math.exp(ln), pairs), bounds=(math.log(NU_MIN), math.log(NU_MAX)),
                                   method="bounded", options=dict(xatol=1e-4))
    nu = float(math.exp(res.x))
    rhos = np.array([p[4] for p in pairs])
    med = float(np.median(np.abs(rhos)))
    return dict(copula_df=nu, copula_df_pairs=len(pairs), copula_df_median_abs_rho=med,
                copula_df_tail_dependence=float(tail_dependence(nu, med)))
