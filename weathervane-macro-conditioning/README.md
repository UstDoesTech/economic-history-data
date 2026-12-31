# Weathervane macro conditioning

US macro data as it was known at the time, for section B of the Weathervane corpus graph addendum. `code/build_macro.py` builds this folder from the FRED and ALFRED files in `fred-alfred-macro-series` and the event corpus, and the weekly refresh rebuilds it. `SUMMARY.md` gives the current figures.

## Roles

Macro series have three roles in Weathervane and are excluded from a fourth:

1. **Passive conditioning.** A regime tag (recessionary or not) for any date, and the macro state just before each corpus event, so a scenario's macro state can be set beside its analogues'.
2. **Rule-based cascade detection.** Deterministic threshold rules (`cascade_rules.yaml`) that flag whether a corpus edge should be considered active for a scenario run. The rules are fixed and versioned; no language model judges what the macro picture looks like.
3. **Hindcast validation.** The real-time regime tag is checked against NBER recession dates.
4. **Excluded.** Macro series are not propagated factors. No portfolio position is given a direct GDP or unemployment sensitivity, and transmission into P&L runs through market factors only.

## Real time

Every value in `realtime_panel.csv` is what was known at the end of that business day.

- Revised monthly and quarterly series (unemployment, payrolls, industrial production, CPI, real GDP) come from ALFRED vintages. A vintage counts from its release date, and each indicator is computed on the series as that vintage held it. The real-time Sahm indicator is therefore the Sahm rule applied to the unemployment rates published at the time, not to today's revised history.
- Series that are not revised, or are not fetched with vintages, come from FRED with a publication lag. Daily rates count from the next day. Weekly initial claims count from five days after the week ends (the Thursday release). Initial claims are revised a little when seasonal factors are re-estimated, and those revisions are not captured here.
- Readings are carried forward, never interpolated, up to a staleness cap counted from the observation date: 100 days for a monthly reading, 200 for a quarterly one, 21 for weekly claims and 10 for a daily rate. After the cap the value is blank.

The state of an event is the row for the business day before its date, so a release on the day of the event does not count.

## Files

| File | Contents |
|---|---|
| `realtime_panel.csv` | One row per business day from 1960-03-15. Columns: `unrate`; `sahm` (three-month average unemployment minus its low over the previous 12 months); `payems_3m_change` (thousands); `indpro_yoy` and `cpi_yoy` (per cent on a year earlier); `gdp_qoq_saar` (from 1991, when GDPC1 vintages start); `claims_4wk_ma`; `claims_4wk_change_z` (four-week change in the four-week average, over its standard deviation in a 20-year window); `t10y3m` and `t10y3m_min_18m` (from 1982); `fedfunds_change_24m` (percentage points); `regime_realtime`; `usrec_expost` (NBER, known only later, for validation only) |
| `event_macro_state.csv` | The state just before each corpus event |
| `cascade_rules.yaml` | The rules, the validation gate and the regime reconciliation events |
| `checks/regime_vs_nber.csv` | Days by real-time tag and NBER state |
| `checks/recession_detection.csv` | For each NBER recession since 1960, the first real-time tag onset and its delay |
| `checks/rule_validation.csv` | Each rule at each of its instances |
| `checks/rule_gate.csv` | Each rule's counts, rates and gate result |
| `fixtures/rule_evaluations.csv` | The regime tag and every rule at fixed dates, for the engine's tests |
| `code/macro_rules.py` | Reference implementation of the regime tag and rule evaluation; the engine ports it |

## Regime tag

Recessionary when the real-time Sahm indicator is at least 0.5 or real-time payrolls fell over the last three months. Non-recessionary when both readings are known and neither holds. Unknown otherwise, which covers every date before March 1960.

Against NBER dates, most of the expansion days the tag calls recessionary fall in the two years after a trough, when unemployment is often still rising and payrolls still falling. The tag describes the labour market, which turns after output does. `SUMMARY.md` gives the counts and the delay to each recession.

## Rules

Each rule names an indicator column, a comparison, a threshold and a confirmation window in calendar days. It fires at a date when the indicator is known on that date and every known value in the window ending on it meets the condition. A rule is scoped to a mechanism type or to named edges.

The indicators and thresholds were chosen from the economics of each mechanism before the validation was run (each rule's `rationale` says why), and they are not fitted to the corpus.

**Validation.** A rule's positive instances are the source events of the edges in its scope: the cascade happened. Its negative instances are the source events of the near-misses with its mechanism: the cascade did not happen. Each is evaluated on the business day before the event, and an event with several edges or near-misses in scope counts once.

**Gate.** A rule passes when the regime reconciliation passes and the rule has at least 3 positive and 2 negative instances with the indicator known, fires at no less than two-thirds of the positives and at no more than a third of the negatives. The thresholds are a proposal awaiting sign-off (addendum section D).

**Status.**

- *Candidate*: the rule is evaluated and logged on every run and changes nothing.
- *Validated*: the rule gates its edges when a scenario runs with contagion. An edge in scope is followed only if the rule fires.
- *Deprecated*: the rule is kept for the record and not evaluated in runs.

Status is changed by hand, and only to validated after the build reports that the rule passes. The build fails if a rule marked validated does not pass.

**Reconciliation.** Before any rule can pass, the real-time regime tag must call Lehman Brothers (September 2008) recessionary and the Abqaiq attack (September 2019) non-recessionary (addendum B.3).

## Limits

- The indicators are American. Rules evaluated at European or emerging-market events (Greece 2010, Cyprus 2013) read the US macro state, which may not be the state that mattered there.
- Instances are few. Most mechanisms have fewer than ten source events with data and some have no near-misses, so a rule that passes the gate is still thinly supported.
- Events before 1960 have no real-time state. Before 1982 there is no 10-year to 3-month spread, and before 1972 no claims z-score or CPI vintage.

## Sources

FRED and ALFRED, Federal Reserve Bank of St. Louis (series UNRATE, PAYEMS, INDPRO, CPIAUCSL, GDPC1, ICSA, T10Y3M, DFF, USREC), via `fred-alfred-macro-series`; see that folder's README for terms. NBER business cycle dates via FRED's USREC. Sahm, C. (2019), "Direct Stimulus Payments to Individuals", Brookings Hamilton Project, for the recession indicator.
