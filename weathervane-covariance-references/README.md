# Weathervane covariance references

Regime-tagged covariance matrices for Weathervane's shock propagation, built from [`weathervane-factor-panel`](../weathervane-factor-panel) and [`weathervane-event-corpus`](../weathervane-event-corpus). This is uplift E of the literature uplifts addendum: one covariance for calm periods, one for stress and one for the full sample, with stress defined mechanically by the corpus, plus references masked by the corpus's structural shock types.

The engine propagates a scenario's primary shocks to every other factor through the covariance it selects. A matrix estimated over calm days gives a severe scenario calm-day correlations. These references let the interpreter pick the one that matches the scenario, and record which it picked.

Rebuilt every week by the "Refresh open sources" workflow, after the panel and the corpus.

## Files

| File | Contents |
|---|---|
| `SUMMARY.md` | Generated on every build: the current references, gate, volatility ratios, selected correlations, thin factors and candidate events |
| `references.csv` | One row per reference: frequency, regime, periods, first and last period, events contributing, factors, shrinkage intensity, smallest eigenvalue, condition number; for daily references, the t-copula degrees of freedom estimated from the sample (`copula_df`), the number of factor pairs behind it, their median absolute correlation, and the tail dependence those imply |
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

| Frequency | Regimes | Shock-type references | Sample |
|---|---|---|---|
| daily | full, calm, stress | supply_scarcity, credit_supply, monetary, risk_sentiment, uncertainty | from 29 June 1990 |
| weekly | full, calm, stress | supply_scarcity, credit_supply, monetary, risk_sentiment, uncertainty | from 29 June 1990 |
| monthly | full, calm, stress | monetary, risk_sentiment | from 1871 |

A reference is estimated when its mask has at least 250 sessions, 52 weeks or 36 months, and at least half the frequency's factors have enough history in it. Demand, fiscal, physical and symbolic shocks fall short at every frequency, and uncertainty, supply_scarcity and credit_supply at monthly frequency. Uncertainty crossed the daily and weekly thresholds when 18 events were added to the corpus on 29 December 2026, and the 26 curated election events of 30 December took it to 395 daily sessions since 1990. Of the rest, demand (239 daily sessions) and fiscal (214) are closest. `SUMMARY.md` gives the current periods, events and factors for each reference, and `checks/not_estimated.csv` the reasons for each one left out.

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
2. **Shrinkage.** The resulting correlation matrix is shrunk toward a constant correlation by Ledoit and Wolf's (2004) analytic intensity, computed on the correlation scale (so units do not matter) with each pair's own observations. Intensities are listed in `references.csv`; they are smallest for the long daily samples and largest for the short monthly ones.
3. **Repair.** If the shrunk matrix had an eigenvalue below 10⁻⁶, it would be replaced by the nearest correlation matrix (Higham 2002). No reference has needed it so far; `references.csv` records whether each one did, and its condition number.
4. **Covariance.** Correlation × the two factors' standard deviations from step 1.
5. **Copula degrees of freedom** (daily references only; `code/copula_df.py`). The engine couples factor marginals with a t copula, whose degrees of freedom ν set how often factors are extreme together. For each daily reference, ν is estimated by pairwise composite likelihood over 14 core factors: equities, VIX, Baa and high-yield spreads, US and UK yields, the dollar, euro, yen, Brent and US gas. Each pair with at least 250 joint sessions in the mask contributes its rank pseudo-observations, with its correlation fixed at sin(πτ/2) from Kendall's τ. ν maximises the summed bivariate t-copula log density, searched between 2.05 and 60.
   - **Estimates.** On the build of 30 December 2026, ν is 6.3 for the full reference, 9.3 for calm, 4.7 for stress, and 3.9 to 5.1 for the shock-type references. Extremes coincide more often in stressed samples.
   - **Caveat.** Daily changes carry volatility clustering, which a single copula reads as tail dependence, so these values mix the two.
   - **Use.** `weathervane-hindcast` uses them, and reports its gates at fixed ν as well.

Covariances are per period, in the panel's units: log change for prices, indices and volatility; percentage points for yields and spreads. Annualised volatility in `factors.csv` uses 252, 52 and 12 periods a year.

**Factors left out of every reference** (`exclusions.csv`): the fed funds rate, Bank Rate and SONIA, whose changes are policy decisions; and three spreads that are exact sums of other factors (`CR_US_BAA_AAA` daily; `CR_US_BAA_YIELD` and `CR_US_AAA_YIELD` monthly), whose covariances follow from the formula given. The build checks each formula still holds exactly. The yuan's move on 3 January 1994, when China unified its official and swap-market rates, is set to missing: it was a change in what the series measures, and on its own it more than doubled the yuan's volatility.

## Using them in Weathervane

- **Selection.** The interpreter picks a reference by scenario category and stated shock type: a supply-scarcity scenario takes `type_supply_scarcity`, a credit or banking scenario `type_credit_supply`, a political, election or policy-uncertainty scenario `type_uncertainty` (daily or weekly), a severe scenario of any other type `stress`. Where the shock type has no reference (demand, fiscal, physical, symbolic), use `stress` for a severe case and `full` otherwise, and say so on the spec card. The addendum's validator rule applies: a severe financial or geopolitical scenario paired with `calm` gets a mandatory caveat.
- **Frequency.** Prefer weekly for anything that pairs factors closing in different time zones. Daily correlations between US and European factors are understated because Europe closes first (`checks/asynchrony.csv`): over the full sample (build of 29 December 2026), US–Europe equity is 0.53 daily and 0.71 weekly, US–UK 10-year yields 0.51 and 0.65. US–developed equity, which closes at a similar time, barely moves (0.86 and 0.88).
- **Horizon.** The matrices are per period. Scaling to a scenario horizon is the engine's job, under its frequency conventions.
- **Short histories.** Check `events_in_sample` and `estimation_obs` in `factors.csv`; `SUMMARY.md` lists every factor in a stress or shock-type reference that rests on fewer than 10 events. The ICE BofA OAS series are the main case. Their history starts in December 2023 (FRED publishes three years; from 29 December 2026 the repo keeps what leaves FRED's window), so in the stress references they rest on a handful of 2025–26 events, and their volatility there comes out around 1.5 times what those events showed: the regression on Baa spreads, equities and VIX carries the 1990–2026 stress history (2008 included) across. A series is in a reference only with at least 120 sessions in its mask. Before the repo kept old observations, FRED's rolling window pushed the OAS series out of `type_supply_scarcity` on 24 December 2026; the history kept since then only grows. Where a weekly or shock-type reference lacks them, use `CR_US_BAA_10Y`.
- **Status.** Every corpus entry is still a draft, so every mask is too.

## Findings

Figures in this section are from the build of 30 December 2026. `SUMMARY.md` has the current ones.

**Gate (uplift E, WS2).** Stress must show an equity–credit correlation at least 0.10 more negative than calm. Enforced for daily and weekly; reported for monthly, where both series are monthly averages and the calm correlation is already strong.

| Frequency | Pair | Calm | Stress | Difference | Result |
|---|---|---|---|---|---|
| daily | EQ_US, CR_US_BAA_10Y | −0.07 | −0.27 | −0.20 | pass |
| weekly | EQ_US, CR_US_BAA_10Y | −0.19 | −0.40 | −0.21 | pass |
| monthly | EQ_US_SP_COMPOSITE, CR_US_BAA_GS10 | −0.40 | −0.50 | −0.104 | pass (not enforced) |

**Volatility in stress relative to calm** (daily / weekly): US equity 2.05 / 2.08, European equity 1.87 / 2.05, Baa spread 1.69 / 2.19, Brent 1.60 / 1.60, VIX 1.53 / 1.60, US 10-year 1.28 / 1.27, broad dollar 1.17 / 1.24.

**Oil and equities under the scarcity mask.** The model and worked-example paper's synthetic illustration has the oil–equity correlation positive in calm and pooled stress and negative under the scarcity mask. On the real data:

| Correlation | daily calm | daily stress | daily scarcity | weekly calm | weekly stress | weekly scarcity |
|---|---|---|---|---|---|---|
| US equity, Brent | 0.04 | 0.17 | 0.06 | 0.10 | 0.18 | 0.06 |
| Brent, VIX | −0.03 | −0.14 | 0.08 | −0.04 | −0.18 | 0.05 |
| US equity, broad dollar | −0.04 | −0.24 | −0.37 | −0.12 | −0.45 | −0.48 |
| US equity, US 10-year | 0.07 | 0.28 | 0.13 | 0.09 | 0.18 | −0.06 |

The pooled stress reference does carry the positive oil–equity correlation that turns an oil spike into an equity rally, and the scarcity mask removes it, but to about zero rather than below it. The scarcity mask's distinct sign is in oil against volatility: oil up with VIX up. Under the scarcity reference, an oil shock propagates to equities mainly through the dollar, yields and volatility, not directly.

**Calm days that look stressed** (`checks/unlisted_stress.csv`). Sessions in the calm mask with VIX at 35 or more, or US equity realised volatility at 35% or more, grouped into episodes: candidate events for the corpus. The first build (24 December 2026) found 26 episodes. Thirteen of the events behind them were added to the corpus on 29 December (Smoot–Hawley, the 1937 panic, Munich, the outbreak of war in 1939, the invasion of France, the 1946 break, the 1962 flash crash, WorldCom, the second UK bank rescue, the Financial Stability Plan, the 2020 European lockdowns and the two November 2026 AI selloffs), and the GameStop squeeze was recoded as risk-off, leaving 17. What remains is mostly the persistent stress of 1932–34, which no single event explains; run-ups to dated events (late September 1937, mid-January 1991 before the Gulf War deadline, mid-January 2009 before the RBS loss); and stress that outlasted an event's window (after the 1987 crash, October 2002).

The monthly gate result moved from just passing (−0.101) to just failing (−0.099) with those additions, and back to passing (−0.106) with the 18 events added later the same day. It is reported, not enforced, for the reason given above. The daily stress correlation eased from −0.27 to −0.25 with that second batch, most of whose events are local or moderate, and returned to −0.27 with the election events of 30 December, which add risk-off windows for Greece in May 2012 and Italy in 2013.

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

Needs the panel and the corpus built first. About 5 seconds. Writes `SUMMARY.md` from the results. The build is deterministic.
