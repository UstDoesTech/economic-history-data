#!/usr/bin/env python3
"""Build the election layer of the Weathervane event corpus.

Reads national elections and referendums from wikidata-national-elections/raw,
parliamentary results and cabinets from parlgov-elections-and-cabinets, and
daily market series from the factor panel, FRED and the Bank of England. Writes:

  elections/elections.csv        one row per national vote (a two-round vote has
                                 one row per round): date, type, result fields,
                                 the date markets could first price the result,
                                 and the observed market impact
  elections/election_moves.csv   the move in each country factor over one and
                                 five sessions, with z-scores
  elections/review.csv           items left out by the rules, with the reason,
                                 so the rules can be checked

Rules (elections_rules.yaml) say which Wikidata items are national votes for each
country and which market series measure a country's reaction. Corrections and
editorial fields (poll surprise, referendum results, counting days) are in
elections_overrides.yaml. Curated events in events.yaml that carry an `election`
block are linked by Wikidata id, and their election fields take precedence.

Impact: for each country factor, the change from the last observation before the
market date to the first (d1) and fifth (d5) observation on or after it, divided
by the factor's trailing daily standard deviation (252 observations, at least
120) times the square root of the number of sessions. observed_impact is
`significant` when any |z| is at least 3, `notable` when the largest is from 2
to 3, `negligible` below 2, and `insufficient_data` when no factor has data.
measured_on is `local` when at least one of the series is the country's own
(its currency, or its equity, volatility and credit markets for the US) and
`regional` when only regional or group series were available (European or
developed-market equities, the euro, emerging-market currencies and volatility):
a regional reading understates a local reaction, as in Italy in 2013 or Turkey
in 2023. confounded_by (from the overrides) names another event that drove the
moves in the window. direction uses the mean of the signed z-scores (each factor's sign makes
an adverse move positive) over the window, d1 or d5, that holds the largest |z|: risk_off
above 0.5, risk_on below -0.5, mixed between. A move that builds over the week (Australia's
devaluation two sessions after the 1983 election) is then read in the d5 window.
"""
import csv
import math
import os
import re
from collections import defaultdict

import numpy as np
import pandas as pd
import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "elections")
TRAIL, MIN_TRAIL = 252, 120
SIGNIFICANT, NOTABLE = 3.0, 2.0
# series that measure a region or a group of countries, not the voting country itself
REGIONAL_FACTORS = {"EQ_EUROPE", "EQ_DEVELOPED", "FX_EURUSD", "FX_USD_EMERGING", "VOL_EM_EQUITY"}
VOTE_PRIORITY = ["presidential", "legislative", "midterm", "referendum", "primary"]
ENT = "http://www.wikidata.org/entity/"


TRACK = None  # set by build_corpus.py to record input files and their hashes


def p(*rel):
    full = os.path.join(ROOT, *rel)
    if TRACK:
        TRACK(os.path.relpath(full, ROOT))
    return full


def qid(x):
    return x.replace(ENT, "") if isinstance(x, str) else ""


# ── market series ───────────────────────────────────────────────────────────

def load_series():
    """Return {name: (pd.Series of levels, conv)} for every series a rule can name."""
    out = {}
    cat = pd.read_csv(p("weathervane-factor-panel", "catalogue.csv"))
    conv = {r.factor_id: ("log" if r.change == "log change" else "pp")
            for r in cat[cat.frequency == "daily"].itertuples()}
    frames = []
    d = os.path.join(ROOT, "weathervane-factor-panel", "daily")
    for f in sorted(os.listdir(d)):
        if f.startswith("levels_"):
            frames.append(pd.read_csv(p("weathervane-factor-panel", "daily", f), index_col=0, parse_dates=True))
    lv = pd.concat(frames).sort_index()
    for c in lv.columns:
        out[c] = (lv[c].dropna(), conv.get(c, "log"))

    def fred(sid, invert=False):
        s = pd.read_csv(p("fred-alfred-macro-series", "fred", f"{sid}.csv"), index_col=0, parse_dates=True)
        s = pd.to_numeric(s.iloc[:, 0], errors="coerce").dropna()
        s = s[s > 0]
        return 1 / s if invert else s

    for name, sid, inv in [("FX_CAD", "DEXCAUS", False), ("FX_AUD", "DEXUSAL", True), ("FX_BRL", "DEXBZUS", False),
                           ("FX_MXN", "DEXMXUS", False), ("FX_INR", "DEXINUS", False), ("FX_KRW", "DEXKOUS", False),
                           ("FX_ZAR", "DEXSFUS", False)]:
        out[name] = (fred(sid, inv), "log")

    def boe(code):
        s = pd.read_csv(p("bank-of-england-database-rates-and-fx", f"{code}.csv"))
        s.index = pd.to_datetime(s.iloc[:, 0], format="%d %b %Y")
        return pd.to_numeric(s.iloc[:, 1], errors="coerce").dropna()

    usd_per_gbp = boe("XUDLUSS")
    for name, code in [("FX_DEM", "XUDLDMS"), ("FX_FRF", "XUDLFFS"), ("FX_ITL", "XUDLILS"), ("FX_ESP", "XUDLSPS"),
                       ("FX_NLG", "XUDLNGS"), ("FX_BEF", "XUDLBFS"), ("FX_ATS", "XUDLASS"), ("FX_IEP", "XUDLIPS"),
                       ("FX_PTE", "XUDLPES"), ("FX_GRD", "XUDLGDS"), ("FX_FIM", "XUDLFMS")]:
        local_per_gbp = boe(code)
        s = (local_per_gbp / usd_per_gbp).dropna()   # local currency per US dollar
        out[name] = (s[s > 0], "log")
    return out


def yn(v):
    """YAML reads unquoted yes/no as booleans."""
    return {True: "yes", False: "no", None: "unknown", "": "unknown"}.get(v, v)


def window_moves(s, conv, market_date):
    """Changes and z-scores over d1 and d5 for one series around market_date."""
    before = s[s.index < market_date]
    after = s[s.index >= market_date]
    if before.empty or after.empty or (after.index[0] - market_date).days > 7 \
            or (market_date - before.index[-1]).days > 10:
        return []
    ch = np.log(s).diff() if conv == "log" else s.diff()
    hist = ch[ch.index < market_date].dropna().iloc[-TRAIL:]
    if len(hist) < MIN_TRAIL:
        return []
    sd = float(hist.std(ddof=1))
    a = float(before.iloc[-1])
    rows = []
    for win, n in (("d1", 1), ("d5", 5)):
        if len(after) < n:
            continue
        b = float(after.iloc[n - 1])
        c = math.log(b / a) if conv == "log" else b - a
        rows.append(dict(window=win, start_date=before.index[-1].date(), end_date=after.index[n - 1].date(),
                         start_level=a, end_level=b, change=c, n_sessions=n, trailing_sd=sd,
                         z=c / (sd * math.sqrt(n)) if sd > 0 else np.nan))
    return rows


# ── Wikidata items ──────────────────────────────────────────────────────────

def load_items(iso):
    if not os.path.exists(os.path.join(ROOT, "wikidata-national-elections", "raw", f"{iso}.csv")):
        return {}
    f = p("wikidata-national-elections", "raw", f"{iso}.csv")
    d = pd.read_csv(f, dtype=str).fillna("")
    items = {}
    for e, g in d.groupby("e", sort=True):  # Wikidata returns rows in no fixed order
        items[qid(e)] = dict(
            wikidata=qid(e), label=g.label.iloc[0],
            dates=sorted({t[:10] for t in g.t if t}),
            imprecise=sorted({t[:10] for t, pr in zip(g.t, g.get("prec", pd.Series(["11"] * len(g), index=g.index)))
                              if t and pr and int(float(pr)) < 11}),
            classes=sorted({c for c in g.clsLabel if c}),
            jurisdictions=sorted({qid(j) for j in g.jur if j}),
            enwiki=next((a for a in g.art if a), ""),
            successful=sorted({s for s in g.succLabel if s}),
            parties=sorted({x for x in g.partyLabel if x}),
            winners=sorted({w for w in g.winLabel if w}))
    return items


def rule_month(rules, label):
    """The date pattern of the include rule that matches label, if it has one."""
    for r in rules["include"]:
        if re.search(r["pattern"], label):
            return r.get("dates")
    return None


def classify(item, rules, country_ids):
    """Return (vote_type, None) if the item is a national vote, else (None, reason)."""
    if item["jurisdictions"] and not set(item["jurisdictions"]) & (set(country_ids) | set(rules.get("jurisdictions_ok", []))):
        return None, "jurisdiction outside the country"
    for r in rules.get("exclude", []):
        if re.search(r, item["label"]):
            return None, f"excluded by pattern {r}"
    for r in rules["include"]:
        if re.search(r["pattern"], item["label"]):
            return r["vote_type"], None
    return None, "no include pattern matched"


# ── ParlGov results ─────────────────────────────────────────────────────────

def load_parlgov():
    el = pd.read_csv(p("parlgov-elections-and-cabinets", "view_election.csv"))
    cab = pd.read_csv(p("parlgov-elections-and-cabinets", "view_cabinet.csv"))
    el = el[el.election_type == "parliament"]
    el["election_date"] = pd.to_datetime(el.election_date)
    cab["start_date"] = pd.to_datetime(cab.start_date)
    pm = cab[cab.prime_minister == 1].drop_duplicates("cabinet_id").set_index("cabinet_id")
    out = defaultdict(list)
    for (cc, eid), g in el.groupby(["country_name_short", "election_id"]):
        g = g.sort_values("seats", ascending=False)
        top = g.iloc[0]
        prev_cab = g.previous_cabinet_id.dropna()
        before = pm.party_name_english.get(int(prev_cab.iloc[0])) if len(prev_cab) else None
        after_cabs = cab[(cab.election_id == eid)].sort_values("start_date")
        after = None
        if len(after_cabs):
            first = after_cabs.cabinet_id.iloc[0]
            after = pm.party_name_english.get(first)
        out[cc].append(dict(date=top.election_date, largest_party=top.party_name_english,
                            largest_party_seat_share=round(100 * top.seats / top.seats_total, 1)
                            if top.seats_total else np.nan,
                            largest_party_vote_share=top.vote_share,
                            pm_party_before=before, pm_party_after=after))
    return out


# ── build ───────────────────────────────────────────────────────────────────

def build(curated_events):
    rules = yaml.safe_load(open(p("weathervane-event-corpus", "elections_rules.yaml")))
    overrides = yaml.safe_load(open(p("weathervane-event-corpus", "elections_overrides.yaml"))) or {}
    ov = {o["wikidata"]: o for o in overrides.get("overrides", [])}
    series = load_series()
    parlgov = load_parlgov()
    curated = defaultdict(list)
    for e in curated_events:
        el = e.get("election")
        if el:
            for q in str(el["wikidata"]).split("|"):
                curated[q].append((pd.Timestamp(str(e["event_date"])), e["event_id"], el))

    today = max(s.index.max() for s, _ in series.values()).strftime("%Y-%m-%d")
    rows, review, moves = [], [], []
    for iso, cr in rules["countries"].items():
        ids = cr["wikidata_ids"]
        items = load_items(iso)
        for a in overrides.get("additions", []):
            if a["country"] == iso:
                key = a.get("wikidata") or "add:" + a["label"]
                items[key] = dict(wikidata=key, label=a["label"], dates=[str(d) for d in a["vote_dates"]], imprecise=[],
                                  classes=[], jurisdictions=[], enwiki=a.get("enwiki", ""), successful=[],
                                  parties=[], winners=[])
                ov.setdefault(key, {}).update(vote_type=a["vote_type"], **{k: a[k] for k in a
                                                if k in ("winner", "winner_party", "result", "note", "market_date",
                                                         "poll_surprise", "incumbent_outcome", "confounded_by")})
        votes = []
        for it in items.values():
            o = ov.get(it["wikidata"], {})
            if o.get("drop"):
                review.append(dict(country=iso, wikidata=it["wikidata"], label=it["label"],
                                   dates="|".join(it["dates"]), reason="dropped by override: " + o.get("note", "")))
                continue
            vt, why = classify(it, cr, ids)
            if o.get("vote_type"):
                vt, why = o["vote_type"], None
            if not vt:
                review.append(dict(country=iso, wikidata=it["wikidata"], label=it["label"],
                                   dates="|".join(it["dates"]), reason=why))
                continue
            dates = [str(d) for d in o["vote_dates"]] if o.get("vote_dates") else it["dates"]
            dates = [d for d in dates if d >= "1926-01-01"]
            if not dates:
                continue
            if len(dates) > 1 and cr.get("multi_date") == "phases":
                dates = dates[-1:]
            if len(dates) > 1 and cr.get("multi_date") == "first":
                dates = dates[:1]
            # dates within three days of the previous one belong to the same vote (voting
            # over several days); a vote is dated on its last day
            merged = []
            for d in dates:
                if merged and (pd.Timestamp(d) - pd.Timestamp(merged[-1])).days <= 3:
                    merged[-1] = d
                else:
                    merged.append(d)
            dates = [d for d in merged if d <= today]
            if r_month := rule_month(cr, it["label"]):
                dates = [d for d in dates if re.match(r_month, d)]
            if len(dates) > 1 and cr.get("multi_date", "rounds") == "rounds" and vt != "referendum":
                for k, d in enumerate(dates):
                    rnd = "first_round" if k == 0 else ("runoff" if k == len(dates) - 1 else f"round_{k + 1}")
                    votes.append(dict(item=it, vote_type=vt, round=rnd, vote_date=d, ov=o))
            else:
                for d in dates:
                    votes.append(dict(item=it, vote_type=vt, round="single", vote_date=d, ov=o))
        # US midterms: House elections with no presidential election on the same day
        pres_days = {v["vote_date"] for v in votes if v["vote_type"] == "presidential"}
        for v in votes:
            if v["vote_type"] == "legislative" and cr.get("midterms") and v["vote_date"] not in pres_days:
                v["vote_type"] = "midterm"
        # one row per country and day
        by_day = defaultdict(list)
        for v in votes:
            by_day[v["vote_date"]].append(v)
        prev_pres_parties = None
        for day in sorted(by_day):
            # the main item: highest-priority vote type, then one that records a winner, then the
            # lowest Wikidata id, so the result does not depend on the order Wikidata returns rows in
            vs = sorted(by_day[day], key=lambda v: (VOTE_PRIORITY.index(v["vote_type"]),
                                                    not (v["item"]["successful"] or v["item"]["winners"]),
                                                    int(v["item"]["wikidata"][1:]) if v["item"]["wikidata"][1:].isdigit() else 0,
                                                    v["item"]["wikidata"]))
            if cr.get("midterms"):
                vs = [v for v in vs if not (v["vote_type"] == "legislative" and day in pres_days)] or vs
            main = vs[0]
            it, o = main["item"], main["ov"]
            wd_ids = "|".join(dict.fromkeys(v["item"]["wikidata"] for v in vs))
            vote_date = pd.Timestamp(day)
            market_date = pd.Timestamp(str(o["market_date"])) if o.get("market_date") \
                else vote_date + pd.Timedelta(days=1)
            if not o.get("market_date") and market_date.dayofweek >= 5:  # a Saturday vote: Monday
                market_date += pd.Timedelta(days=7 - market_date.dayofweek)
            # Wikidata stores some votes with only a year or month (precision below a day);
            # those dates read as the first of the year or month and cannot anchor a window
            date_uncertain = day in it.get("imprecise", []) and not o.get("vote_dates") and not o.get("market_date")
            # results
            winner = "; ".join(it["successful"]) if main["vote_type"] == "presidential" else "; ".join(it["winners"])
            winner_party = "; ".join(it["parties"]) if main["vote_type"] == "presidential" else ""
            largest = dict(largest_party="", largest_party_seat_share=np.nan, largest_party_vote_share=np.nan,
                           pm_party_before="", pm_party_after="")
            incumbent, basis = "unknown", ""
            if main["vote_type"] == "presidential" and main["round"] in ("single", "runoff"):
                # Wikidata lists every party a person has belonged to, so the comparison is
                # made only where both winners have one party, or the same person won again
                person, parties = tuple(it["successful"]), set(it["parties"])
                if prev_pres_parties is not None and person:
                    prev_person, prev_parties = prev_pres_parties
                    if person == prev_person:
                        incumbent, basis = "held", "wikidata: same person re-elected"
                    elif len(parties) == 1 and len(prev_parties) == 1:
                        incumbent = "held" if parties == prev_parties else "lost"
                        basis = "wikidata: party of the winner against the previous winner"
                if person:
                    prev_pres_parties = (person, parties)
            pg_cc = cr.get("parlgov")
            if pg_cc and main["vote_type"] in ("legislative",) and main["round"] in ("single", "runoff"):
                cand = [x for x in parlgov.get(pg_cc, []) if abs((x["date"] - vote_date).days) <= 3]
                if cand:
                    x = cand[0]
                    largest = {k: (x[k] if x[k] is not None else "") for k in largest}
                    if not winner and largest["largest_party"]:
                        winner = f"{largest['largest_party']} (largest party)"
                    if x["pm_party_before"] and x["pm_party_after"]:
                        incumbent = "held" if x["pm_party_before"] == x["pm_party_after"] else "lost"
                        basis = "parlgov: prime minister's party before and after"
            if main["vote_type"] == "referendum":
                incumbent, basis = "not_applicable", ""
            # a curated event links to the vote whose market date is within a week of its
            # anchor (the rounds of one vote can share a Wikidata item)
            ev_id, cur = "", {}
            for q in wd_ids.split("|"):
                for ev_date, eid, el in curated.get(q, []):
                    if el.get("round") and main["round"] != "single" and el["round"] != main["round"]:
                        continue  # the event names a round: link that round only
                    if abs((ev_date - market_date).days) <= 7:
                        ev_id, cur = eid, el
            row = dict(election_id=f"el_{iso.lower()}_{day.replace('-', '')}" + ("" if main["round"] == "single" else f"_{main['round']}"),
                       country=iso, region=cr["region"], vote_date=day, market_date=market_date.date(),
                       vote_type=main["vote_type"], round=main["round"],
                       title=" + ".join(dict.fromkeys(v["item"]["label"] for v in vs)),
                       winner=cur.get("winner") or o.get("winner") or winner,
                       winner_party=cur.get("winner_party") or o.get("winner_party") or winner_party,
                       result=cur.get("result") or o.get("result") or "",
                       incumbent_outcome=cur.get("incumbent_outcome") or o.get("incumbent_outcome") or incumbent,
                       incumbent_basis="curated event" if cur.get("incumbent_outcome") else
                       ("override" if o.get("incumbent_outcome") else basis),
                       poll_surprise=yn(cur.get("poll_surprise", o.get("poll_surprise"))),
                       **largest, curated_event_id=ev_id, wikidata=wd_ids, enwiki=it["enwiki"],
                       market_date_basis="override" if o.get("market_date") else
                       ("date uncertain: Wikidata gives only the year or month" if date_uncertain else "day after the vote"),
                       note=o.get("note", ""), confounded_by=o.get("confounded_by", ""))
            # market impact
            zs1, zs5, signed, signed5 = [], [], [], []
            used = []
            for fspec in ([] if date_uncertain else cr["factors"]):
                (name, sign), = fspec.items()
                if name not in series:
                    continue
                s, conv = series[name]
                ws = window_moves(s, conv, market_date)
                if not ws:
                    continue
                used.append(name)
                for w in ws:
                    moves.append(dict(election_id=row["election_id"], factor=name, adverse_sign=sign, **w))
                    if not np.isfinite(w["z"]):
                        continue
                    (zs1 if w["window"] == "d1" else zs5).append(abs(w["z"]))
                    if sign:
                        (signed if w["window"] == "d1" else signed5).append(sign * w["z"])
            mx1 = max(zs1) if zs1 else np.nan
            mx5 = max(zs5) if zs5 else np.nan
            mx = np.nanmax([mx1, mx5]) if used else np.nan
            if date_uncertain:
                impact = "date_uncertain"
            elif not used:
                impact = "insufficient_data"
            elif mx >= SIGNIFICANT:
                impact = "significant"
            elif mx >= NOTABLE:
                impact = "notable"
            else:
                impact = "negligible"
            score = float(np.mean(signed)) if signed else np.nan
            score5 = float(np.mean(signed5)) if signed5 else np.nan
            use = score5 if (np.isfinite(mx5) and (not np.isfinite(mx1) or mx5 > mx1)) else score
            direction = "" if impact in ("insufficient_data", "negligible") or not np.isfinite(use) else \
                ("risk_off" if use > 0.5 else "risk_on" if use < -0.5 else "mixed")
            local = [f for f in used if f not in REGIONAL_FACTORS]
            row.update(factors_used=";".join(used),
                       measured_on=("local" if local else "regional") if used else "",
                       max_abs_z_d1=mx1, max_abs_z_d5=mx5,
                       risk_off_score_d1=score, risk_off_score_d5=score5, observed_impact=impact,
                       observed_direction=direction)
            rows.append(row)

    # a single-round presidential vote followed by a runoff within 45 days was a first round
    # (Wikidata sometimes splits the rounds across items)
    renamed = {}
    for cc in {r["country"] for r in rows}:
        pres = sorted((r for r in rows if r["country"] == cc and r["vote_type"] == "presidential"),
                      key=lambda r: r["vote_date"])
        for a, b in zip(pres, pres[1:]):
            gap = (pd.Timestamp(b["vote_date"]) - pd.Timestamp(a["vote_date"])).days
            if a["round"] == "single" and b["round"] == "runoff" and gap <= 45:
                a["round"] = "first_round"
                renamed[a["election_id"]] = a["election_id"] = a["election_id"] + "_first_round"
            if a["round"] == "single" and b["round"] == "single" and 0 < gap <= 45:
                a["round"], b["round"] = "first_round", "runoff"
                renamed[a["election_id"]] = a["election_id"] = a["election_id"] + "_first_round"
                renamed[b["election_id"]] = b["election_id"] = b["election_id"] + "_runoff"
    for m in moves:
        m["election_id"] = renamed.get(m["election_id"], m["election_id"])
    EL = pd.DataFrame(rows).sort_values(["vote_date", "country", "election_id"]).reset_index(drop=True)
    MV = pd.DataFrame(moves)
    RV = pd.DataFrame(review).sort_values(["country", "dates", "label", "wikidata"]) if review else pd.DataFrame(
        columns=["country", "wikidata", "label", "dates", "reason"])
    os.makedirs(OUT, exist_ok=True)
    w = dict(index=False, float_format="%.6g", lineterminator="\n")
    EL.to_csv(os.path.join(OUT, "elections.csv"), **w)
    MV.to_csv(os.path.join(OUT, "election_moves.csv"), **w)
    RV.to_csv(os.path.join(OUT, "review.csv"), **w)
    return EL


if __name__ == "__main__":
    ev = yaml.safe_load(open(os.path.join(HERE, "events.yaml")))["events"]
    EL = build(ev)
    print(len(EL), "votes;", EL.observed_impact.value_counts().to_dict())
