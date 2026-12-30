# Weathervane retrieval by shock type

Material for uplift G of the literature uplifts addendum (structural shock-type tags and retrieval re-ranking). Every corpus event already carries one or two shock types (`weathervane-event-corpus`). This folder adds four things:

- the compatibility matrix between types;
- a reference implementation of the re-rank and of the validator's type-mismatch rule;
- a check of the matrix against the corpus's own co-movement;
- the retrieval evaluation the WS5 gate asks for.

`code/build_retrieval.py` builds the checks, and the weekly refresh rebuilds them. `SUMMARY.md` gives the current figures.

## Compatibility

`compatibility.yaml` is a symmetric matrix over the nine shock types: 1 on the diagonal, 0.5 for pairs that share a transmission channel or are hard to separate by co-movement, and 0 otherwise. Each 0.5 carries its reason. The zeros that matter most are those of `supply_scarcity`. In the oil-market decomposition of Venditti and Veronese (2020), an oil rise from scarcity comes with equities falling, while risk-sentiment and demand moves take oil and equities the same way.

## Re-rank and validator rule

`code/rerank.py`:

- **Re-rank.** An analogue's compatibility with the scenario is the best match between its types and the interpreter's hypothesised types. Its retrieval score becomes similarity × (0.5 + 0.5 × compatibility), so an incompatible analogue keeps half its similarity, and a compatible one outranks any incompatible one less than twice as similar.
- **Validator.**
  - A spec without a hypothesised shock type fails (`SHOCK_TYPE_MISSING`).
  - Citing an incompatible analogue fails without a `type_rationale` (`ANALOGUE_TYPE_MISMATCH`), and with one it becomes the advisory `ANALOGUE_TYPE_MISMATCH_RECORDED`.
  - Partly compatible analogues raise the advisory `ANALOGUE_TYPE_PARTIAL`.

  These are the WS6 behaviours.

`code/test_rerank.py` tests both.

## Retrieval evaluation (WS5)

The interpreter's embedding model is not in this repository, so the evaluation stands in a deterministic lexical similarity: TF-IDF cosine between the query and each event's title and description. That is enough to reproduce the problem the addendum describes, prose that rhymes across structurally different events. For example, a Strait of Hormuz closure query scores US strikes on Iran in 2025 (risk sentiment) above the Abqaiq attack (supply scarcity) on wording alone.

`evals.yaml` holds three queries (Hormuz closure, regional bank run, growth scare), each with its hypothesised type. The Hormuz query excludes the corpus's own 2026 Hormuz blockade event. For each query, the build takes the 20 most similar events, re-ranks them, and applies the gate: every compatible event must rank above every incompatible event whose similarity is at most 1.5 times its own. The build fails if a query has a violation, or has no compatible event in its top 20. `checks/evals.csv` gives the ranks before and after.

On the current build all three pass. For the Hormuz query, 15 close pairs had an incompatible event above a compatible one on similarity, and all 15 are reordered. The bank-run and growth-scare queries already rank compatible events first.

## Checking the matrix against the data

`checks/type_signatures.csv` gives each type's mean five-session move in seven factors (US equity, VIX, Baa–Treasury spread, 10-year yield, broad dollar, dollar–yen, Brent), in trailing-volatility units. Risk-on events are sign-flipped so every event points the adverse way, and an event counts under each of its types.

- **Every type shares the risk-off core:** equities down, volatility and credit spreads up. So signatures are similar on all seven factors.
- **Beyond that core, the matrix is partly supported.** On the remaining four factors, pairs the matrix calls partly compatible have a mean cosine of 0.48, against 0.32 for incompatible pairs (`checks/matrix_check.csv`).
- **Oil separates scarcity.** Supply scarcity is the only type whose adverse move includes Brent rising (+1.5 standard deviations at five sessions), against +0.1 for risk sentiment and −1.6 for demand. That is the distinction the Hormuz example depends on.
- **Small groups.** Physical and symbolic signatures rest on one and two events, since most physical events have a mixed market direction.

## The ECB risk-sentiment dates

The addendum's free corpus material included the 15 risk dates of Venditti and Veronese (2020, Table 1). Thirteen were already corpus events. The 2019-05-31 date is merged into the May 2019 tariff event, because the windows overlap. The two dates not yet recorded, 2008-09-30 and 2008-10-06, fall inside the one-month window of the TARP rejection event, and its notes now record them with the citation.

## Files

| File | Content |
|---|---|
| `compatibility.yaml` | Types, partly compatible pairs with reasons, re-rank floor, mismatch threshold |
| `evals.yaml` | Evaluation queries, hypothesised types, exclusions, gate settings |
| `checks/evals.csv` | Per query and event: types, similarity, compatibility, score, rank before and after |
| `checks/eval_gates.csv` | The WS5 gate per query |
| `checks/type_signatures.csv`, `checks/signature_similarity.csv`, `checks/matrix_check.csv` | The matrix check |
| `code/rerank.py`, `code/test_rerank.py` | Re-rank and validator reference implementation, tests |
| `SUMMARY.md`, `BUILD_INFO.json`, `MANIFEST.csv` | Figures, input checksums, output checksums (code excluded) |

## References

- Venditti, F. and Veronese, G. (2020), "Global financial markets and oil price shocks in real time", ECB Working Paper 2472.
