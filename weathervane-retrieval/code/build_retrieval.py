#!/usr/bin/env python3
"""Build the uplift G retrieval checks: type signatures and the re-ranking evaluation.

1. Type signatures. For each structural shock type (an event's first type), the mean five-session
   move of seven core factors across its events, in trailing-volatility units, with risk-on events
   sign-flipped so every event points the adverse way. Cosine similarity between the signatures,
   set against the editorial compatibility matrix (compatibility.yaml): compatible pairs should
   have more similar signatures than incompatible ones.
2. Re-ranking evaluation (evals.yaml, the WS5 gate). Each query is scored against the corpus with
   a deterministic TF-IDF cosine over event titles and descriptions, standing in for the
   interpreter's embedding; the top events are re-ranked by type (code/rerank.py), and the gate
   checks that compatible events rank above incompatible ones whose similarity is close.

Outputs (in this folder): checks/type_signatures.csv, checks/signature_similarity.csv,
checks/matrix_check.csv, checks/evals.csv, checks/eval_gates.csv, SUMMARY.md, BUILD_INFO.json,
MANIFEST.csv. Fails if an evaluation gate fails.
  python weathervane-retrieval/code/build_retrieval.py
"""
import csv, hashlib, json, math, os, re, sys
from collections import Counter

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rerank as rr  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(HERE)
CORPUS = os.path.join(ROOT, "weathervane-event-corpus")
INPUTS = {}
CORE = ["EQ_US", "VOL_US_EQUITY", "CR_US_BAA_10Y", "RATE_US_10Y", "FX_USD_BROAD", "FX_USDJPY", "CM_BRENT"]
RISK_OFF_CORE = ["EQ_US", "VOL_US_EQUITY", "CR_US_BAA_10Y"]   # moves every adverse event shares
STOP = set("""the and for with from that this into after over its their than then when while which who whom
were was are been has have had but not all any one two out off its also more most such some per via
under amid across about against first since until within without""".split())


def track(p):
    INPUTS[os.path.relpath(p, ROOT)] = hashlib.sha256(open(p, "rb").read()).hexdigest()
    return p


def tokens(text):
    return [w for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 3 and w not in STOP]


class TfIdf:
    def __init__(self, docs):
        self.ids = list(docs)
        toks = [tokens(docs[i]) for i in self.ids]
        df = Counter(w for t in toks for w in set(t))
        n = len(toks)
        self.idf = {w: math.log((n + 1) / (c + 1)) + 1 for w, c in df.items()}
        self.vecs = [self.vec(t) for t in toks]

    def vec(self, toks):
        tf = Counter(w for w in toks if w in self.idf)
        v = {w: c * self.idf[w] for w, c in tf.items()}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norm for w, x in v.items()}

    def query(self, text):
        q = self.vec(tokens(text))
        return {i: sum(q.get(w, 0.0) * x for w, x in v.items()) for i, v in zip(self.ids, self.vecs)}


def signatures(events, moves):
    """Mean adverse-signed five-session z per shock type; an event counts under each of its types."""
    sign = events.set_index("event_id").market_direction.map({"risk_off": 1.0, "risk_on": -1.0})
    tys = events.set_index("event_id").shock_type.str.split(";")
    m = moves[(moves.window == "d5") & moves.factor_id.isin(CORE)].pivot(index="event_id", columns="factor_id", values="z")
    m = m.reindex(columns=CORE)
    m = m.mul(sign.reindex(m.index), axis=0).dropna(how="all")
    m["type"] = tys.reindex(m.index)
    m = m.explode("type")
    sig = m.groupby("type")[CORE].mean()
    n = m.groupby("type").size()
    return sig, n


def cosines(S):
    S = S.fillna(0.0)
    U = S.to_numpy() / np.linalg.norm(S.to_numpy(), axis=1, keepdims=True)
    return pd.DataFrame(U @ U.T, index=S.index, columns=S.index)


def main():
    cfg = yaml.safe_load(open(track(os.path.join(HERE, "compatibility.yaml"))))
    ev_cfg = yaml.safe_load(open(track(os.path.join(HERE, "evals.yaml"))))
    M = rr.load_matrix(cfg)
    events = pd.read_csv(track(os.path.join(CORPUS, "events.csv")))
    moves = pd.read_csv(track(os.path.join(CORPUS, "observed", "daily_moves.csv")))
    yev = yaml.safe_load(open(track(os.path.join(CORPUS, "events.yaml"))))["events"]
    text = {e["event_id"]: f"{e['title']}. {e.get('description', '')}" for e in yev}
    types = dict(zip(events.event_id, events.shock_type.str.split(";")))
    os.makedirs(os.path.join(HERE, "checks"), exist_ok=True)

    # 1. signatures
    sig, n = signatures(events, moves)
    sig.insert(0, "events", n)
    sig.reset_index().rename(columns={"type": "shock_type"}).to_csv(
        os.path.join(HERE, "checks", "type_signatures.csv"), index=False, float_format="%.4f", lineterminator="\n")
    cos = cosines(sig[CORE])
    dis = cosines(sig[[f for f in CORE if f not in RISK_OFF_CORE]])
    rows = []
    for i, a in enumerate(sig.index):
        for b in sig.index[i + 1:]:
            rows.append(dict(type_a=a, type_b=b, compatibility=M[a][b], signature_cosine=float(cos.loc[a, b]),
                             cosine_beyond_risk_off_core=float(dis.loc[a, b]), events_a=int(n[a]), events_b=int(n[b])))
    sim = pd.DataFrame(rows)
    sim.to_csv(os.path.join(HERE, "checks", "signature_similarity.csv"), index=False, float_format="%.4f",
               lineterminator="\n")
    mc = sim.groupby("compatibility").agg(count=("signature_cosine", "size"), mean=("signature_cosine", "mean"),
                                          mean_beyond_core=("cosine_beyond_risk_off_core", "mean")).reset_index()
    mc.to_csv(os.path.join(HERE, "checks", "matrix_check.csv"), index=False, float_format="%.4f", lineterminator="\n")

    # 2. evaluations
    tf = TfIdf({k: text[k] for k in sorted(text)})
    erows, grows = [], []
    for q in ev_cfg["queries"]:
        s = tf.query(q["text"])
        cands = [dict(event_id=k, similarity=v, shock_types=types.get(k, [])) for k, v in s.items()
                 if k not in set(q.get("exclude", []))]
        cands = sorted(cands, key=lambda c: (-c["similarity"], c["event_id"]))[:ev_cfg["top_k"]]
        before = {c["event_id"]: i + 1 for i, c in enumerate(cands)}
        after = rr.rerank(cands, q["hypothesised"], M, cfg["floor"])
        rank = {c["event_id"]: i + 1 for i, c in enumerate(after)}
        for c in after:
            erows.append(dict(query=q["id"], event_id=c["event_id"], shock_types=";".join(c["shock_types"]),
                              similarity=c["similarity"], compatibility=c["compatibility"], score=c["score"],
                              rank_by_similarity=before[c["event_id"]], rank_after=rank[c["event_id"]]))
        comp = [c for c in after if c["compatibility"] >= 1]
        inc = [c for c in after if c["compatibility"] <= cfg["mismatch_at"]]
        pairs = [(a, b) for a in comp for b in inc
                 if a["similarity"] <= b["similarity"] <= ev_cfg["close_ratio"] * a["similarity"]]
        bad = [(a["event_id"], b["event_id"]) for a, b in pairs if rank[a["event_id"]] > rank[b["event_id"]]]
        moved = sum(1 for a, b in pairs if before[a["event_id"]] > before[b["event_id"]])
        grows.append(dict(query=q["id"], hypothesised=";".join(q["hypothesised"]), compatible_in_top=len(comp),
                          incompatible_in_top=len(inc), close_pairs=len(pairs), close_pairs_reordered=moved,
                          violations=len(bad), result="pass" if not bad and comp else "fail",
                          detail="; ".join(f"{a} below {b}" for a, b in bad)))
    evd = pd.DataFrame(erows)
    evd.to_csv(os.path.join(HERE, "checks", "evals.csv"), index=False, float_format="%.4f", lineterminator="\n")
    gates = pd.DataFrame(grows)
    gates.to_csv(os.path.join(HERE, "checks", "eval_gates.csv"), index=False, lineterminator="\n")
    write_summary(sig, mc, sim, evd, gates)
    finish()
    print(f"signatures for {len(sig)} types; evaluation gates: {int((gates.result == 'pass').sum())} of {len(gates)} pass")
    if (gates.result != "pass").any():
        print(gates.to_string())
        sys.exit(1)


def write_summary(sig, mc, sim, evd, gates):
    L = ["# Retrieval: current build", "", "Generated by `code/build_retrieval.py`. The README explains the method.", "",
         "## Evaluation gates (WS5)", "", "| query | hypothesised | compatible in top | incompatible in top | close pairs | "
         "reordered by type | violations | result |", "|---|---|---|---|---|---|---|---|"]
    for r in gates.itertuples():
        L.append(f"| {r.query} | {r.hypothesised} | {r.compatible_in_top} | {r.incompatible_in_top} | {r.close_pairs} | "
                 f"{r.close_pairs_reordered} | {r.violations} | {r.result} |")
    for q, g in evd.groupby("query", sort=False):
        L += ["", f"### {q}: top ten after re-ranking", "", "| rank | was | event | types | similarity | compatibility |",
              "|---|---|---|---|---|---|"]
        for r in g.sort_values("rank_after").head(10).itertuples():
            L.append(f"| {r.rank_after} | {r.rank_by_similarity} | {r.event_id} | {r.shock_types} | {r.similarity:.3f} | "
                     f"{r.compatibility:.1f} |")
    L += ["", "## Type signatures (five sessions, trailing-volatility units, adverse-signed)", "",
          "| type | events | " + " | ".join(CORE) + " |", "|---|---|" + "---|" * len(CORE)]
    for t, r in sig.iterrows():
        L.append(f"| {t} | {int(r.events)} | " + " | ".join("" if pd.isna(r[f]) else f"{r[f]:+.2f}" for f in CORE) + " |")
    L += ["", "## Signature similarity by editorial compatibility", "",
          "Cosine of the type signatures over all seven factors, and over the four beyond the risk-off core "
          f"({', '.join(RISK_OFF_CORE)}) that every adverse event shares.", "",
          "| compatibility | pairs | mean cosine | mean cosine beyond the core |", "|---|---|---|---|"]
    for r in mc.itertuples():
        L.append(f"| {r.compatibility:.1f} | {r.count} | {r.mean:+.2f} | {r.mean_beyond_core:+.2f} |")
    sc = sim[sim.type_a.eq("supply_scarcity") | sim.type_b.eq("supply_scarcity")]
    L += ["", "Pairs with supply_scarcity:", "", "| pair | compatibility | cosine | beyond the core |", "|---|---|---|---|"]
    for r in sc.itertuples():
        L.append(f"| {r.type_a} / {r.type_b} | {r.compatibility:.1f} | {r.signature_cosine:+.2f} | "
                 f"{r.cosine_beyond_risk_off_core:+.2f} |")
    L.append("")
    with open(os.path.join(HERE, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(L))


def finish():
    with open(os.path.join(HERE, "BUILD_INFO.json"), "w") as fh:
        json.dump(dict(script="weathervane-retrieval/code/build_retrieval.py", pandas=pd.__version__,
                       numpy=np.__version__, inputs=dict(sorted(INPUTS.items()))), fh, indent=1, sort_keys=True)
        fh.write("\n")
    rows = []
    for dp, _, fs in os.walk(HERE):
        if os.path.relpath(dp, HERE).split(os.sep)[0] in ("code", "fixtures"):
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
