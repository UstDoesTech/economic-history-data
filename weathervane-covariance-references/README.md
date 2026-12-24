# Weathervane covariance references

Regime-tagged covariance matrices for Weathervane's shock propagation, built from [`weathervane-factor-panel`](../weathervane-factor-panel) and [`weathervane-event-corpus`](../weathervane-event-corpus). This is uplift E of the literature uplifts addendum: one covariance for calm periods, one for stress and one for the full sample, with stress defined mechanically by the corpus, plus references masked by the corpus's structural shock types.

The engine propagates a scenario's primary shocks to every other factor through the covariance it selects. A matrix estimated over calm days gives a severe scenario calm-day correlations. These references let the interpreter pick the one that matches the scenario, and record which it picked.

Rebuilt every week by the "Refresh open sources" workflow, after the panel and the corpus.

## Files

| File | Contents |
|---|---|
| `references.csv` | One row per reference: frequency, regime, periods, first and last period, events contributing, factors, shrinkage intensity, smallest eigenvalue, condition number |
| `covariances.csv` | Reference × factor × factor (both triangles): covariance, correlation, pairwise sample correlation, pairwise observations |
| `factors.csv` | Reference × factor: whether it is in the reference, observations, observations its estimation step used, corpus events its sample spans, the factors it was regressed on, standard deviation used, own-sample standard deviation, annualised volatility, mean |
| `exclusions.csv` | Factors left out of every reference and observations set to missing, with the reason; exact combinations come with their formula |
| `mask_events.csv` | The events whose windows make up each mask, with window start and end |
| `masks/daily.csv`, `masks/weekly.csv`, `masks/monthly.csv` | Membership of every period in every mask (1 or 0) |
| `checks/gate.csv` | Stress against calm equity–credit correlation (the build fails if daily or weekly does not pass) |
| `checks/regime_contrast.csv` | Selected correlations in every reference, and volatility relative to calm |
| `checks/asynchrony.csv` | Daily against weekly correlation for pairs that close in different time zones |
| `checks/unlisted_stress.csv` | Market stress inside the calm mask: candidate events for the corpus |
| `checks/not_estimated.csv` | Masks with too little data for a reference, and why |
| `BUILD_INFO.json`, `MANIFEST.csv` | Library versions, input hashes, output hashes |

Reference ids are `<frequency>_<regime>`: for example `daily_stress`, `weekly_calm`, `daily_type_supply_scarcity`.

## The references

| Frequency | full | calm | stress | Shock-type references |
|---|---|---|---|---|
| daily (from 29 June 1990) | 9,519 sessions | 6,184 | 1,459 (54 events) | supply_scarcity (408 sessions, 14 events), credit_supply (483, 14), monetary (569, 22), risk_sentiment (1,166, 44) |
| weekly (from 29 June 1990) | 1,905 weeks | 1,196 | 288 (54 events) | supply_scarcity (80 weeks), credit_supply (94), monetary (116), risk_sentiment (229) |
| monthly (from 1871) | 1,871 months | 1,625 | 107 (63 events) | monetary (44 months), risk_sentiment (77) |

Daily and weekly references have 30 to 36 factors; monthly references have 17. The demand, fiscal, physical, uncertainty and symbolic shock types have too few periods for a reference at any frequency (`checks/not_estimated.csv`), and so does credit_supply at monthly frequency, where only 2 of the 17 monthly factors have enough history in its 42 months.

## How the masks are built

Every rule uses only fields the corpus already records, so changing the corpus changes the masks and nothing else does.

- **Event window.** From the event's anchor session, 21 sessions for `window_profile: standard` and 63 for `long` and `slow`. Events with only monthly data are left out of the daily and weekly masks.
- **stress.** Sessions inside the window of any event with `market_direction: risk_off`. The addendum asks for "crisis-category" events; the corpus has no crisis flag, and risk-off (equities down, volatility and spreads up) is its closest field.
- **calm.** Sessions outside the window of every event whose `market_direction` is not `negligible`, and outside the 21 sessions after each such window.
- **type_\<shock_type\>.** Sessions inside the window of any non-negligible event that lists the shock type, in either direction. The scarcity mask therefore includes supply restored as well as supply lost (the April 2026 ceasefire as well as the Hormuz blockade). An event with two shock types is in both masks.
- **full.** Every session.
- **Weekly.** Weeks end on Friday; a week's change is the sum of its daily changes. A week is in the stress or type mask if at least half its sessions are, and in the calm mask only if all of them are.
- **Monthly.** A month is in an event's window if it shares at least 10 days with the 30 calendar days (standard) or 91 days (long, slow) from the event date. It is calm if it shares no day with any non-negligible event's window plus 30 days. Monthly masks use event dates, so they include the events before the daily panel starts (1873 onward).

Daily and weekly references are estimated from 29 June 1990, the first day of `EQ_EUROPE`. Before then the panel has no European equity, UK yield or euro series, and a covariance spanning 1926 to 2026 mixes regimes the propagation should not mix. The masks files still cover the panel from 1926, and the pre-1990 stress windows (1929, 1931, 1987 and others) are in the monthly references.

## Estimation

1. **Histories of different length.** Factors enter in order of first observation in the mask. Each is regressed on the earlier factors most correlated with it: at most 8, and no more than one per 10 periods it has. The regression runs over the periods where it and they are all observed, and its row of the covariance is the regression applied to the earlier block, plus residual variance. This is Stambaugh's (1997) construction, which follows Anderson (1957). The maximum-likelihood version regresses on every earlier factor; with 30 earlier factors and a few hundred observations, it overfit the 2023-onward OAS series badly enough to inflate their volatility up to 12 times, so the regressor set is limited. Any choice of regressors keeps the matrix positive semi-definite.
2. **Shrinkage.** The resulting correlation matrix is shrunk toward a constant correlation by Ledoit and Wolf's (2004) analytic intensity, computed on the correlation scale (so units do not matter) with each pair's own observations. Intensities run from 0.016 (daily full) to 0.27 (monthly monetary).
3. **Repair.** If the shrunk matrix had an eigenvalue below 10⁻⁶, it would be replaced by the nearest correlation matrix (Higham 2002). None of this build's references needed it. Condition numbers run from 18 to 525.
4. **Covariance.** Correlation × the two factors' standard deviations from step 1.

Covariances are per period, in the panel's units: log change for prices, indices and volatility; percentage points for yields and spreads. Annualised volatility in `factors.csv` uses 252, 52 and 12 periods a year.

**Factors left out of every reference** (`exclusions.csv`): the fed funds rate, Bank Rate and SONIA, whose changes are policy decisions; and three spreads that are exact sums of other factors (`CR_US_BAA_AAA` daily; `CR_US_BAA_YIELD` and `CR_US_AAA_YIELD` monthly), whose covariances follow from the formula given. The build checks each formula still holds exactly. The yuan's move on 3 January 1994, when China unified its official and swap-market rates, is set to missing: it was a change in what the series measures, and on its own it more than doubled the yuan's volatility.

## Using them in Weathervane

- **Selection.** The interpreter picks a reference by scenario category and stated shock type: a supply-scarcity scenario takes `type_supply_scarcity`, a credit or banking scenario `type_credit_supply`, a severe scenario of any other type `stress`. Where the shock type has no reference (demand, fiscal, physical, uncertainty, symbolic), use `stress` for a severe case and `full` otherwise, and say so on the spec card. The addendum's validator rule applies: a severe financial or geopolitical scenario paired with `calm` gets a mandatory caveat.
- **Frequency.** Prefer weekly for anything that pairs factors closing in different time zones. Daily correlations between US and European factors are understated because Europe closes first (`checks/asynchrony.csv`): over the full sample, US–Europe equity is 0.53 daily and 0.72 weekly, US–UK 10-year yields 0.51 and 0.65. US–developed equity, which closes at a similar time, barely moves (0.86 and 0.88).
- **Horizon.** The matrices are per period. Scaling to a scenario horizon is the engine's job, under its frequency conventions.
- **Short histories.** Check `events_in_sample` and `estimation_obs` in `factors.csv`. The ICE BofA OAS series start in December 2023 (FRED publishes three years), so in the stress and type references they rest on 5 to 8 events from 2025 and 2026. They are in daily `stress`, `type_risk_sentiment` and `type_supply_scarcity`, with volatility 1.3 to 2 times what they showed in those events. That is the regression on Baa spreads, equities and VIX carrying the 1990–2026 stress history (2008 included) across. They have too few weeks for any weekly stress or type reference; there, use `CR_US_BAA_10Y`.
- **Status.** Every corpus entry is still a draft, so every mask is too.

## Checks on this build

**Gate (uplift E, WS2).** Stress must show an equity–credit correlation at least 0.10 more negative than calm. Enforced for daily and weekly; reported for monthly, where both series are monthly averages and the calm correlation is already strong.

| Frequency | Pair | Calm | Stress | Difference | Result |
|---|---|---|---|---|---|
| daily | EQ_US, CR_US_BAA_10Y | −0.11 | −0.25 | −0.14 | pass |
| weekly | EQ_US, CR_US_BAA_10Y | −0.21 | −0.39 | −0.17 | pass |
| monthly | EQ_US_SP_COMPOSITE, CR_US_BAA_GS10 | −0.39 | −0.49 | −0.10 | pass (not enforced) |

**Volatility in stress relative to calm** (daily / weekly): US equity 2.00 / 2.00, European equity 1.84 / 2.08, Baa spread 1.71 / 2.29, Brent 1.71 / 1.69, VIX 1.50 / 1.49, US 10-year 1.32 / 1.32, broad dollar 1.18 / 1.30.

**Oil and equities under the scarcity mask.** The model and worked-example paper's synthetic illustration has the oil–equity correlation positive in calm and pooled stress and negative under the scarcity mask. On the real data:

| Correlation | daily calm | daily stress | daily scarcity | weekly calm | weekly stress | weekly scarcity |
|---|---|---|---|---|---|---|
| US equity, Brent | 0.04 | 0.17 | 0.05 | 0.07 | 0.19 | 0.08 |
| Brent, VIX | −0.03 | −0.14 | 0.08 | −0.01 | −0.13 | 0.03 |
| US equity, broad dollar | −0.04 | −0.26 | −0.39 | 0.00 | −0.48 | −0.55 |
| US equity, US 10-year | 0.11 | 0.25 | 0.14 | 0.11 | 0.10 | −0.08 |

The pooled stress reference does carry the positive oil–equity correlation that turns an oil spike into an equity rally, and the scarcity mask removes it, but to about zero rather than below it. The scarcity mask's distinct sign is in oil against volatility: oil up with VIX up. Under the scarcity reference, an oil shock propagates to equities mainly through the dollar, yields and volatility, not directly.

**Calm days that look stressed** (`checks/unlisted_stress.csv`). Sessions in the calm mask with VIX at 35 or more, or US equity realised volatility at 35% or more, grouped into episodes. 26 episodes, more than half of them between 1929 and 1940, when stress was persistent. Those that look like missing corpus events:

- 1937 recession crash (24 September to 14 December 1937)
- German invasion of France (May and June 1940)
- September 1946 crash
- the 1962 Kennedy Slide (from 31 May 1962)
- the 2002 accounting-scandal bear market (15 July to 29 October 2002)
- November 2026: VIX closed at 35.9 on 20 November in an AI-led tech selloff; the corpus's latest event is in April 2026

The aftermaths of the 1987 crash (December 1987 to February 1988) and of Lehman (January and February 2009) also show, because those events' windows (21 sessions for 1987, 63 for Lehman) close while stress persisted.

## Limitations

- The masks are only as good as the corpus: an episode missing from it is calm here (see above). Adding events to the corpus is how to fix that.
- Event windows are fixed lengths. A long crisis such as 2008–09 outlasts its windows unless the corpus holds several events across it.
- Pairs that never trade together in a mask (OAS against any pre-2023 history) are linked only through their regressions on factors they do share.
- Weekly references have 80 to 288 weeks in their stress and type masks. Shrinkage is correspondingly heavier (0.09 to 0.24).
- The monthly panel mixes month-end and monthly-average series; averaging smooths correlations.

## References

- Anderson, T. W. (1957). Maximum likelihood estimates for a multivariate normal distribution when some observations are missing. *Journal of the American Statistical Association* 52(278), 200–203.
- Higham, N. J. (2002). Computing the nearest correlation matrix — a problem from finance. *IMA Journal of Numerical Analysis* 22(3), 329–343.
- Ledoit, O. and Wolf, M. (2004). Honey, I shrunk the sample covariance matrix. *Journal of Portfolio Management* 30(4), 110–119.
- Stambaugh, R. F. (1997). Analyzing investments whose histories differ in length. *Journal of Financial Economics* 45(3), 285–331.

## Rebuilding

```
pip install -r weathervane-covariance-references/code/requirements.txt
python weathervane-covariance-references/code/build_covariances.py
```

Needs the panel and the corpus built first. About 5 seconds. The build is deterministic.
