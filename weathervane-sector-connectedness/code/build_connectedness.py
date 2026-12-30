#!/usr/bin/env python3
"""Build sector connectedness (net directional spillovers) for the Weathervane resilience lens.

Method (Diebold and Yilmaz 2012, 2014, with exogenous controls as in Nguyen, Chevapatrakul and
Mateut 2022): a VARX(1) on daily sector excess returns,

    y_t = c + A y_{t-1} + B x_t + e_t,

estimated by OLS, with x_t the daily changes in the 3-month Treasury yield, the term spread
(10-year minus 3-month), the Moody's Baa-Aaa spread and the log broad dollar index. The
generalized (Pesaran-Shin) forecast-error variance decomposition at a 10-day horizon gives
theta_ij, the share of sector i's forecast-error variance due to shocks to sector j; rows are
normalised to sum to one. FROM_i is the row sum off the diagonal, TO_j the column sum off the
diagonal, NET = TO - FROM, and the total spillover is the mean of FROM. All in percent.

Inputs:
  kenneth-french-data-library: 49- and 12-industry daily value-weighted returns, the 49-industry
    monthly number of firms and average firm size (for sector weights), and the daily
    risk-free rate.
  weathervane-factor-panel/daily/levels_*.csv: RATE_US_3M, RATE_US_10Y, CR_US_BAA_AAA,
    FX_USD_BROAD.
  sectors.yaml: the two sector grains and the published results used by the replication check.

Outputs (in this folder):
  returns/sectors14_daily.csv, returns/industry12_daily.csv  daily excess returns, percent
  connectedness/<grain>_<window>.csv   connectedness tables (pairwise, FROM, TO, NET, total)
  net_roles.csv        one row per sector and grain: the lens annotation, with dated windows
  rolling/<grain>_rolling.csv  200-session windows stepped every 5 sessions: TO, FROM, NET per
                       sector and the total spillover, by window end date
  checks/replication.csv  the 2005-2020 estimate against the published table, and the gate
  SUMMARY.md, BUILD_INFO.json, MANIFEST.csv

The replication gate (uplift J, WS2) fails the build when, on 3 January 2005 to 31 December 2020,
manufacturing, professional services and wholesale are not the three largest transmitters (TO
others) or agriculture is not the smallest. Usage: python weathervane-sector-connectedness/code/build_connectedness.py
"""
import csv, hashlib, io, json, os, sys, zipfile

import numpy as np
import pandas as pd
import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
FF = os.path.join(ROOT, "kenneth-french-data-library")
PANEL = os.path.join(ROOT, "weathervane-factor-panel", "daily")

H = 10              # forecast horizon, sessions
ROLL = 200          # rolling window, sessions
STEP = 5            # rolling step, sessions
ROLE_YEARS = 3      # trailing window for the lens role
ROLL_START = "1987-01-01"   # first rolling window start (all controls exist from 1986)
REPLICATION = ("2005-01-03", "2020-12-31")

INPUTS = {}


def track(path):
    rel = os.path.relpath(path, ROOT)
    if rel not in INPUTS:
        INPUTS[rel] = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return path


# ── data ─────────────────────────────────────────────────────────────────────

def ff_section(zip_name, title, freq="daily"):
    """One table of a Ken French CSV inside a zip, as a DataFrame indexed by date."""
    with zipfile.ZipFile(track(os.path.join(FF, zip_name))) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.strip() == title)
    header = [h.strip() for h in lines[start + 1].split(",")]
    rows = []
    for l in lines[start + 2:]:
        if not l.strip() or not l.strip()[0].isdigit():
            break
        rows.append([x.strip() for x in l.split(",")])
    df = pd.DataFrame(rows, columns=["date"] + header[1:])
    fmt = "%Y%m%d" if freq == "daily" else "%Y%m"
    df.index = pd.to_datetime(df.pop("date"), format=fmt)
    df = df.apply(pd.to_numeric, errors="coerce")
    return df.mask(df <= -99.99)


def ff_factors():
    with zipfile.ZipFile(track(os.path.join(FF, "F-F_Research_Data_Factors_daily_CSV.zip"))) as z:
        text = z.read(z.namelist()[0]).decode("latin-1")
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith(",Mkt-RF"))
    rows = []
    for l in lines[start + 1:]:
        if not l.strip() or not l.strip()[0].isdigit():
            break
        rows.append([x.strip() for x in l.split(",")])
    df = pd.DataFrame(rows, columns=["date", "MktRF", "SMB", "HML", "RF"])
    df.index = pd.to_datetime(df.pop("date"), format="%Y%m%d")
    return df.apply(pd.to_numeric)


def sector_returns(cfg):
    """Daily excess returns (percent) for the 14 sectors and the 12 industries."""
    rf = ff_factors()["RF"]
    vw49 = ff_section("49_Industry_Portfolios_daily_CSV.zip", "Average Value Weighted Returns -- Daily")
    nf = ff_section("49_Industry_Portfolios_CSV.zip", "Number of Firms in Portfolios", "monthly")
    size = ff_section("49_Industry_Portfolios_CSV.zip", "Average Firm Size", "monthly")
    cap = (nf * size)                                   # market cap at month end, $m
    # weights for the days of month m: market cap at the end of month m-1
    cap.index = cap.index + pd.offsets.MonthBegin(1)    # 1926-07 end -> applies from 1926-08-01
    w = cap.reindex(vw49.index, method="ffill")
    out = {}
    for code, spec in cfg["sectors14"].items():
        cols = spec["ff49"]
        r, wt = vw49[cols], w[cols].where(vw49[cols].notna())
        out[code] = (r * wt).sum(axis=1, min_count=1) / wt.sum(axis=1, min_count=1)
    s14 = pd.DataFrame(out).sub(rf.reindex(vw49.index), axis=0)
    vw12 = ff_section("12_Industry_Portfolios_daily_CSV.zip", "Average Value Weighted Returns -- Daily")
    i12 = vw12[list(cfg["industry12"])].sub(rf.reindex(vw12.index), axis=0)
    return s14.dropna(), i12.dropna()


def controls():
    frames = []
    for f in sorted(os.listdir(PANEL)):
        if f.startswith("levels_"):
            frames.append(pd.read_csv(track(os.path.join(PANEL, f)), index_col=0, parse_dates=True,
                                      usecols=["date", "RATE_US_3M", "RATE_US_10Y", "CR_US_BAA_AAA",
                                               "FX_USD_BROAD"]))
    lv = pd.concat(frames).sort_index()
    lv = lv[~lv.index.duplicated(keep="last")]
    x = pd.DataFrame({
        "d_rate_3m": lv.RATE_US_3M,
        "d_term": lv.RATE_US_10Y - lv.RATE_US_3M,
        "d_credit": lv.CR_US_BAA_AAA,
        "d_log_usd": np.log(lv.FX_USD_BROAD),
    })
    return x


def align(y, x):
    """Sector returns with same-day control changes; control levels carried over market holidays."""
    xl = x.reindex(x.index.union(y.index)).ffill().reindex(y.index)
    dx = xl.diff()
    d = pd.concat([y, dx], axis=1).dropna()
    return d[y.columns], d[dx.columns]


# ── connectedness ────────────────────────────────────────────────────────────

def varx_gfevd(y, x, h=H):
    """Row-normalised generalized FEVD (percent) of a VARX(1)."""
    Y = y.values[1:]
    Z = np.column_stack([np.ones(len(Y)), y.values[:-1], x.values[1:]])
    coef, *_ = np.linalg.lstsq(Z, Y, rcond=None)
    n = y.shape[1]
    A = coef[1:1 + n].T
    E = Y - Z @ coef
    S = E.T @ E / (len(Y) - Z.shape[1])
    psi = [np.eye(n)]
    for _ in range(1, h):
        psi.append(A @ psi[-1])
    num = np.zeros((n, n))
    den = np.zeros(n)
    sd = np.diag(S)
    for P in psi:
        PS = P @ S
        num += PS ** 2
        den += np.einsum("ij,ij->i", PS, P)
    theta = (num / sd[None, :]) / den[:, None]
    return 100 * theta / theta.sum(axis=1, keepdims=True)


def summarise(theta, names):
    off = theta - np.diag(np.diag(theta))
    frm, to = off.sum(axis=1), off.sum(axis=0)
    return pd.DataFrame({"sector": names, "own": np.diag(theta), "from_others": frm, "to_others": to,
                         "net": to - frm}), float(frm.mean())


def table(y, x, start, end):
    ys, xs = y.loc[start:end], x.loc[start:end]
    theta = varx_gfevd(ys, xs)
    s, total = summarise(theta, list(y.columns))
    pair = pd.DataFrame(theta, index=y.columns, columns=y.columns)
    return pair, s, total, ys.index[0].date(), ys.index[-1].date(), len(ys)


def write_table(path, pair, s, total, start, end, n):
    out = pair.copy()
    out.insert(0, "receiver", out.index)
    out["from_others"] = s.from_others.values
    to = pd.DataFrame([["to_others"] + list(s.to_others) + [total]], columns=out.columns)
    net = pd.DataFrame([["net"] + list(s.net) + [np.nan]], columns=out.columns)
    out = pd.concat([out, to, net], ignore_index=True)
    with open(path, "w", newline="") as fh:
        fh.write(f"# window {start} to {end}, {n} sessions; VARX(1), generalized FEVD, horizon {H}; "
                 f"rows: receiving sector, columns: transmitting sector, percent; total spillover {total:.2f}\n")
        out.to_csv(fh, index=False, float_format="%.4f", lineterminator="\n")


def rolling(y, x):
    ys, xs = y.loc[ROLL_START:], x.loc[ROLL_START:]
    rows = []
    for end in range(ROLL, len(ys) + 1, STEP):
        s, total = summarise(varx_gfevd(ys.iloc[end - ROLL:end], xs.iloc[end - ROLL:end]), list(y.columns))
        rec = dict(window_start=ys.index[end - ROLL].date(), window_end=ys.index[end - 1].date(),
                   total_spillover=total)
        for r in s.itertuples():
            rec[f"{r.sector}_to"], rec[f"{r.sector}_from"], rec[f"{r.sector}_net"] = r.to_others, r.from_others, r.net
        rows.append(rec)
    if (len(ys) - ROLL) % STEP:   # always include the latest window
        end = len(ys)
        s, total = summarise(varx_gfevd(ys.iloc[end - ROLL:], xs.iloc[end - ROLL:]), list(y.columns))
        rec = dict(window_start=ys.index[end - ROLL].date(), window_end=ys.index[-1].date(), total_spillover=total)
        for r in s.itertuples():
            rec[f"{r.sector}_to"], rec[f"{r.sector}_from"], rec[f"{r.sector}_net"] = r.to_others, r.from_others, r.net
        rows.append(rec)
    return pd.DataFrame(rows)


def roles(grain, names, labels, y, x, roll):
    end = y.index[-1]
    start = end - pd.DateOffset(years=ROLE_YEARS)
    pair, s, total, ws, we, n = table(y, x, start, end)
    recent = roll[pd.to_datetime(roll.window_end) > start]
    last = roll.iloc[-1]
    out = []
    for r in s.itertuples():
        nets = recent[f"{r.sector}_net"]
        role = "net transmitter" if r.net > 0 else "net receiver"
        same = float((np.sign(nets) == np.sign(r.net)).mean())
        out.append(dict(grain=grain, sector=r.sector, sector_name=labels[r.sector], role=role,
                        net=r.net, to_others=r.to_others, from_others=r.from_others,
                        window_start=ws, window_end=we, window_sessions=n,
                        share_of_rolling_windows_same_sign=same, rolling_windows=len(nets),
                        latest_200_net=float(last[f"{r.sector}_net"]),
                        latest_200_window_start=last.window_start, latest_200_window_end=last.window_end,
                        stability="stable" if same >= 0.8 else ("mixed" if same >= 0.6 else "unstable")))
    return pd.DataFrame(out), (pair, s, total, ws, we, n)


# ── main ─────────────────────────────────────────────────────────────────────

def main():
    cfg = yaml.safe_load(open(track(os.path.join(HERE, "sectors.yaml"))))
    s14, i12 = sector_returns(cfg)
    x = controls()
    for d in ("returns", "connectedness", "rolling", "checks"):
        os.makedirs(os.path.join(HERE, d), exist_ok=True)
    s14.round(6).to_csv(os.path.join(HERE, "returns", "sectors14_daily.csv"), index_label="date",
                        float_format="%.6f", lineterminator="\n")
    i12.round(6).to_csv(os.path.join(HERE, "returns", "industry12_daily.csv"), index_label="date",
                        float_format="%.6f", lineterminator="\n")

    labels14 = {k: v["name"] for k, v in cfg["sectors14"].items()}
    labels12 = cfg["industry12"]
    all_roles, summary_tables = [], {}
    for grain, y, labels in (("sectors14", s14, labels14), ("industry12", i12, labels12)):
        y, xg = align(y, x)
        roll = rolling(y, xg)
        roll.to_csv(os.path.join(HERE, "rolling", f"{grain}_rolling.csv"), index=False,
                    float_format="%.4f", lineterminator="\n")
        r, (pair, s, total, ws, we, n) = roles(grain, list(y.columns), labels, y, xg, roll)
        all_roles.append(r)
        write_table(os.path.join(HERE, "connectedness", f"{grain}_trailing_{ROLE_YEARS}y.csv"),
                    pair, s, total, ws, we, n)
        lp, ls, lt, lws, lwe, ln = table(y, xg, y.index[-ROLL], y.index[-1])
        write_table(os.path.join(HERE, "connectedness", f"{grain}_latest_{ROLL}d.csv"), lp, ls, lt, lws, lwe, ln)
        fp, fs, ft, fws, fwe, fn = table(y, xg, ROLL_START, y.index[-1])
        write_table(os.path.join(HERE, "connectedness", f"{grain}_since_1987.csv"), fp, fs, ft, fws, fwe, fn)
        summary_tables[grain] = dict(trailing=(s, total, ws, we), latest=(ls, lt, lws, lwe),
                                     since=(fs, ft, fws, fwe), roll=roll)
        if grain == "sectors14":
            rp, rs, rt, rws, rwe, rn = table(y, xg, *REPLICATION)
            write_table(os.path.join(HERE, "connectedness", "sectors14_2005_2020.csv"), rp, rs, rt, rws, rwe, rn)
            rep = replication(rs, rt, cfg["published_2005_2020"], rws, rwe, rn)
            sub = subperiods(y, xg, cfg["published_subperiods"])
    roles_df = pd.concat(all_roles, ignore_index=True)
    roles_df.to_csv(os.path.join(HERE, "net_roles.csv"), index=False, float_format="%.4f", lineterminator="\n")
    rep_df, gate_ok, gate_msgs = rep
    rep_df.to_csv(os.path.join(HERE, "checks", "replication.csv"), index=False, float_format="%.4f",
                  lineterminator="\n")
    sub.to_csv(os.path.join(HERE, "checks", "replication_subperiods.csv"), index=False, float_format="%.4f",
               lineterminator="\n")
    write_summary(roles_df, summary_tables, rep_df, gate_ok, gate_msgs, rep, sub)
    finish()
    print(f"sectors14 {len(s14)} days, industry12 {len(i12)} days; replication gate "
          f"{'pass' if gate_ok else 'FAIL'}: " + "; ".join(gate_msgs))
    if not gate_ok:
        sys.exit(1)


def replication(s, total, pub, ws, we, n):
    df = s.set_index("sector")[["to_others", "from_others", "net"]].copy()
    df["published_to_others"] = pd.Series(pub["to_others"])
    df["published_net"] = pd.Series(pub["net"])
    df["rank_to"] = df.to_others.rank(ascending=False).astype(int)
    df["published_rank_to"] = df.published_to_others.rank(ascending=False).astype(int)
    df["rank_net"] = df.net.rank(ascending=False).astype(int)
    df["published_rank_net"] = df.published_net.rank(ascending=False).astype(int)
    df["sign_net_agrees"] = np.sign(df.net) == np.sign(df.published_net)
    top3 = set(df.to_others.nlargest(3).index)
    smallest = df.to_others.idxmin()
    ok1 = top3 == set(pub["top_transmitters"])
    ok2 = smallest == pub["smallest_transmitter"]
    rho_to = df[["to_others", "published_to_others"]].corr(method="spearman").iloc[0, 1]
    rho_net = df[["net", "published_net"]].corr(method="spearman").iloc[0, 1]
    msgs = [f"three largest transmitters {sorted(top3)} (published {sorted(pub['top_transmitters'])}): "
            f"{'pass' if ok1 else 'fail'}",
            f"smallest transmitter {smallest} (published {pub['smallest_transmitter']}): {'pass' if ok2 else 'fail'}",
            f"Spearman TO {rho_to:.2f}, NET {rho_net:.2f}; total spillover {total:.1f} (published {pub['total_spillover']})",
            f"NET sign agrees for {int(df.sign_net_agrees.sum())} of {len(df)}"]
    out = df.reset_index()
    out.insert(1, "window", f"{ws} to {we} ({n} sessions)")
    return out, ok1 and ok2, msgs


def subperiods(y, x, pubs):
    rows = []
    for p in pubs:
        _, s, total, ws, we, n = table(y, x, p["start"], p["end"])
        for r in s.itertuples():
            pn = p["net"][r.sector]
            rows.append(dict(period=f"{p['start']} to {p['end']}", sessions=n, sector=r.sector, net=r.net,
                             published_net=pn, sign_agrees=bool(np.sign(r.net) == np.sign(pn)),
                             total_spillover=total, published_total_spillover=p["total_spillover"]))
    return pd.DataFrame(rows)


def fmt(v):
    return f"{v:.1f}"


def write_summary(roles_df, tables, rep_df, gate_ok, gate_msgs, rep, sub):
    lines = ["# Sector connectedness: current build", "",
             "Generated by `code/build_connectedness.py` on every build. The README explains the method; "
             "this file gives the figures.", ""]
    lines += ["## Replication of Nguyen, Chevapatrakul and Mateut (2022), 2005-2020", "",
              f"Gate: **{'pass' if gate_ok else 'FAIL'}**.", ""] + [f"- {m}" for m in gate_msgs] + [""]
    lines += ["| sector | TO | published TO | NET | published NET |", "|---|---|---|---|---|"]
    for r in rep_df.sort_values("published_to_others", ascending=False).itertuples():
        lines.append(f"| {r.sector} | {fmt(r.to_others)} | {fmt(r.published_to_others)} | {fmt(r.net)} | "
                     f"{fmt(r.published_net)} |")
    lines += ["", "Sub-periods (Table 6 of the paper; reported, not gated):", "",
              "| period | total | published total | NET signs agreeing | Spearman NET |", "|---|---|---|---|---|"]
    for per, g in sub.groupby("period", sort=False):
        rho = g[["net", "published_net"]].corr(method="spearman").iloc[0, 1]
        lines.append(f"| {per} | {fmt(g.total_spillover.iloc[0])} | {fmt(g.published_total_spillover.iloc[0])} | "
                     f"{int(g.sign_agrees.sum())} of {len(g)} | {rho:.2f} |")
    lines.append("")
    for grain, t in tables.items():
        s, total, ws, we = t["trailing"]
        ls, lt, lws, lwe = t["latest"]
        lines += [f"## {grain}", "",
                  f"Trailing {ROLE_YEARS} years ({ws} to {we}): total spillover {total:.1f}. "
                  f"Latest {ROLL} sessions ({lws} to {lwe}): total spillover {lt:.1f}.", "",
                  "| sector | role | NET (3y) | stability | NET (latest 200) |", "|---|---|---|---|---|"]
        g = roles_df[roles_df.grain == grain].sort_values("net", ascending=False)
        for r in g.itertuples():
            lines.append(f"| {r.sector} | {r.role} | {fmt(r.net)} | {r.stability} "
                         f"({r.share_of_rolling_windows_same_sign:.0%}) | {fmt(r.latest_200_net)} |")
        lines.append("")
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(lines))


def finish():
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-sector-connectedness/code/build_connectedness.py",
                       pandas=pd.__version__, numpy=np.__version__, horizon=H, rolling_window=ROLL,
                       rolling_step=STEP, role_years=ROLE_YEARS, inputs=dict(sorted(INPUTS.items()))),
                  fh, indent=1, sort_keys=True)
        fh.write("\n")
    rows = []
    for dp, _, fs in os.walk(HERE):
        if os.path.relpath(dp, HERE).startswith("code"):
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
