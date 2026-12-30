"""The persistence advisory of uplift H, as a reference implementation for the validator and narrator.

advisory(spec, durations, cfg) takes:
  spec       dict with category (scenario category), horizon_months, and optionally shock_types (the
             interpreter's hypothesised shock types, uplift G)
  durations  dict group -> row of category_durations.csv (needs persistence_month,
             unrate_change_last_significant_month, indpro_gap_last_significant_month, event_months)
  cfg        the advisory block of persistence.yaml

and returns None or a dict with the advisory code, the persistence month it rests on, the group that
supplied it, and the narrator's persistence note. The advisory goes in the spec's existing caveats
field; it never blocks.

Rule: raised when the scenario's category is in cfg["categories"], no hypothesised shock type is in
cfg["never_for_shock_types"], and the horizon is shorter than cfg["shortfall_ratio"] times the
persistence month. The persistence month is the larger of the category's and those of the
hypothesised shock types that have one.
"""

CODE = "PERSISTENCE_HORIZON_SHORT"


def advisory(spec, durations, cfg):
    cat = spec["category"]
    types = spec.get("shock_types") or []
    if cat not in cfg["categories"] or set(types) & set(cfg["never_for_shock_types"]):
        return None
    cands = [(f"category:{cat}", durations.get(f"category:{cat}"))]
    cands += [(f"shock_type:{t}", durations.get(f"shock_type:{t}")) for t in types]
    cands = [(g, r) for g, r in cands if r is not None and r.get("persistence_month") not in (None, "")]
    if not cands:
        return None
    group, row = max(cands, key=lambda gr: (float(gr[1]["persistence_month"]), gr[0]))
    months = int(float(row["persistence_month"]))
    if months <= 0 or spec["horizon_months"] >= cfg["shortfall_ratio"] * months:
        return None
    ur = int(float(row["unrate_change_last_significant_month"]))
    ip = int(float(row["indpro_gap_last_significant_month"]))
    parts = []
    if ur:
        parts.append(f"US unemployment was still significantly above its usual path {ur} months later")
    if ip:
        parts.append(f"industrial production was still significantly below trend {ip} months later")
    label = group.split(":", 1)[1].replace("_", " ")
    note = (f"Horizon {spec['horizon_months']:g} months. After past {label} events, " + " and ".join(parts) +
            f" ({int(float(row['event_months']))} event months, against random months).")
    return dict(code=CODE, persistence_month=months, group=group, note=note)
