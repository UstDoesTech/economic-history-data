"""Reference implementation of secondary-factor propagation for Weathervane, one primary factor.

Used by the hindcast harness (build_hindcast.py) and written so it can be copied into the engine.
Only numpy and scipy.stats are used.

Inputs: S, a daily covariance (pandas DataFrame indexed by factor); p, the primary factor; s, its
asserted move over the horizon; secs, the secondary factors; h, the horizon in sessions; nu, the
t-copula degrees of freedom.

With Sigma = h x S, the conditional distribution of the secondaries given the primary is a
multivariate t with nu + 1 degrees of freedom, location mu and scale alpha x Sigma_SS.P:

  mu_j      = Sigma_jP / Sigma_PP x s                      conditional mean
  Sigma_jj.P = Sigma_jj - Sigma_jP^2 / Sigma_PP            conditional variance (Gaussian part)
  m         = s^2 / Sigma_PP                               Mahalanobis severity of the primary
  alpha     = (nu + m) / (nu + 1)                          dispersion grows with severity
  rho_j     = Sigma_jP / sqrt(Sigma_jj Sigma_PP)

conditional_joint does the same for several primaries: mu = Sigma_SP Sigma_PP^-1 s, Sigma_SS.P =
Sigma_SS - Sigma_SP Sigma_PP^-1 Sigma_PS, m = s' Sigma_PP^-1 s, alpha = (nu + m) / (nu + p), nu + p degrees
of freedom.

Secondary values for a deterministic case:

  conditional_mean      mu_j. The central estimate.
  severity_matched      uplift A as written in addendum v0.5/v0.6 and the worked example:
                        mu_j + side_j |T^-1_{nu+1}(tau)| sqrt(alpha Sigma_jj.P) |rho_j|, where tau is
                        the primary's severity percentile. Withdrawn in addendum v0.7: the hindcast
                        finds the push unsupported.
  adverse_quantile      uplift A as revised in addendum v0.7: mu_j + side_j T^-1_{nu+1}(q)
                        sqrt(alpha Sigma_jj.P), the conditional q-quantile on the side the
                        conditional mean points to. A stated, testable claim: the realised move
                        should lie beyond it with probability 1 - q.

  band(level)           mu_j +/- T^-1_{nu+1}((1 + level)/2) sqrt(alpha Sigma_jj.P)

side_j is +1 if mu_j >= 0 and -1 otherwise.

claimed_level gives, for a case value, the conditional quantile level it sits at on the side of the
conditional mean, so any case construction can be scored for calibration.
"""
import numpy as np
from scipy import stats


def conditional(S, p, s, secs, h, nu):
    Spp = h * float(S.loc[p, p])
    Sjp = h * S.loc[secs, p].to_numpy(dtype=float)
    Sjj = h * np.diag(S.loc[secs, secs].to_numpy(dtype=float))
    mu = Sjp / Spp * s
    cond = np.maximum(Sjj - Sjp ** 2 / Spp, 0.0)
    m = s ** 2 / Spp
    alpha = (nu + m) / (nu + 1)
    rho = Sjp / np.sqrt(Sjj * Spp)
    return dict(mu=mu, scale=np.sqrt(alpha * cond), m=m, alpha=alpha, rho=rho, dof=nu + 1)


def conditional_joint(S, ps, s, secs, h, nu):
    """As conditional(), with several primary factors ps and their moves s (same order)."""
    s = np.asarray(s, dtype=float)
    Spp = h * S.loc[ps, ps].to_numpy(dtype=float)
    Ssp = h * S.loc[secs, ps].to_numpy(dtype=float)
    Sjj = h * np.diag(S.loc[secs, secs].to_numpy(dtype=float))
    inv = np.linalg.inv(Spp)
    mu = Ssp @ inv @ s
    cond = np.maximum(Sjj - np.einsum("ij,jk,ik->i", Ssp, inv, Ssp), 0.0)
    m = float(s @ inv @ s)
    p = len(ps)
    alpha = (nu + m) / (nu + p)
    return dict(mu=mu, scale=np.sqrt(alpha * cond), m=m, alpha=alpha, rho=np.full(len(secs), np.nan), dof=nu + p)


def side(c):
    """The side the conditional mean points to: +1 above zero, -1 below (+1 when the mean is exactly zero)."""
    return np.where(c["mu"] >= 0, 1.0, -1.0)


def conditional_mean(c):
    return c["mu"]


def severity_matched(c, tau):
    q = abs(stats.t.ppf(tau, c["dof"])) if np.isfinite(tau) else np.nan
    return c["mu"] + side(c) * q * c["scale"] * np.abs(c["rho"])


def adverse_quantile(c, q):
    return c["mu"] + side(c) * stats.t.ppf(q, c["dof"]) * c["scale"]


def band(c, level):
    half = stats.t.ppf((1 + level) / 2, c["dof"]) * c["scale"]
    return c["mu"] - half, c["mu"] + half


def claimed_level(c, value):
    """Conditional quantile level of `value` on the side of the conditional mean (0.5 at the mean)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        z = side(c) * (value - c["mu"]) / c["scale"]
    return stats.t.cdf(z, c["dof"])


def pinball(real, pred, level, side):
    """Quantile loss of `pred` as the `level` quantile on side `side` (+1: upper, -1: lower)."""
    u = side * (real - pred)
    return np.where(u >= 0, level * u, (level - 1) * u)
