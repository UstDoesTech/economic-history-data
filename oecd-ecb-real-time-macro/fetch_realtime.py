#!/usr/bin/env python3
"""Download vintage histories of UK and euro-area macro series from the OECD and the ECB.

Two sources, both public APIs with no key:

  OECD  Short-term economic statistics revisions (OECD.SDD.STES, DSD_STES_REVISIONS@DF_STES_REVISIONS),
        the successor of the Main Economic Indicators Original Release Data and Revisions Database.
        One monthly edition (YYYYMM) holds each series as published in that month's Main Economic
        Indicators. Fetched for the United Kingdom (GBR) and the euro area (EA19 editions to March 2023,
        EA20 from April 2023): unemployment rate, industrial production (B-E), consumer prices, and
        GDP volume.
  ECB   Real Time Database (RTD), vintages of euro-area series as used in the ECB's Economic Bulletin,
        from January 2001: unemployment rate, HICP, industrial production and GDP. Fetched with
        includeHistory=true, which gives each observation's value with the time it became valid and,
        for deletions, the time it stopped.

Storage. The downloads are reduced without loss to one row per run of unchanged values:

  oecd/<AREA>_<MEASURE>_<ACTIVITY>_<FREQ>.csv   edition_first, edition_last, observation_date, value
        A row holds the value of one observation in every edition from edition_first to edition_last,
        consecutive in that series' list of editions (oecd/editions.csv). An observation missing from
        an edition ends its run.
  ecb/<KEY>.csv   valid_from, valid_to, observation_date, value
        A row holds a value from valid_from until valid_to (blank: still valid), both as the ECB
        timestamps them. A deletion ends a run without starting one, and a restatement of an unchanged
        value continues it.

Either file gives the value of every observation at every time exactly as downloaded. MANIFEST.csv and LAST_REFRESH.txt are rewritten
after a full run. Standard library only.

Usage: python oecd-ecb-real-time-macro/fetch_realtime.py [--only oecd|ecb]
"""
import csv, hashlib, io, os, sys, time, urllib.error, urllib.request
from collections import defaultdict
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
OECD = ("https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES_REVISIONS@DF_STES_REVISIONS,/"
        "GBR+EA19+EA20.M+Q.UNEMP+PRVM+CP+B1GQ_Q...?format=csv")
# (frequency, measure, unit, activity) kept from the OECD download
OECD_KEEP = {("M", "UNEMP", "PT_LF", "_T"), ("M", "PRVM", "IX", "BTE"), ("M", "CP", "IX", "_Z"),
             ("Q", "B1GQ_Q", "XDC", "_T")}
ECB = "https://data-api.ecb.europa.eu/service/data/RTD/{key}?includeHistory=true&format=csvdata"
ECB_KEYS = {
    "M.S0.S.L_UNETO.F": "unemployment rate, per cent of the labour force",
    "M.S0.N.P_C_OV.X": "HICP, overall index",
    "M.S0.W.I_INDTO.X": "industrial production excluding construction, working-day adjusted index",
    "Q.S0.S.G_GDPM_TO_C.E": "GDP at market prices, chain-linked volumes",
}


def get(url, timeout=600):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "economic-history-data (research)"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(30 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(30 * (attempt + 1))


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(header)
        w.writerows(rows)


def fetch_oecd():
    text = get(OECD)
    series = defaultdict(dict)          # (area, freq, measure, activity) -> {(edition, period): value}
    for r in csv.DictReader(io.StringIO(text)):
        k = (r["FREQ"], r["MEASURE"], r["UNIT_MEASURE"], r["ACTIVITY"])
        if k not in OECD_KEEP or r["OBS_VALUE"] in ("", "NaN"):
            continue
        series[(r["REF_AREA"], r["FREQ"], r["MEASURE"], r["ACTIVITY"])][(r["EDITION"], r["TIME_PERIOD"])] = r["OBS_VALUE"]
    if not series:
        raise SystemExit("the OECD download held none of the expected series")
    ed_rows = []
    for (area, freq, measure, act), obs in sorted(series.items()):
        eds = sorted({e for e, _ in obs})
        pos = {e: i for i, e in enumerate(eds)}
        by_period = defaultdict(list)
        for (e, p), v in obs.items():
            by_period[p].append((pos[e], v))
        rows = []
        for p in sorted(by_period):
            runs = sorted(by_period[p])
            start, last, val = runs[0][0], runs[0][0], runs[0][1]
            for i, v in runs[1:]:
                if i == last + 1 and v == val:
                    last = i
                    continue
                rows.append((eds[start], eds[last], p, val))
                start, last, val = i, i, v
            rows.append((eds[start], eds[last], p, val))
        name = f"{area}_{measure}_{act}_{freq}"
        write_csv(os.path.join(HERE, "oecd", f"{name}.csv"), ["edition_first", "edition_last", "observation_date", "value"],
                  sorted(rows, key=lambda r: (r[2], r[0])))
        ed_rows += [(name, e) for e in eds]
        print(f"oecd {name}: {len(obs)} observations in {len(eds)} editions, {len(rows)} runs")
    write_csv(os.path.join(HERE, "oecd", "editions.csv"), ["series", "edition"], ed_rows)


def fetch_ecb():
    for key in ECB_KEYS:
        text = get(ECB.format(key=key))
        ev = defaultdict(list)
        for r in csv.DictReader(io.StringIO(text)):
            if r["ACTION"] == "Delete":
                ev[r["TIME_PERIOD"]].append((r["VALID_TO"], "D", ""))
            else:
                ev[r["TIME_PERIOD"]].append((r["VALID_FROM"], "R", r["OBS_VALUE"]))
        if not ev:
            raise SystemExit(f"the ECB download of {key} was empty")
        rows = []
        for p in sorted(ev):
            es = sorted(ev[p])
            for (t, kind, v), nxt in zip(es, es[1:] + [None]):
                if kind == "R" and v not in ("", "NaN"):
                    end = "" if nxt is None else nxt[0]
                    if rows and rows[-1][2] == p and rows[-1][3] == v and rows[-1][1] == t:
                        rows[-1] = (rows[-1][0], end, p, v)       # a restatement of the same value
                    else:
                        rows.append((t, end, p, v))
        write_csv(os.path.join(HERE, "ecb", f"{key}.csv"), ["valid_from", "valid_to", "observation_date", "value"], rows)
        print(f"ecb {key}: {len(rows)} runs, {len(ev)} observations")


def manifest():
    rows = []
    for dp, _, fs in os.walk(HERE):
        for f in fs:
            if f in ("MANIFEST.csv",) or f.endswith(".py"):
                continue
            p = os.path.join(dp, f)
            rows.append([os.path.relpath(p, HERE), os.path.getsize(p), hashlib.sha256(open(p, "rb").read()).hexdigest()])
    write_csv(os.path.join(HERE, "MANIFEST.csv"), ["file", "bytes", "sha256"], sorted(rows))
    with open(os.path.join(HERE, "LAST_REFRESH.txt"), "w") as fh:
        fh.write(date.today().isoformat() + "\n")


if __name__ == "__main__":
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    if only in (None, "oecd"):
        fetch_oecd()
    if only in (None, "ecb"):
        fetch_ecb()
    if only is None:
        manifest()
