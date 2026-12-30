#!/usr/bin/env python3
"""Build the Weathervane factor panel from the raw folders in this repo.

Reads only files already in the repo (FRED/ALFRED, Bank of England, Kenneth
French, Fed EBP, OFR FSI, GPR, EPU, World Bank Pink Sheet, Shiller) and writes
derived time series in Weathervane's conventions:

  daily/levels_<decade>.csv        factor levels, business days
  daily/changes_<decade>.csv       factor changes: log changes for prices,
                                   indices and volatility; changes in
                                   percentage points for yields and spreads
  daily/us_industry12_<decade>.csv log returns of the 12 US industry portfolios
  monthly/levels.csv, monthly/changes.csv   long-history panel (from 1871)
  conditioning/weekly.csv, daily.csv, monthly.csv   stress, uncertainty and
                                   macro series, as published
  conditioning/regime_flags_daily.csv   recession and stress flags by day
  catalogue.csv                    one row per factor: units, convention,
                                   sources, construction, date range
  checks/splices.csv, checks/cross_source.csv   splice and source diagnostics
  BUILD_INFO.json                  SHA-256 of every input file used
  MANIFEST.csv                     size and SHA-256 of every output file

Needs pandas, openpyxl and xlrd. Run from anywhere:
  python weathervane-factor-panel/code/build_panel.py
The output depends only on the input files, so an unchanged input gives an
unchanged output.
"""
import csv, hashlib, io, json, os, re, sys, zipfile
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
INPUTS = {}  # relative path -> sha256, filled as files are read
# Single observations judged to be errors in the source. Dropped when read; listed in
# checks/masked_observations.csv. Add an entry only after checking the raw file.
BAD_PRINTS = {
    "VXEEMCLS": {"2021-04-22": "53.51 between 20.16 and 19.42, with no matching move in other volatility indices"},
}
MASKED = []  # rows for checks/masked_observations.csv
EPU_FILL = {}  # how many days of the daily EPU came from FRED's copy (recorded in BUILD_INFO.json)
FLOAT = "%.10g"


# ───────────────────────────── readers ─────────────────────────────

def _path(rel):
    p = os.path.join(ROOT, rel)
    if rel not in INPUTS:
        INPUTS[rel] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return p


def fred(sid):
    df = pd.read_csv(_path(f"fred-alfred-macro-series/fred/{sid}.csv"), na_values=".")
    s = pd.Series(df.iloc[:, 1].astype(float).values,
                  index=pd.to_datetime(df.iloc[:, 0]), name=sid).dropna()
    for d, why in BAD_PRINTS.get(sid, {}).items():
        d = pd.Timestamp(d)
        if d in s.index:
            if not any(m["series"] == sid and m["date"] == str(d.date()) for m in MASKED):
                MASKED.append(dict(series=sid, date=str(d.date()), raw_value=s[d],
                                   action="observation dropped (level and changes)", reason=why))
            s = s.drop(d)
    return s


def fred_copyright():
    m = pd.read_csv(_path("fred-alfred-macro-series/series_metadata.csv"), dtype=str)
    col = "copyright_in_notes" if "copyright_in_notes" in m else None
    return {r.series_id: (r[col] if col and isinstance(r[col], str) else "")
            for _, r in m.iterrows()}


def boe(code):
    df = pd.read_csv(_path(f"bank-of-england-database-rates-and-fx/{code}.csv"))
    s = pd.Series(pd.to_numeric(df[code], errors="coerce").values,
                  index=pd.to_datetime(df["DATE"], format="%d %b %Y"), name=code)
    return s.dropna()


def french(zipname, table=0):
    """Return one table from a French Data Library zip, in percent, NaN for missing."""
    rel = f"kenneth-french-data-library/{zipname}"
    with zipfile.ZipFile(_path(rel)) as z:
        lines = z.read(z.namelist()[0]).decode("latin1").splitlines()
    tables, cur, header = [], None, None
    for ln in lines:
        cells = [c.strip() for c in ln.split(",")]
        if ln.startswith(",") and len(cells) > 1 and cur is None:
            header, cur = cells[1:], []
        elif cur is not None and re.match(r"^\d{6,8}$", cells[0]):
            cur.append([cells[0]] + cells[1:])
        elif cur is not None:
            if cur:
                tables.append((header, cur))
            cur = None
            if ln.startswith(",") and len(cells) > 1:
                header, cur = cells[1:], []
    if cur:
        tables.append((header, cur))
    header, rows = tables[table]
    d = pd.DataFrame([r[1:] for r in rows], columns=header).apply(pd.to_numeric, errors="coerce")
    d = d.mask(d <= -99.99)
    key = [r[0] for r in rows]
    fmt = "%Y%m%d" if len(key[0]) == 8 else "%Y%m"
    d.index = pd.to_datetime(key, format=fmt)
    return d


def pink_sheet():
    rel = "world-bank-commodity-prices-pink-sheet/CMO-Historical-Data-Monthly.xlsx"
    x = pd.read_excel(_path(rel), sheet_name="Monthly Prices", header=None)
    hdr_row = next(i for i in range(15) if "Crude oil, Brent" in x.iloc[i].astype(str).tolist())
    names = x.iloc[hdr_row].tolist()
    body = x[x.iloc[:, 0].astype(str).str.match(r"^\d{4}M\d{2}$")]
    idx = pd.to_datetime(body.iloc[:, 0].str.replace("M", "-") + "-01")
    out = {}
    for j, n in enumerate(names):
        if isinstance(n, str):
            out[n.strip()] = pd.to_numeric(body.iloc[:, j], errors="coerce").values
    return pd.DataFrame(out, index=idx)


def shiller():
    rel = "shiller-us-stock-housing-and-long-term-data/ie_data.xls"
    x = pd.read_excel(_path(rel), sheet_name="Data", header=None)
    hdr = next(i for i in range(20) if str(x.iloc[i, 0]).strip() == "Date")
    body = x.iloc[hdr + 1:, :8].copy()
    body.columns = ["date", "P", "D", "E", "CPI", "frac", "GS10", "real_price"]
    body = body[pd.to_numeric(body["date"], errors="coerce").notna()]
    # Shiller dates are year.month with October written as .1 (1871.1).
    dt = [f"{int(v)}-{int(round((v - int(v)) * 100)):02d}-01" for v in body["date"].astype(float)]
    body.index = pd.to_datetime(dt)
    return body[["P", "D", "CPI", "GS10"]].apply(pd.to_numeric, errors="coerce")


# ───────────────────────────── factor construction ─────────────────────────────

FACTORS = []  # dicts: id, group, units, convention, level (Series), change (Series), sources, note


def add(fid, group, units, convention, level, sources, note="", change=None):
    level = level.dropna().sort_index()
    explicit = change is not None
    if change is None:
        if convention == "log":
            change = np.log(level).diff()
        else:
            change = level.diff()
    FACTORS.append(dict(id=fid, group=group, units=units, convention=convention,
                        level=level, change=change.dropna(), sources=sources, note=note,
                        explicit_change=explicit))


# The effective fed funds rate is published for every calendar day, so it does not mark sessions.
NOT_A_SESSION_MARKER = {"RATE_US_FED_FUNDS"}


def session_calendar(items):
    """Trading sessions: weekdays on which at least one factor, other than series published every
    calendar day, has an observation; and weekend days on which an equity factor has one (the New
    York Stock Exchange's Saturday sessions before 1952). Weekend month-end values that some index
    providers publish (ICE BofA) are not sessions and are dropped."""
    days = None
    for it in items:
        if it["id"] in NOT_A_SESSION_MARKER:
            continue
        idx = it["level"].index
        if it["group"] != "equity":
            idx = idx[idx.dayofweek < 5]
        days = idx if days is None else days.union(idx)
    return days


def restrict_to_calendar(items, days):
    """Keep each factor's levels on session days only, and recompute changes from those levels,
    so that changes always add up to the change in level. Factors with a constructed change
    series (spliced, masked or from returns) keep it, restricted to session days."""
    for it in items:
        it["level"] = it["level"][it["level"].index.isin(days)]
        if it["explicit_change"]:
            it["change"] = it["change"][it["change"].index.isin(days)]
        elif it["convention"] == "log":
            it["change"] = np.log(it["level"]).diff().dropna()
        else:
            it["change"] = it["level"].diff().dropna()


def total_return_index(pct):
    """Cumulate a simple % return series to an index, 100 on the day before the first return."""
    r = pct.dropna() / 100.0
    idx = 100.0 * (1.0 + r).cumprod()
    start = idx.index[0] - pd.offsets.BDay(1)
    return pd.concat([pd.Series([100.0], index=[start]), idx]), np.log1p(r)


SPLICES = []
CROSS = []


def build_daily():
    # Equity: French market factor + risk-free rate = total market return.
    for fid, z, label in [("EQ_US", "F-F_Research_Data_Factors_daily_CSV.zip", "US total market"),
                          ("EQ_DEVELOPED", "Developed_3_Factors_Daily_CSV.zip", "developed markets"),
                          ("EQ_EUROPE", "Europe_3_Factors_Daily_CSV.zip", "Europe")]:
        t = french(z)
        lvl, chg = total_return_index(t["Mkt-RF"] + t["RF"])
        add(fid, "equity", "index, 100 at start", "log", lvl,
            f"kenneth-french-data-library/{z}: Mkt-RF + RF",
            f"{label} total return in US dollars; Mkt-RF + RF cumulated from the first day", change=chg)

    # Rates, percentage points.
    dtb3, dgs3 = fred("DTB3"), fred("DGS3MO")
    d = dtb3 / 100.0
    bey = 100.0 * 365.0 * d / (360.0 - 91.0 * d)
    # DGS3MO starts 1981-09-01 but is noisy against the converted DTB3 until mid-1982
    # (mean absolute gap 3-14bp a month); from August 1982 the gap is about 1bp.
    cut = pd.Timestamp("1982-08-02")
    us3m = pd.concat([bey[bey.index < cut], dgs3[dgs3.index >= cut]])
    both = pd.concat([bey, dgs3], axis=1, join="inner")
    post = both.loc["1982-08-02":"1983-12-31"]; pre = both.loc["1981-09-01":"1982-07-30"]
    diff = post.iloc[:, 0] - post.iloc[:, 1]
    SPLICES.append(dict(splice="RATE_US_3M", inputs="DTB3 (converted to bond-equivalent) -> DGS3MO",
                        splice_date="1982-08-02", overlap="1982-08-02 to 1983-12-31", n=len(post),
                        statistic="mean difference, pp (DTB3 BEY minus DGS3MO)", value=diff.mean(),
                        statistic_2="mean absolute difference, pp", value_2=diff.abs().mean(),
                        statistic_3="mean absolute difference before the splice, 1981-09-01 to 1982-07-30, pp",
                        value_3=(pre.iloc[:, 0] - pre.iloc[:, 1]).abs().mean()))
    add("RATE_US_3M", "rates", "percent", "pp", us3m, "fred: DTB3, DGS3MO",
        "DTB3 converted from bank-discount to bond-equivalent yield, BEY = 365d/(360-91d), to 1982-07-30; DGS3MO from 1982-08-02")
    for fid, sid in [("RATE_US_2Y", "DGS2"), ("RATE_US_5Y", "DGS5"), ("RATE_US_10Y", "DGS10"),
                     ("RATE_US_30Y", "DGS30"), ("RATE_US_10Y_REAL", "DFII10"), ("RATE_US_FED_FUNDS", "DFF")]:
        add(fid, "rates", "percent", "pp", fred(sid), f"fred: {sid}")
    for fid, code in [("RATE_UK_5Y", "IUDSNPY"), ("RATE_UK_10Y", "IUDMNPY"), ("RATE_UK_20Y", "IUDLNPY"),
                      ("RATE_UK_BANK_RATE", "IUDBEDR"), ("RATE_UK_SONIA", "IUDSOIA")]:
        add(fid, "rates", "percent", "pp", boe(code), f"bank-of-england: {code}")

    # Credit, percentage points.
    for fid, sid in [("CR_US_BAA_10Y", "BAA10Y"), ("CR_US_AAA_10Y", "AAA10Y"),
                     ("CR_US_IG_OAS", "BAMLC0A0CM"), ("CR_US_BBB_OAS", "BAMLC0A4CBBB"),
                     ("CR_US_HY_OAS", "BAMLH0A0HYM2"), ("CR_EUR_HY_OAS", "BAMLHE00EHYIOAS"),
                     ("CR_EM_CORP_OAS", "BAMLEMCBPIOAS")]:
        note = "FRED serves only the latest three years of ICE BofA series" if sid.startswith("BAML") else ""
        add(fid, "credit", "percent", "pp", fred(sid), f"fred: {sid}", note)
    q = (fred("BAA10Y") - fred("AAA10Y")).dropna()
    add("CR_US_BAA_AAA", "credit", "percent", "pp", q, "fred: BAA10Y minus AAA10Y",
        "Moody's Baa minus Aaa yield (quality spread)")

    # FX, log changes. Names give the quote: GBPUSD is US dollars per pound.
    for fid, sid in [("FX_GBPUSD", "DEXUSUK"), ("FX_EURUSD", "DEXUSEU"), ("FX_USDJPY", "DEXJPUS"),
                     ("FX_USDCHF", "DEXSZUS"), ("FX_USDCNY", "DEXCHUS"),
                     ("FX_USD_ADVANCED", "DTWEXAFEGS"), ("FX_USD_EMERGING", "DTWEXEMEGS")]:
        add(fid, "fx", "as quoted by FRED", "log", fred(sid), f"fred: {sid}")
    add("FX_GBPEUR", "fx", "euro per pound", "log", boe("XUDLERS"), "bank-of-england: XUDLERS")
    add("FX_GBP_EFFECTIVE", "fx", "index", "log", boe("XUDLBK67"), "bank-of-england: XUDLBK67")
    old, new = fred("DTWEXM"), fred("DTWEXBGS")
    cut = pd.Timestamp("2006-01-02")
    lo, ln = np.log(old).diff().dropna(), np.log(new).diff().dropna()
    chg = pd.concat([lo[lo.index <= cut], ln[ln.index > cut]])
    lvl = pd.concat([pd.Series([100.0], index=[old.index[0]]), 100.0 * np.exp(chg.cumsum())])
    ov = pd.concat([lo, ln], axis=1, join="inner").loc["2006-01-03":]
    SPLICES.append(dict(splice="FX_USD_BROAD", inputs="DTWEXM -> DTWEXBGS (daily log changes)",
                        splice_date="2006-01-02", overlap=f"2006-01-03 to {ov.index[-1].date()}", n=len(ov),
                        statistic="correlation of daily log changes", value=ov.corr().iloc[0, 1],
                        statistic_2="ratio of standard deviations (DTWEXBGS / DTWEXM)",
                        value_2=ov.iloc[:, 1].std() / ov.iloc[:, 0].std()))
    add("FX_USD_BROAD", "fx", "index, 100 at 1973-01-02", "log", lvl, "fred: DTWEXM, DTWEXBGS",
        "DTWEXM log changes to 2006-01-02, DTWEXBGS after; level rebuilt from the spliced changes. Basket changes at 2006-01-02.",
        change=chg)
    a, b = fred("DEXUSUK"), boe("XUDLUSS")
    j = pd.concat([a, b], axis=1, join="inner")
    jc = np.log(j).diff().dropna()
    CROSS.append(dict(check="GBPUSD: FRED DEXUSUK vs Bank of England XUDLUSS", n=len(j),
                      first=str(j.index[0].date()), last=str(j.index[-1].date()),
                      mean_abs_diff=(j.iloc[:, 0] - j.iloc[:, 1]).abs().mean(),
                      max_abs_diff=(j.iloc[:, 0] - j.iloc[:, 1]).abs().max(),
                      corr_log_changes=jc.corr().iloc[0, 1],
                      note="FRED H.10 is the New York noon buying rate; the Bank of England rate is taken at 4pm London"))

    # Commodities, log changes.
    add("CM_BRENT", "commodities", "US dollars per barrel", "log", fred("DCOILBRENTEU"), "fred: DCOILBRENTEU")
    wti = fred("DCOILWTICO")
    pos = wti[wti > 0]
    chg = np.log(pos).diff()
    chg = chg[~chg.index.isin(pd.to_datetime(["2020-04-20", "2020-04-21"]))]
    for d in ["2020-04-20", "2020-04-21"]:
        MASKED.append(dict(series="DCOILWTICO", date=d, raw_value=wti.get(pd.Timestamp(d)),
                           action="log change left out; level kept",
                           reason="log change undefined: WTI settled at -36.98 on 2020-04-20"))
    add("CM_WTI", "commodities", "US dollars per barrel", "log", wti, "fred: DCOILWTICO",
        "Level kept as published, including -36.98 on 2020-04-20. Log changes for 2020-04-20 and 2020-04-21 are left out.",
        change=chg)
    add("CM_HENRY_HUB", "commodities", "US dollars per million Btu", "log", fred("DHHNGSP"), "fred: DHHNGSP")

    # Volatility, log changes. US equity implied vol: VXO rescaled to VIX before 1990.
    vxo, vix = fred("VXOCLS"), fred("VIXCLS")
    ov = pd.concat([vxo, vix], axis=1, join="inner").loc["1990-01-02":"2003-12-31"]
    X = np.column_stack([np.ones(len(ov)), ov.iloc[:, 0].values])
    (a0, b0), *_ = np.linalg.lstsq(X, ov.iloc[:, 1].values, rcond=None)
    r2 = np.corrcoef(ov.iloc[:, 0], ov.iloc[:, 1])[0, 1] ** 2
    SPLICES.append(dict(splice="VOL_US_EQUITY", inputs="VXOCLS (rescaled) -> VIXCLS",
                        splice_date="1990-01-02", overlap="1990-01-02 to 2003-12-31", n=len(ov),
                        statistic="VIX = a + b * VXO: a", value=a0, statistic_2="b", value_2=b0,
                        statistic_3="R squared", value_3=r2))
    vol = pd.concat([(a0 + b0 * vxo)[vxo.index < pd.Timestamp("1990-01-02")], vix])
    add("VOL_US_EQUITY", "volatility", "index points", "log", vol, "fred: VXOCLS, VIXCLS",
        f"VIX from 1990-01-02; before that VXO rescaled by VIX = {a0:.4f} + {b0:.4f} * VXO (OLS, 1990-2003)")
    for fid, sid in [("VOL_OIL", "OVXCLS"), ("VOL_GOLD", "GVZCLS"), ("VOL_EM_EQUITY", "VXEEMCLS")]:
        add(fid, "volatility", "index points", "log", fred(sid), f"fred: {sid}")


def build_monthly():
    """Long-history monthly panel. Dates are the first of the month."""
    M = []

    def madd(fid, group, units, convention, level, sources, note=""):
        level = level.dropna().sort_index()
        level.index = level.index.to_period("M").to_timestamp()
        chg = (np.log(level).diff() if convention == "log" else level.diff()).dropna()
        M.append(dict(id=fid, group=group, units=units, convention=convention, level=level,
                      change=chg, sources=sources, note=note))

    t = french("F-F_Research_Data_Factors_daily_CSV.zip")
    r = ((t["Mkt-RF"] + t["RF"]) / 100.0).dropna()
    mret = (1.0 + r).groupby(r.index.to_period("M")).prod() - 1.0
    lvl = 100.0 * (1.0 + mret).cumprod()
    lvl.index = lvl.index.to_timestamp()
    madd("EQ_US", "equity", "index", "log", lvl, "kenneth-french-data-library: Mkt-RF + RF, compounded by month",
         "Month-end total return index from the daily French data; the first month is July 1926")
    sh = shiller()
    madd("EQ_US_SP_COMPOSITE", "equity", "index (monthly average)", "log", sh["P"], "shiller: ie_data.xls P",
         "S&P Composite, monthly average of daily closes, price only; from 1871")
    madd("RATE_US_10Y", "rates", "percent", "pp", fred("GS10"), "fred: GS10")
    madd("RATE_US_10Y_LONG", "rates", "percent", "pp", sh["GS10"], "shiller: ie_data.xls GS10",
         "Shiller's long-term government bond yield, from 1871")
    madd("RATE_US_3M", "rates", "percent", "pp", fred("TB3MS"), "fred: TB3MS", "Secondary market, discount basis")
    baa, aaa = fred("BAA"), fred("AAA")
    madd("CR_US_BAA_YIELD", "credit", "percent", "pp", baa, "fred: BAA")
    madd("CR_US_AAA_YIELD", "credit", "percent", "pp", aaa, "fred: AAA")
    madd("CR_US_BAA_AAA", "credit", "percent", "pp", (baa - aaa).dropna(), "fred: BAA minus AAA",
         "Moody's quality spread, from 1919")
    gs10 = fred("GS10")
    madd("CR_US_BAA_GS10", "credit", "percent", "pp", (baa - gs10).dropna(), "fred: BAA minus GS10")
    e = pd.read_csv(_path("fed-excess-bond-premium/ebp_csv.csv"), parse_dates=["date"]).set_index("date")
    madd("CR_US_GZ_SPREAD", "credit", "percent", "pp", e["gz_spread"], "fed-excess-bond-premium: gz_spread")
    madd("CM_WTI", "commodities", "US dollars per barrel", "log", fred("WTISPLC"), "fred: WTISPLC",
         "Monthly average spot price, from 1946")
    ps = pink_sheet()
    for fid, col, units in [("CM_CRUDE_AVERAGE", "Crude oil, average", "US dollars per barrel"),
                            ("CM_BRENT", "Crude oil, Brent", "US dollars per barrel"),
                            ("CM_GAS_EUROPE", "Natural gas, Europe", "US dollars per million Btu"),
                            ("CM_GAS_US", "Natural gas, US", "US dollars per million Btu"),
                            ("CM_GOLD", "Gold", "US dollars per troy ounce"),
                            ("CM_SILVER", "Silver", "US dollars per troy ounce"),
                            ("CM_COPPER", "Copper", "US dollars per tonne"),
                            ("CM_WHEAT", "Wheat, US HRW", "US dollars per tonne")]:
        if col not in ps:
            raise KeyError(f"Pink Sheet column not found: {col}")
        madd(fid, "commodities", units, "log", ps[col].where(ps[col] > 0),
             f"world-bank-pink-sheet: {col}", "Monthly average price")
    return M


def build_conditioning():
    wk = pd.concat([fred(s) for s in ["NFCI", "ANFCI", "NFCIRISK", "NFCICREDIT", "NFCILEVERAGE", "STLFSI4"]], axis=1, sort=True)
    ofr = pd.read_csv(_path("ofr-financial-stress-index/fsi.csv"), parse_dates=["Date"]).set_index("Date")
    cols = [re.sub(r"[^A-Za-z0-9]+", "_", c).strip("_").upper() for c in ofr.columns]
    ofr.columns = [c if c.startswith("OFR") else "OFR_" + c for c in cols]
    g = pd.read_excel(_path("caldara-iacoviello-geopolitical-risk/data_gpr_daily_recent.xls"))
    g = g.set_index(pd.to_datetime(g["DAY"].astype(str), format="%Y%m%d"))[["GPRD", "GPRD_ACT", "GPRD_THREAT"]]
    ep = pd.read_csv(_path("baker-bloom-davis-economic-policy-uncertainty/All_Daily_Policy_Data.csv"))
    ep = pd.Series(ep["daily_policy_index"].values,
                   index=pd.to_datetime(dict(year=ep.year, month=ep.month, day=ep.day)), name="EPU_US_DAILY")
    # FRED republishes the same index as USEPUINDXD. If the source's own file is older (its download
    # failed and the stored copy was kept), extend it with FRED's later days. The source file wins
    # wherever both have a value, since the authors revise recent days and FRED catches up later.
    if os.path.exists(os.path.join(ROOT, "fred-alfred-macro-series/fred/USEPUINDXD.csv")):
        fr = fred("USEPUINDXD")
        later = fr[fr.index > ep.index.max()].rename("EPU_US_DAILY")
        EPU_FILL["days_from_fred"] = int(len(later))
        EPU_FILL["source_last_date"] = str(ep.index.max().date())
        ep = pd.concat([ep, later])
    daily = pd.concat([ofr, g, ep], axis=1, sort=True).sort_index()

    gm = pd.read_excel(_path("caldara-iacoviello-geopolitical-risk/data_gpr_export.xls"))
    gm = gm.set_index(pd.to_datetime(gm["month"]))[["GPR", "GPRH"]]
    uk = pd.read_excel(_path("baker-bloom-davis-economic-policy-uncertainty/UK_Policy_Uncertainty_Data.xlsx"))
    uk = uk[pd.to_numeric(uk.iloc[:, 0], errors="coerce").notna()]
    uk = pd.Series(uk.iloc[:, 2].astype(float).values,
                   index=pd.to_datetime(dict(year=uk.iloc[:, 0].astype(int), month=uk.iloc[:, 1].astype(int), day=1)),
                   name="EPU_UK")
    gl = pd.read_excel(_path("baker-bloom-davis-economic-policy-uncertainty/Global_Policy_Uncertainty_Data.xlsx"))
    gl = gl[pd.to_numeric(gl["Year"], errors="coerce").notna()]
    gl = pd.Series(gl["GEPU_current"].astype(float).values,
                   index=pd.to_datetime(dict(year=gl["Year"].astype(int), month=gl["Month"].astype(int), day=1)),
                   name="EPU_GLOBAL")
    e = pd.read_csv(_path("fed-excess-bond-premium/ebp_csv.csv"), parse_dates=["date"]).set_index("date")
    e.columns = ["GZ_SPREAD", "EBP", "EBP_RECESSION_PROB"]
    mac = pd.concat([fred(s) for s in ["USREC", "CPIAUCSL", "UNRATE", "INDPRO"]], axis=1, sort=True)
    monthly = pd.concat([mac, e, gm, uk, gl], axis=1, sort=True).sort_index()
    return wk.sort_index(), daily, monthly


def regime_flags(days, wk, daily, monthly):
    f = pd.DataFrame(index=days)
    rec = monthly["USREC"].dropna()
    f["us_recession"] = rec.reindex(days.to_period("M").to_timestamp()).values
    # Each day takes the NFCI and STLFSI4 of the week it falls in (weeks end on Friday).
    for col, name in [("NFCI", "nfci_positive"), ("STLFSI4", "stlfsi_positive")]:
        s = wk[col].dropna()
        left = pd.DataFrame({"d": days.values.astype("datetime64[ns]")})
        right = pd.DataFrame({"w": s.index.values.astype("datetime64[ns]"), "v": s.values})
        m = pd.merge_asof(left, right, left_on="d", right_on="w", direction="forward")
        v = m["v"].where(m["d"] >= s.index[0] - pd.Timedelta(days=6))
        f[name] = np.where(v.isna(), np.nan, (v > 0).astype(float))
    o = daily["OFR_FSI"].reindex(days)
    f["ofr_positive"] = np.where(o.isna(), np.nan, (o > 0).astype(float))
    return f


# Overnight rates jump and reverse at month and year ends as a matter of course. The
# yuan was managed for most of the sample, so its typical daily move is close to zero
# and routine official adjustments would fill the list.
REVERSAL_EXCLUDE = {"RATE_US_FED_FUNDS", "RATE_UK_SONIA", "RATE_UK_BANK_RATE", "FX_USDCNY"}


def reversals(ch, k=10.0, window=500):
    """Days where a factor moves more than k robust standard deviations, measured over
    the preceding `window` observations, and the next observation reverses at least 80%
    of the move. Listed for review, not removed."""
    out = []
    for c in ch.columns:
        if c in REVERSAL_EXCLUDE:
            continue
        s = ch[c].dropna()
        med = s.rolling(window, min_periods=100).median()
        sd = 1.4826 * (s - med).abs().rolling(window, min_periods=100).median()
        # Floor: a quiet or pegged stretch makes the rolling measure near zero, so a
        # single tick would count as extreme. Use at least the data's tick size and a
        # quarter of the full-sample robust standard deviation.
        nz = s[s != 0].abs()
        tick = nz.min() if len(nz) else 0.0
        full = 1.4826 * (s - s.median()).abs().median()
        sd = sd.shift(1).clip(lower=max(tick, 0.25 * full))
        nxt = s.shift(-1)
        hit = (sd > 0) & (s.abs() > k * sd) & (nxt.abs() > k * sd) & (np.sign(s) != np.sign(nxt)) \
              & ((s + nxt).abs() < 0.2 * s.abs())
        for d in s.index[hit.fillna(False)]:
            out.append(dict(factor_id=c, date=str(d.date()), change=s[d], next_change=nxt[d], robust_sd=sd[d]))
    return out


# ───────────────────────────── writing ─────────────────────────────

def wide(items, key):
    return pd.concat({it["id"]: it[key] for it in items}, axis=1, sort=True).sort_index()


def write(df, rel, index_label="date"):
    p = os.path.join(HERE, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    out = df.copy()
    out.index = out.index.strftime("%Y-%m-%d")
    out.to_csv(p, float_format=FLOAT, index_label=index_label, lineterminator="\n")


def write_by_decade(df, stem):
    old = [f for f in os.listdir(os.path.join(HERE, "daily"))] if os.path.isdir(os.path.join(HERE, "daily")) else []
    for f in old:
        if f.startswith(stem + "_"):
            os.remove(os.path.join(HERE, "daily", f))
    for dec, part in df.groupby((df.index.year // 10) * 10):
        write(part.dropna(how="all"), f"daily/{stem}_{dec}s.csv")


def main():
    build_daily()
    days = session_calendar(FACTORS)
    restrict_to_calendar(FACTORS, days)
    lv, ch = wide(FACTORS, "level"), wide(FACTORS, "change")
    lv, ch = lv.reindex(days), ch.reindex(days)
    write_by_decade(lv, "levels")
    write_by_decade(ch, "changes")

    ind = french("12_Industry_Portfolios_daily_CSV.zip", table=0)
    write_by_decade(np.log1p(ind / 100.0), "us_industry12")

    M = build_monthly()
    write(wide(M, "level"), "monthly/levels.csv")
    write(wide(M, "change"), "monthly/changes.csv")

    wk, daily, monthly = build_conditioning()
    write(wk, "conditioning/weekly.csv")
    write(daily, "conditioning/daily.csv")
    write(monthly, "conditioning/monthly.csv")
    write(regime_flags(days, wk, daily, monthly), "conditioning/regime_flags_daily.csv")

    cr = fred_copyright()
    rows = []
    for freq, items in [("daily", FACTORS), ("monthly", M)]:
        for it in items:
            ids = re.findall(r"\b([A-Z][A-Z0-9]{2,})\b", it["sources"].split(":", 1)[-1])
            flag = "yes" if it["sources"].startswith("fred") and any(cr.get(i) == "yes" for i in ids) else ""
            rows.append(dict(factor_id=it["id"], frequency=freq, group=it["group"], units=it["units"],
                             change=("log change" if it["convention"] == "log" else "change in percentage points"),
                             first_level=str(it["level"].index[0].date()), last_level=str(it["level"].index[-1].date()),
                             n_levels=len(it["level"]), sources=it["sources"], copyright_in_notes=flag,
                             construction=it["note"]))
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)
    pd.DataFrame(rows).to_csv(os.path.join(HERE, "catalogue.csv"), index=False, lineterminator="\n")
    pd.DataFrame(SPLICES).to_csv(os.path.join(HERE, "checks/splices.csv"), index=False,
                                 float_format="%.6g", lineterminator="\n")
    pd.DataFrame(CROSS).to_csv(os.path.join(HERE, "checks/cross_source.csv"), index=False,
                               float_format="%.6g", lineterminator="\n")

    pd.DataFrame(MASKED, columns=["series", "date", "raw_value", "action", "reason"]).to_csv(
        os.path.join(HERE, "checks/masked_observations.csv"), index=False, lineterminator="\n")
    pd.DataFrame(reversals(ch), columns=["factor_id", "date", "change", "next_change", "robust_sd"]).to_csv(
        os.path.join(HERE, "checks/one_day_reversals.csv"), index=False, float_format="%.6g", lineterminator="\n")

    info = dict(script="weathervane-factor-panel/code/build_panel.py",
                pandas=pd.__version__, numpy=np.__version__,
                inputs=dict(sorted(INPUTS.items())))
    if EPU_FILL:
        info["epu_us_daily_fill"] = EPU_FILL
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(info, fh, indent=1)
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
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["file", "bytes", "sha256"])
        w.writerows(sorted(files))
    print(f"daily factors: {len(FACTORS)}, monthly factors: {len(M)}, business days: {len(days)}, "
          f"from {days[0].date()} to {days[-1].date()}")


if __name__ == "__main__":
    main()
