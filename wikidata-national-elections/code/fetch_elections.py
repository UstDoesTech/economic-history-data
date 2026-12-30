#!/usr/bin/env python3
"""Download national elections, referendums and their results from Wikidata.

For each country in countries.csv the script runs one SPARQL query and saves the
answer as raw/<iso2>.csv, with its rows sorted and otherwise unmodified. A query returns every item dated from
1926 that belongs to the country (Wikidata property P17, including the
historical states listed for it) and whose class is a general election or
referendum class, or a direct subclass of a presidential, legislative, general
or referendum class (see DIRECT and SUBCLASS_OF). countries.csv can add classes a
country's votes use that sit deeper in the class tree (extra_classes). Rows carry the item, its English label,
date (P585) and the date's precision (11 day, 10 month, 9 year), class, jurisdiction (P1001), English Wikipedia article, successful
candidates (P991) with their party (P102), and winners (P1346). An item has one
row per combination of these values; build steps aggregate them.

Wikidata files local, regional, colonial and by-elections under the same
classes, so the files hold far more than national votes. The filtering is done
by weathervane-event-corpus/code/build_elections.py and its rules file, not
here: this folder keeps the source as returned.

The main endpoint is query.wikidata.org. If it fails after retries, the query
goes to the QLever mirror of Wikidata. A download replaces the stored file only
if it parses as CSV with the expected header and has at least half the stored
file's rows; otherwise the stored file is kept and the country is reported as
failed. MANIFEST.csv and LAST_REFRESH.txt are rewritten after a run.

Usage:
  python wikidata-national-elections/code/fetch_elections.py [ISO2 ...]
Environment:
  WIKIDATA_DELAY  seconds to wait between queries (default 10)
Standard library only.
"""
import csv
import hashlib
import io
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(HERE, "raw")
UA = "economic-history-data refresh (https://github.com/UstDoesTech/economic-history-data)"
ENDPOINTS = [
    ("wdqs", "https://query.wikidata.org/sparql"),
    ("qlever", "https://qlever.dev/api/wikidata"),
]
DELAY = float(os.environ.get("WIKIDATA_DELAY", "10"))
HEADER = ["e", "label", "country", "t", "prec", "cls", "clsLabel", "jur", "art",
          "succ", "succLabel", "partyLabel", "win", "winLabel"]

PREFIXES = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX psv: <http://www.wikidata.org/prop/statement/value/>
PREFIX wikibase: <http://wikiba.se/ontology#>
"""

# An item qualifies if its class is one of DIRECT, or a direct subclass of one of
# SUBCLASS_OF. "public election" (Q40231) is matched only directly: its subclasses
# include municipal and local elections, tens of thousands of items.
DIRECT = ["Q40231", "Q858439", "Q2618461", "Q1076105", "Q43109", "Q2515494",
          "Q1219394", "Q1333366", "Q76853179"]
SUBCLASS_OF = ["Q858439", "Q2618461", "Q1076105", "Q43109", "Q2515494"]

QUERY = """SELECT DISTINCT ?e ?label ?country ?t ?prec ?cls ?clsLabel ?jur ?art ?succ ?succLabel ?partyLabel ?win ?winLabel WHERE {
  VALUES ?country { %(countries)s }
  { VALUES ?cls { %(direct)s } ?e wdt:P31 ?cls . }
  UNION { VALUES ?g { %(subclass_of)s } ?cls wdt:P279 ?g . ?e wdt:P31 ?cls . }
  ?e wdt:P17 ?country .
  ?e p:P585/psv:P585 ?tv . ?tv wikibase:timeValue ?t ; wikibase:timePrecision ?prec .
  FILTER(?t >= "1926-01-01T00:00:00Z"^^xsd:dateTime)
  OPTIONAL { ?e rdfs:label ?label . FILTER(LANG(?label) = "en") }
  OPTIONAL { ?cls rdfs:label ?clsLabel . FILTER(LANG(?clsLabel) = "en") }
  OPTIONAL { ?e wdt:P1001 ?jur }
  OPTIONAL { ?art schema:about ?e ; schema:isPartOf <https://en.wikipedia.org/> }
  OPTIONAL { ?e wdt:P991 ?succ .
             OPTIONAL { ?succ rdfs:label ?succLabel . FILTER(LANG(?succLabel) = "en") }
             OPTIONAL { ?succ wdt:P102 ?party . ?party rdfs:label ?partyLabel . FILTER(LANG(?partyLabel) = "en") } }
  OPTIONAL { ?e wdt:P1346 ?win .
             OPTIONAL { ?win rdfs:label ?winLabel . FILTER(LANG(?winLabel) = "en") } }
}"""


def query_for(row):
    wd = lambda xs: " ".join("wd:" + q for q in xs)
    extra = [q for q in (row.get("extra_classes") or "").split("|") if q]
    return PREFIXES + QUERY % dict(countries=wd(row["wikidata_ids"].split("|")),
                                   direct=wd(DIRECT + extra), subclass_of=wd(SUBCLASS_OF))


def post(url, q):
    data = urllib.parse.urlencode({"query": q}).encode()
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Accept": "text/csv",
        "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def validate(data, path):
    text = data.decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or rows[0] != HEADER:
        raise ValueError(f"unexpected header {rows[0][:5] if rows else None}")
    n = len(rows) - 1
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = sum(1 for _ in f) - 1
        if old and n < 0.5 * old:
            raise ValueError(f"{n} rows against {old} stored; kept the stored file")
    return n


def sort_rows(data):
    """The answer with its rows sorted. Wikidata returns rows in no fixed order, so sorting
    keeps a file unchanged between runs unless its content changed. Nothing else is altered."""
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    rows = list(csv.reader(io.StringIO(text)))
    out = io.StringIO()
    w = csv.writer(out, lineterminator=eol)
    w.writerow(rows[0])
    w.writerows(sorted(rows[1:]))
    return out.getvalue().encode("utf-8")


def fetch(row):
    path = os.path.join(RAW, row["iso2"] + ".csv")
    errors = []
    for engine, url in ENDPOINTS:
        for attempt in range(3):
            try:
                data = post(url, query_for(row))
                n = validate(data, path)
                with open(path, "wb") as f:
                    f.write(sort_rows(data))
                return f"ok {row['iso2']} {n} rows ({engine})"
            except urllib.error.HTTPError as e:
                errors.append(f"{engine} HTTP {e.code}")
                wait = int(e.headers.get("Retry-After") or 0) if e.code == 429 else 0
                time.sleep(max(wait, 65 if e.code == 429 else 20 * (attempt + 1)))
            except ValueError as e:
                errors.append(f"{engine} {e}")
                break
            except Exception as e:  # timeouts, resets
                errors.append(f"{engine} {type(e).__name__}")
                time.sleep(20 * (attempt + 1))
    raise RuntimeError(f"FAILED {row['iso2']}: " + "; ".join(errors))


def write_manifest():
    rows = []
    for name in sorted(os.listdir(RAW)):
        p = os.path.join(RAW, name)
        with open(p, "rb") as f:
            b = f.read()
        rows.append(["raw/" + name, len(b), hashlib.sha256(b).hexdigest()])
    with open(os.path.join(HERE, "MANIFEST.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["file", "bytes", "sha256"])
        w.writerows(rows)
    with open(os.path.join(HERE, "LAST_REFRESH.txt"), "w") as f:
        f.write(date.today().isoformat() + "\n")


def main(argv):
    os.makedirs(RAW, exist_ok=True)
    with open(os.path.join(HERE, "countries.csv"), encoding="utf-8") as f:
        countries = list(csv.DictReader(f))
    if argv:
        countries = [c for c in countries if c["iso2"] in argv]
    failed = 0
    for i, row in enumerate(countries):
        if i:
            time.sleep(DELAY)
        try:
            print(fetch(row), flush=True)
        except RuntimeError as e:
            print(e, flush=True)
            failed += 1
    write_manifest()
    print(f"{len(countries) - failed} of {len(countries)} countries downloaded")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
