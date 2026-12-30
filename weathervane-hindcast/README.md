# Weathervane hindcast harness

Uplift I of the literature uplifts addendum: a test of whether Weathervane's shock propagation resembles what happened. For each corpus event with daily factor moves, the harness builds the spec the addendum describes. Its primary is the event's realised move in one factor. It propagates that move to every other factor with a realised move, in the way the methodology paper and the worked example specify, and scores the predictions against the realised moves. Errors and band coverage are reported by event group, covariance regime and conditioning method, and checked against a committed baseline.

`code/build_hindcast.py` builds it from the event corpus, the factor panel and the covariance references; `SUMMARY.md` gives the current figures. The "Hindcast" workflow runs it every night and on pull requests that touch its inputs, and the weekly refresh commits the rebuilt results.

The engine repository is not part of this repo, so the harness reimplements the propagation from the methodology paper (section 7) and the worked example (section 2.3) rather than calling the engine. It reuses the covariance build's own estimation code, so the references are those the engine would use. When the engine's harness exists it should reproduce these numbers on the same inputs, and this folder then becomes its reference results.

## Method

**Events.** Every corpus event with daily data anchored on or after 1 January 1992, scored over the 5-session and 1-month windows of `observed/daily_moves.csv`. Earlier events do not have enough daily history before them to estimate a point-in-time stress reference.

**Primary.** One factor per event, as in the compact primary sets the methodology recommends, chosen by `hindcast.yaml` from the event's first shock type and its region. For example, credit-supply events take the Baa–Treasury spread, uncertainty events the VIX, supply-scarcity events Brent, and monetary events the 2-year yield of the region (or its currency where no yield is in the panel). "Equity" means the region's equity factor. If the first choice has no realised move, the next in the list is taken. Per-event overrides go in `primary_overrides`, with a reason. The horizon h is the primary's number of sessions in the window.

**Covariance references.** Two kinds of estimate:

- **Point in time**: for each event, the daily references are re-estimated from the panel's daily changes before the event's anchor session. The masks come from the corpus events anchored before it, and the covariance build's own estimator is used (sparse Stambaugh, Ledoit–Wolf shrinkage, Higham repair). Nothing after the event enters its prediction.
- **In sample**: the committed references in `weathervane-covariance-references`, estimated on the full history, including the event itself.

Four regimes are scored: full, calm, stress, and the reference for the event's first shock type (`shock_type`). A regime is skipped when its point-in-time mask has fewer than 250 sessions or too few factors.

**Propagation** (p = 1 primary, Σ = h × the daily covariance):

- *Mean conditioning*: μ_j = Σ_jP / Σ_PP × s_P.
- *Quantile conditioning* (`quantile`; uplift A as written in v0.5 and v0.6): μ_j + side_j · |T⁻¹_{ν+1}(τ)| · √(α Σ_jj·P) · |ρ_j|. Here τ = F(s_P) under a Student-t fitted to the primary's non-overlapping h-session moves before the event (or over the whole history, in sample), kept within [0.005, 0.995]. The other terms are α = (ν + m)/(ν + 1) and m = s_P² / Σ_PP. The copula degrees of freedom ν are those estimated for each daily reference (`weathervane-covariance-references/references.csv`): 6.3 full, 9.3 calm, 4.7 stress, 3.9 to 5.1 by shock type on the current build. The point-in-time references use the in-sample estimate for their regime, so ν is the one input estimated with hindsight. The gate quantities are also reported at fixed ν of 3, 5, 8, 12 and 30 (`checks/copula_df_sensitivity.csv`). side_j is +1 where μ_j ≥ 0 and −1 otherwise.
- *Adverse quantile* (`adverse_quantile`; uplift A as revised in addendum v0.7): μ_j + side_j · T⁻¹_{ν+1}(0.95) · √(α Σ_jj·P), the conditional 95% quantile on the side the conditional mean points to. It makes a claim that can be checked: the realised move should lie beyond it 5% of the time.
- *Band*: μ_j ± T⁻¹_{ν+1}(0.95) · √(α Σ_jj·P), the 90% interval of the conditional t.
- *No move*: predicts zero for every secondary. This is the benchmark.

The formulas are in `code/propagation.py`, written so the engine can copy it.

**Scores.** Errors are divided by the factor's unconditional h-session standard deviation from the committed full daily reference. This yardstick is not used in any prediction; it only lets errors be averaged across factors. For each group of events, the harness reports:

- the mean and root-mean-square error;
- the error relative to the no-move benchmark;
- the share of realised moves inside the band (nominal 0.90);
- the share of large moves (at least half a standard deviation) whose sign is right;
- for quantile conditioning, the **overshoot** share: how often the realised move lies beyond the mean prediction in the direction the quantile term pushes. If crisis co-movement is stronger than average, as uplift A assumes, this share should be well above one half;
- for each case construction, the **exceedance** it claims (the conditional quantile level its value sits at) against the exceedance observed, and its quantile (pinball) loss.

**Groups.** All events, risk-off events (the corpus's crisis set, the one that defines the stress mask), the scenario categories of `weathervane-tail-asymmetry/groups.yaml`, and shock types.

**Tests of uplifts A and E** (`checks/comparisons.csv`). These use risk-off events and point-in-time references, and also the subset whose primary move was severe (beyond the 5th or 95th percentile). Each test compares two variants paired by event, on the factors both scored, with a 90% bootstrap interval over events:

- quantile against mean conditioning under each reference;
- stress against calm and full references under each method;
- the two uplifts together against neither;
- propagation against no move.

## What it shows

Read with `SUMMARY.md`; the points below hold on the build committed with this folder.

- **Propagation beats no move, modestly.** With mean conditioning, errors on risk-off events are 6–8% below the no-move benchmark at both windows, and 10–15% below on events with a severe primary. Between 58% and 69% of large moves get the right sign, depending on window and reference. For geopolitical events at one month, propagation does no better than no move.
- **Quantile conditioning as written (uplift A in v0.6) does not beat mean conditioning.** It has higher error on risk-off events, under every reference and at both windows, and the gap is largest on the severe events it is meant for. The overshoot share is close to one half: realised moves fall either side of the mean prediction about equally, so the evidence does not support pushing secondaries further into the tail. The addendum's test, that it should measurably beat mean conditioning on crisis events, is not met. Addendum v0.7 revises uplift A (next section).
- **The stress reference (uplift E) helps a little at one month.** At one month, mean conditioning through the stress reference has slightly lower error than through the calm reference on risk-off events, and more so on severe ones. At five sessions there is no difference. The stress and shock-type bands are wider than they need to be (0.93 to 0.97 coverage for a 0.90 band on risk-off events), the full band is about right (0.90 to 0.92) and the calm band slightly narrow (0.87 to 0.89).
- **Look-ahead matters little.** Point-in-time and in-sample references give errors within a few hundredths of each other, so the committed full-history references are not flattering the propagation.

## Uplift A, revised

The diagnostics in `checks/` (risk-off events, point-in-time references) are the evidence for the revision in addendum v0.7.

- **No push.** Scaling the severity-matched push by κ, the error is lowest at κ = 0 for severe events under the full and stress references at both windows, and at κ between −0.25 and +0.5 elsewhere (`push_scaling.csv`). At κ = 1, uplift A as written, the error is up to 0.49 standard deviations higher.
- **The conditional mean is roughly right for severe primaries, and too small for moderate ones.** Regressing realised on predicted moves under the calm, full and stress references gives slopes near 1 for severe primaries at five sessions (1.0 to 1.1). At one month the slopes for severe primaries are below 1 (0.66 calm, 0.76 full, 0.88 stress). For moderate risk-off primaries at one month they are above 1, at about 1.4 to 1.5 (`calibration_slope.csv`). Stronger co-movement in crises shows up for moderate moves, not as extra push on severe ones. The stress reference is the least biased on severe events.
- **The dispersion scale α is needed.** With α, the 90% band covers 0.85 to 0.91 of realised moves on severe events at five sessions (calm, full and stress) and 0.90 to 0.97 at one month. With α = 1 it covers 0.68 to 0.81 at five sessions (`band_scale.csv`). Severity belongs in the width of the conditional distribution, which grows with the Mahalanobis size of the primary.
- **The v0.6 severe case is a mild quantile.** Read as a quantile of the conditional distribution, the severity-matched value sits on average between the 54th and 73rd percentile, not the 99th, because the push is scaled by |ρ_j| (`case_calibration.csv`; the fixture shows levels from 0.73 to 0.98 for a 99.5th-percentile primary).

Uplift A, revised: secondaries in every deterministic case are set at the conditional mean under the scenario's regime reference, with the conditional band around them, and α retained. Where a single conservative secondary vector is wanted, the severe case adds the **adverse conditional quantile** at a stated level (default 95%) on the side of the conditional mean. That vector claims an exceedance rate the hindcast can check. As in v0.6, it is a per-factor tail case, not a joint outcome.

**Gates** (`checks/gates.csv`; the build fails if one fails). Both apply to risk-off events, point-in-time references, under the full and stress references, at both windows:

- **A1**: the adverse-quantile case is exceeded at a rate within 0.03 of the nominal 5%. On this build the rate is 0.032 to 0.047.
- **A2**: on events with a severe primary, the 90% band covers at least 0.87. On this build it covers 0.89 to 0.97.

**Sensitivity to ν** (`checks/copula_df_sensitivity.csv`). The gates hold at the estimated ν and at any fixed ν up to 5, and A2 starts to fail at about 8. At ν = 12, the severe-primary band under the full reference covers 0.83 at five sessions, and at ν = 30 (close to a Gaussian copula) it covers 0.76. A1 stays within its tolerance at every ν tried; exceedance rises from 0.03 at ν = 3 to 0.07 at ν = 30. If the engine's own estimate of ν comes out much above the values here, its bands will be too narrow on severe events.

`fixtures/propagation_revised_a.json` is the engine fixture. It holds a primary (US equity) with mild, central and severe moves over five sessions, under the full, calm and stress daily covariances copied into the file. For each case it records the conditional mean and scale, m, α, the band, the adverse quantile and its claimed level, and the v0.6 severity-matched value. `code/test_propagation.py` checks the reference implementation against it.

## Two primaries and super-additivity

A scenario usually has more than one primary, and v0.6 §9 says compound shocks are super-additive: two shocks together do more than linear propagation of both implies. The harness gives each event a second primary and propagates both jointly (`conditional_joint` in `code/propagation.py`):

- If the event has a second shock type, the second primary is that type's primary.
- Otherwise it is the complement of the first primary's class, for example the Baa–Treasury spread for an equity primary.

Results are in `checks/two_primary_comparisons.csv`, `checks/super_additivity.csv` and `two_primary_scores.csv.gz`, all on the point-in-time references.

- **A second primary helps a little.** Adding it lowers the error on the remaining factors by 0.03 to 0.07 standard deviations on all events, paired by event, under every reference and at both windows.
- **Summing two single-primary predictions is worse than propagating both jointly.** This is what adding two specs' shock vectors would do. The difference is small (+0.005 to +0.021) but holds under every reference at one month, because summing counts the primaries' shared component twice. This supports v0.6's rule that summing is not on the menu.
- **No super-additivity in market moves.** Compound events have both primaries beyond their own 10th or 90th percentile (31 of 158 at one month). The slope of realised on joint predicted moves is no higher for them than for other events. At one month it is lower: 0.61 against 0.93 under the full reference and 0.75 against 1.08 under stress, with intervals excluding zero. At five sessions the two are the same. The joint band covers 0.91 to 0.96. The evidence v0.6 cites concerns macroeconomic damage from uncertainty and financial shocks together. It may hold there; it does not show up in the corpus's market moves.

## Choosing the reference by shock type

The shock-type references (uplift E's masks by shock type) exist for five types, and so for about half the events. `checks/comparisons.csv` compares them with the stress, full and calm references, paired on the events and factors both cover. With mean conditioning, the shock-type reference has lower error than the stress reference by 0.010 to 0.015 standard deviations, at both windows and on all events and risk-off events. The interval excludes zero in most of these comparisons. Against the calm reference the advantage is 0.015 to 0.028. On risk-off events with a severe primary over five sessions, it is 0.049 against stress. The gain is small and consistent, which supports selecting the reference by stated shock type where one exists, as the covariance README already suggests. Their bands are wide (0.95 to 0.97 coverage).

## Baseline

`baseline/events.csv` lists the event-windows scored when the baseline was set, and `baseline/summary.csv` holds the summary for them. Each build recomputes the summary on those event-windows only, so events added to the corpus later do not move it. Separately from the gates, it fails if any cell's mean error rises by more than 2%, or its band coverage moves by more than 0.02, against the baseline (`checks/baseline_diff.csv`; tolerances in `hindcast.yaml`). Point-in-time results for past events change only if the corpus changes before them or past data are revised. A failure therefore means that a method, the corpus or the data have changed what Weathervane would have predicted. Whoever made the change should look at `checks/baseline_diff.csv` and, if the change is intended, reset the baseline:

```
python weathervane-hindcast/code/build_hindcast.py --update-baseline
```

## Files

| File | Content |
|---|---|
| `hindcast.yaml` | Windows, copula df, severity cap, band, primary rules and overrides, baseline tolerances |
| `scores.csv.gz` | Point in time: one row per event, window, regime, method and secondary factor, with the realised and predicted move, band, standardised absolute error, inside-band, sign and overshoot flags (gzip, deterministic) |
| `events.csv` | Point in time: one row per event, window, regime and method, with the primary, its move, horizon, severity percentile, Mahalanobis m, α, and the event's error and coverage |
| `summary.csv` | Aggregates by event group, estimation, regime, method and window |
| `checks/comparisons.csv` | The uplift A and E tests |
| `checks/baseline_diff.csv` | The current results against the baseline |
| `checks/gates.csv` | The revised uplift A gates |
| `checks/calibration_slope.csv`, `checks/push_scaling.csv`, `checks/band_scale.csv`, `checks/case_calibration.csv` | The uplift A diagnostics |
| `checks/copula_df_sensitivity.csv` | Gate quantities at fixed copula degrees of freedom |
| `checks/two_primary_comparisons.csv`, `checks/super_additivity.csv`, `two_primary_scores.csv.gz` | The two-primary hindcast |
| `code/propagation.py`, `code/test_propagation.py` | The propagation reference implementation and its tests |
| `fixtures/` | The revised uplift A engine fixture and the script that made it |
| `baseline/` | The committed baseline |
| `SUMMARY.md`, `BUILD_INFO.json`, `MANIFEST.csv` | Figures, input checksums and settings, output checksums (code and fixtures excluded) |

Per-factor and per-event rows are kept for the point-in-time estimates only. The in-sample references change with every weekly refresh, and their aggregates are in `summary.csv`. The build takes about two minutes and is deterministic: the same inputs give byte-identical outputs.

## Limits

- At most two primaries per event, chosen by rule.
- Daily covariances are scaled by h, so autocorrelation in daily changes over the window is ignored, as in the engine's convention.
- The copula degrees of freedom come from the in-sample references, so they use hindsight; the gates are reported at fixed values too.
- The corpus records each event's anchor session and windows, but not what an analyst would have known on the day. The point-in-time references also use the editorial classification (risk-off, shock type) of earlier events as it stands now.
