"""Reference implementation of shock-type re-ranking and the type-mismatch rule (uplift G).

  load_matrix(cfg)            the symmetric compatibility matrix from compatibility.yaml
  compatibility(M, hyp, ana)  best compatibility between the hypothesised types and an analogue's types
  rerank(cands, hyp, M, floor)
                              cands: list of dicts with event_id, similarity, shock_types. Returns them with
                              compatibility and score = similarity x (floor + (1 - floor) x compatibility),
                              sorted by score (ties by similarity, then event_id)
  validate_citations(spec, types_by_event, M, cfg)
                              spec: dict with hypothesised_shock_types and analogues (list of dicts with
                              event_id and optional type_rationale). Returns (errors, advisories).
"""


def load_matrix(cfg):
    t = cfg["types"]
    M = {a: {b: (1.0 if a == b else 0.0) for b in t} for a in t}
    for a, b, _ in cfg["partial"]:
        M[a][b] = M[b][a] = 0.5
    return M


def compatibility(M, hyp, ana):
    if not hyp or not ana:
        return 0.0
    return max(M[h][a] for h in hyp for a in ana)


def rerank(cands, hyp, M, floor):
    out = []
    for c in cands:
        comp = compatibility(M, hyp, c["shock_types"])
        out.append(dict(c, compatibility=comp, score=c["similarity"] * (floor + (1 - floor) * comp)))
    return sorted(out, key=lambda c: (-c["score"], -c["similarity"], c["event_id"]))


def validate_citations(spec, types_by_event, M, cfg):
    errors, advisories = [], []
    hyp = spec.get("hypothesised_shock_types") or []
    if not hyp:
        errors.append(("SHOCK_TYPE_MISSING", "the spec states no hypothesised shock type"))
        return errors, advisories
    for a in spec.get("analogues", []):
        comp = compatibility(M, hyp, types_by_event.get(a["event_id"], []))
        if comp <= cfg["mismatch_at"]:
            if (a.get("type_rationale") or "").strip():
                advisories.append(("ANALOGUE_TYPE_MISMATCH_RECORDED", a["event_id"]))
            else:
                errors.append(("ANALOGUE_TYPE_MISMATCH", f"{a['event_id']} has types "
                               f"{types_by_event.get(a['event_id'])}, incompatible with {hyp}; a type_rationale is required"))
        elif comp < 1:
            advisories.append(("ANALOGUE_TYPE_PARTIAL", a["event_id"]))
    return errors, advisories
