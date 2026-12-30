# Weathervane tail asymmetry and the skew_t marginal

Material for uplift F of the literature uplifts addendum (asymmetric severe tails):

- **Evidence.** For groups of corpus events (Weathervane scenario categories, structural shock types, all events), each factor and each window, the downside and upside scales of the events' observed moves, with a bootstrap interval for their ratio and a verdict. Rebuilt every week from the event corpus by `code/build_tail_asymmetry.py`; `SUMMARY.md` gives the current figures.
- **Reference implementation.** `code/skew_t.py`: the `skew_t` marginal family, the derivation derive.py performs from the analogues a spec cites, the asymmetry test and the validator rule. It needs only numpy and scipy, so it can be copied into the engine as it stands.
- **Fixtures.** `fixtures/`: spec distribution fragments for the WS3 validator tests and the WS4 golden fixture with asymmetric mild and severe bands. `code/test_skew_t.py` checks the implementation against them.
- **NFCI check.** `checks/nfci_skewness.csv`: the skewness behind the addendum's "about 1.8", recomputed on the current NFCI vintage.

The engine repository is not part of this repo, so the schema change, derive.py, the Monte Carlo and the validator have to be changed there; the code and fixtures here are what those changes should reproduce.

## The skew_t family

`skew_t(df, loc, scale, skew)` is Hansen's (1994) skewed Student-t, the family named in section 8.1 of the methodology paper, with df > 2, scale > 0 and −1 < skew < 1.

- **skew = 0** gives exactly the symmetric location-scale Student-t `t(df, loc, scale)`, so the new family nests the existing one.
- **For any skew**, the mean is `loc` and the variance is `scale² · df / (df − 2)`, as for the symmetric family. Skew moves probability between the tails without moving the mean or the variance. The median moves away from the mean towards the shorter tail.
- **Sign.** Positive skew gives the longer tail above the centre in the factor's quoting direction (spreads and volatility widening); negative skew gives it below (equities falling). "Downside" and "upside" in this folder always mean below and above the centre as quoted, not adverse and favourable.
- **Construction.** Two halves of one Student-t are joined at the mode, the lower half stretched by (1 − skew) and the upper by (1 + skew).
- **Sampling.** The engine samples a marginal by inverting its copula uniforms, so `ppf` is the function Monte Carlo needs. `rvs` does the same with numpy's PCG64 generator for the fixtures.

The spec change is additive: the marginal `family` field gains the value `skew_t` and the marginal gains the field `skew`. That is a minor version bump of the spec schema, made in the same pull request as the fixture updates, as the addendum requires.

## Derivation from analogues (derive.py)

For financial, credit and geopolitical scenarios, derive.py builds each factor's marginal from the observed moves of the analogues the spec cites (`skew_t.from_moves`):

1. The centre is the median of the moves (weighted, if the analogues carry weights).
2. The downside scale is the root-mean-square deviation of the moves below the centre; the upside scale the same above it.
3. `skew` is the value at which the skew_t has the same ratio of upside to downside scale about its median, at the marginal's df (`skew_from_ratio`). The ratio about the mode would give skew directly, but samples of analogue moves have no usable mode.
4. `scale` gives the standard deviation of the moves about the centre, and `loc` is set so that the distribution's median equals the centre.

`fit_mle` gives maximum-likelihood estimates at fixed df for comparison; with a few dozen analogues the two agree within sampling error, and the moment-based version is the one to use because each step can be shown on the spec card.

Outside those three categories the derived default stays the symmetric t.

## Evidence and the validator rule

`asymmetry_evidence` bootstraps log(upside scale / downside scale) over the analogues (2,000 resamples, seeded from the group, factor and window so the result is reproducible) and counts the asymmetry as evidenced when the two-sided 90% interval excludes zero and there are at least 12 moves. The verdict is `upside`, `downside` or `none`.

`validate_marginal` applies the addendum's rule. The derived default is `skew_t` only in a financial, credit or geopolitical scenario whose cited analogues show evidenced asymmetry, with the skew in the same direction. Any other skewed marginal (|skew| above 0.02) is a departure from the derived default:

| Code | Raised when | Cleared by |
|---|---|---|
| `SKEW_WITHOUT_EVIDENCE` | the analogues show no evidenced asymmetry | a `deviation_rationale` (becomes advisory `SKEW_DEVIATION_RECORDED`) |
| `SKEW_CONTRADICTS_EVIDENCE` | the skew's sign is opposite to the evidenced direction | the same |
| `SKEW_OUTSIDE_CATEGORY` | the scenario category is not financial, credit or geopolitical | the same |
| `SKEW_T_PARAMETERS` | df ≤ 2, scale ≤ 0 or \|skew\| ≥ 1 | nothing |
| advisory `SKEW_EVIDENCE_UNUSED` | a symmetric marginal where the derived default would be skewed | (advisory only) |

## Fixtures

Each fixture is a self-contained spec distribution fragment: category, factor, window, marginal, the analogue moves it was judged on, the evidence result and the expected verdict. They were generated from the corpus by `fixtures/make_fixtures.py` and are not regenerated on each build, so they stay fixed when the corpus changes. Moves are in trailing-volatility units (the corpus's `z`); the engine multiplies loc and scale by the factor's current horizon volatility to get change units, which leaves the skew and the verdicts unchanged.

| Fixture | Case | Expected |
|---|---|---|
| `skew_t_valid` | credit scenario, Baa-Treasury spread, 1 month; analogues show a longer widening tail; marginal as derive.py builds it | valid |
| `skew_t_no_evidence` | geopolitical scenario, same factor; no evidenced asymmetry; skewed marginal, no rationale | fails, `SKEW_WITHOUT_EVIDENCE` |
| `skew_t_no_evidence_with_rationale` | the same with a rationale | valid, advisory |
| `skew_t_contradicts_evidence` | credit scenario, US equity; analogues skewed to the downside, marginal to the upside | fails, `SKEW_CONTRADICTS_EVIDENCE` |
| `skew_t_outside_categories` | energy and supply scenario, broad dollar; evidence present but category not eligible | fails, `SKEW_OUTSIDE_CATEGORY` |
| `t_with_unused_evidence` | credit scenario, spread, symmetric marginal | valid, advisory `SKEW_EVIDENCE_UNUSED` |
| `golden_asymmetric_bands` | the valid fixture's skew_t against the symmetric t with the same median, df and scale: analytic and Monte Carlo quantiles for mild (25th and 75th percentiles), central and severe (1st and 99th) cases, seed and draw count | severe upside at least 1.5 times severe downside under skew_t; equal under t |

These cover the addendum's gates: WS3 (skew_t fixtures validate; a skewed marginal without analogue evidence fails without a rationale) and WS4 (a golden fixture in which the skewed marginal gives visibly asymmetric mild and severe bands). The engine's tests should load the same files.

## What the evidence shows

Read with `SUMMARY.md`.

- **Pooled over equity, volatility and credit factors**, with moves signed so that adverse is positive, the adverse tail is longer than the favourable one for financial and credit events at every window from one session to three months, with intervals clear of one.
- **At 12 and 24 months the asymmetry goes.** No group shows a longer adverse tail at 12 months, and at 24 months several show a longer favourable tail: the recoveries. A skewed marginal derived at one horizon does not carry over to another, so derive.py should take the evidence at the spec's horizon, which matters for the 12-month and 24-month windows of uplift H.
- **Geopolitical events** show it only at three months. There are about two dozen of them in the corpus, so few factor-window cells reach the 12-move threshold with an interval that excludes one, and few geopolitical marginals will default to skew_t under the rule.
- **The asymmetry is not confined to the three eligible categories.** Policy and macro-and-physical events show a longer adverse tail at every window up to three months, and energy and supply events at three months. The corpus is a collection of shocks, mostly adverse ones, and that alone gives a longer adverse tail about the median. The restriction to financial, credit and geopolitical scenarios comes from the addendum, not from this evidence; the table keeps the other categories so the choice can be revisited.
- **By factor**, the evidenced cells in financial and credit scenarios are mostly downside for equities, yields and risk currencies, and upside for volatility and credit spreads.

## The NFCI figure

The addendum's "skewness ≈ 1.8" comes from Corsello and Nispi Landi (2017, footnote 17), who report a skewness of 1.77 for the NFCI over their quarterly sample, 1973Q1 to 2016Q3. That figure describes the **level** of the index (many small negative readings in loose conditions, a few large positive readings in tight ones), not the distribution of its shocks, as the addendum describes it. On the current vintage the quarterly level over the same sample has skewness close to the published figure; the quarterly AR(1) innovation is also right-skewed but less so, and the plain quarterly change is close to symmetric. `checks/nfci_skewness.csv` gives all of these. The build fails if the quarterly level over the paper's sample has skewness below 1.0, which would mean the NFCI has been revised enough to remove the premise.

## Files

| File | Content |
|---|---|
| `groups.yaml` | Scenario categories (from corpus categories) and which may default to skew_t; windows; adverse direction by factor class; NFCI check settings |
| `evidence.csv` | Per group, factor and window: n, centre, downside and upside scales, ratio and 90% interval, implied skew at df 5, sample skewness, verdict, derived family |
| `group_members.csv` | The events in each group |
| `checks/pooled_adverse.csv` | Pooled adverse-signed moves per group and window, bootstrapped over events |
| `checks/nfci_skewness.csv` | NFCI skewness on the current vintage against the published value |
| `code/skew_t.py` | Reference implementation |
| `code/test_skew_t.py` | Tests: distribution, derivation, evidence, fixtures |
| `fixtures/` | Engine fixtures and the script that made them |
| `SUMMARY.md`, `BUILD_INFO.json`, `MANIFEST.csv` | Figures, input checksums and settings, output checksums (code and fixtures excluded) |

Run the tests with `python -m unittest discover -s weathervane-tail-asymmetry/code -p "test_*.py"`. The build is deterministic: the same inputs give byte-identical outputs.

## References

- Corsello, F. and Nispi Landi, V. (2017), "Labor market and financial shocks: a time-varying analysis", SSRN 3006609.
- Hansen, B. E. (1994), "Autoregressive conditional density estimation", *International Economic Review* 35(3), 705-730.
