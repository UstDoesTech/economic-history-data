#!/usr/bin/env python3
"""Download FRED series and ALFRED vintage histories listed in series.csv.

Needs a free FRED API key in the FRED_API_KEY environment variable.
Standard library only. Series whose FRED notes contain "Copyright" are
fetched and flagged in series_metadata.csv (column copyright_in_notes),
because their owners' terms apply to reuse (see README.md).

Series marked keep_history=yes in series.csv are ones FRED serves only as a
rolling window (the ICE BofA spreads: the last three years). For those, the
download is merged into the stored file instead of replacing it: observations
that have dropped out of FRED's window are kept, and FRED's values win where
dates overlap, so revisions still come through.

Usage: python fetch_fred.py [--only ID,ID] [--no-vintages]
"""
import csv, hashlib, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
API = "https://api.stlouisfed.org/fred"
KEY = os.environ.get("FRED_API_KEY", "")
PAUSE = 0.6  # FRED allows 120 requests a minute


def call(endpoint, **params):
    params.update(api_key=KEY, file_type="json")
    url = f"{API}/{endpoint}?{urllib.parse.urlencode(params)}"
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = json.load(r)
            time.sleep(PAUSE)
            return data
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError):
            if attempt == 4:
                raise
            time.sleep(5 * (attempt + 1))


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)


def read_stored(path):
    """Observations already in a stored series file, as {date: value}."""
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        r = csv.reader(fh)
        next(r, None)
        return {d: v for d, v in r}


def merge_kept(stored, fresh):
    """Stored observations plus the fresh download; the fresh value wins on a shared date."""
    merged = dict(stored)
    merged.update(dict(fresh))
    return sorted(merged.items())


def observations(sid, vintages):
    """Yield (realtime_start, realtime_end, date, value) rows, paged."""
    params = dict(series_id=sid, limit=100000)
    if vintages:
        params.update(realtime_start="1776-07-04", realtime_end="9999-12-31")
    offset = 0
    while True:
        d = call("series/observations", offset=offset, **params)
        for o in d["observations"]:
            yield o["realtime_start"], o["realtime_end"], o["date"], o["value"]
        offset += d["limit"]
        if offset >= d["count"]:
            return


def main(argv):
    if not KEY:
        sys.exit("Set FRED_API_KEY (free key: https://fred.stlouisfed.org/docs/api/api_key.html)")
    only = None
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    with open(os.path.join(HERE, "series.csv")) as fh:
        wanted = [r for r in csv.DictReader(fh) if not only or r["series_id"] in only]

    meta, skipped = [], []
    for row in wanted:
        sid = row["series_id"]
        try:
            s = call("series", series_id=sid)["seriess"][0]
        except urllib.error.HTTPError as e:
            skipped.append((sid, f"metadata HTTP {e.code}"))
            continue
        copyrighted = "yes" if "copyright" in (s.get("notes") or "").lower() else ""
        rows = [(d, v) for _, _, d, v in observations(sid, False)]
        path = os.path.join(HERE, "fred", f"{sid}.csv")
        keep = row.get("keep_history") == "yes"
        if keep:
            rows = merge_kept(read_stored(path), rows)
        write_csv(path, ["observation_date", sid], rows)
        has_v = row["vintages"] == "yes" and "--no-vintages" not in argv
        if has_v:
            write_csv(os.path.join(HERE, "alfred", f"{sid}_vintages.csv"),
                      ["realtime_start", "realtime_end", "observation_date", "value"],
                      observations(sid, True))
        meta.append([sid, row["group"], s["title"], s["units"], s["frequency"],
                     s["observation_start"], s["observation_end"], s["last_updated"],
                     len(rows), "yes" if has_v else "", copyrighted,
                     rows[0][0] if keep and rows else ""])
        print("ok", sid, len(rows), "vintages" if has_v else "", flush=True)

    if only:  # partial run: don't overwrite the full metadata or manifest
        print("skipped:", skipped)
        return
    write_csv(os.path.join(HERE, "series_metadata.csv"),
              ["series_id", "group", "title", "units", "frequency", "observation_start",
               "observation_end", "last_updated", "observations", "alfred_vintages",
               "copyright_in_notes", "kept_from"], meta)
    write_csv(os.path.join(HERE, "SKIPPED.csv"), ["series_id", "reason"], skipped)

    files = []
    for sub in ("fred", "alfred"):
        base = os.path.join(HERE, sub)
        for f in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            b = open(os.path.join(base, f), "rb").read()
            files.append((f"{sub}/{f}", len(b), hashlib.sha256(b).hexdigest()))
    write_csv(os.path.join(HERE, "MANIFEST.csv"), ["file", "bytes", "sha256"], files)
    with open(os.path.join(HERE, "LAST_REFRESH.txt"), "w") as fh:
        fh.write(date.today().isoformat() + "\n")
    print(f"done: {len(meta)} series, {len(skipped)} skipped")


if __name__ == "__main__":
    main(sys.argv[1:])
