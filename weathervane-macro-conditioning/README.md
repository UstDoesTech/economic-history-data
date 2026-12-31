# Weathervane macro conditioning

Macro data for the United States, the United Kingdom and the euro area as it was known at the time, for section B of the Weathervane corpus graph addendum. `code/build_macro.py` builds this folder from `fred-alfred-macro-series` (US), `oecd-ecb-real-time-macro` (UK and euro-area vintages), `bank-of-england-database-rates-and-fx`, `ecb-data-portal-euro-area-rates` and the event corpus, and the weekly refresh rebuilds it. `SUMMARY.md` gives the current figures.

## Roles

Macro series have three roles in Weathervane and are excluded from a fourth:

1. **Passive conditioning.** A regime tag (recessionary or not) for any date in each economy, and the macro state just before each corpus event in its own economy, so a scenario's macro state can be set beside its analogues'.
2. **Rule-based cascade detection.** Deterministic threshold rules (`cascade_rules.yaml`) that flag whether a corpus edge should be considered active for a scenario run, from the state of the economy the edge leads to. The rules are fixed and versioned; no language model judges what the macro picture looks like.
3. **Hindcast validation.** Each economy's real-time regime tag is checked against its recession dating.
4. **Excluded.** Macro series are not propagated factors. No portfolio position is given a direct GDP or unemployment sensitivity, and transmission into P&L runs through market factors only.

## Economies

`economies.yaml` lists the three economies, the corpus regions that belong to each, the reading that marks the recessionary regime and the recession dating each is checked against.

| Economy | Corpus regions | Real-time panel from | Vintages | Recession dating (validation only) |
|---|---|---|---|---|
| United States | us, canada, global, and every region not listed elsewhere | 15 March 1960 | ALFRED | NBER (FRED `USREC`) |
| United Kingdom | uk | 1 March 1999 | OECD revisions editions | two or more consecutive quarters of falling real GDP in the latest edition; there is no official UK dating |
| Euro area | europe | 3 January 2001 | ECB Real Time Database, OECD revisions editions from 2015 | CEPR-EABCN Euro Area Business Cycle Dating Committee |

Regions with no panel of their own (the Middle East, emerging markets, Asia, Japan, China, Oceania, Africa) read the US state, as the best open proxy for the global financial cycle. That is a proxy, not the local economy.

## Real time

Every value in the panels is what was known at the end of that business day.

- **Revised series** (unemployment, industrial production, consumer prices, real GDP, and US payrolls) come from vintages, and each indicator is computed on the series as its vintage held it.
  - United States: ALFRED, a vintage counting from its release date. The real-time Sahm indicator is therefore the Sahm rule applied to the unemployment rates published at the time.
  - United Kingdom: OECD revisions editions. An edition `YYYYMM` counts from the first day of the following month. The OECD publishes no release day, so this is a conservative date: it never uses data before publication, but can be several weeks late.
  - Euro area: the ECB Real Time Database, each vintage from its timestamp, and the OECD editions from 2015. At any date the source whose latest vintage reaches the most recent observation counts (on a tie, the more recent vintage). The ECB's industrial production stops in 2025 and the OECD's consumer prices at the end of 2025, so taking the newest vintage alone would let a source that has stopped displace one that has not.
- **Series that are not revised** come with a publication lag:
  - daily rates count from the next day;
  - US weekly initial claims count from five days after the week ends (the Thursday release), though they are revised a little when seasonal factors are re-estimated, and those revisions are not captured;
  - euro-area monthly average yields count from the first day of the next month.
- **Readings are carried forward, never interpolated**, up to a staleness cap counted from the observation date. After the cap the value is blank.

  | Reading | United States | United Kingdom and euro area |
  |---|---|---|
  | monthly | 100 days | 190 days |
  | quarterly | 200 days | 300 days |
  | weekly | 21 days | |
  | daily | 10 days | 10 days |
  | euro-area monthly yields | | 70 days |

  The UK and euro-area caps are longer because of the conservative edition dates: a UK unemployment reading is about 150 days old when its edition counts.

The state of an event is the row for the business day before its date in the event's economy, so a release on the day of the event does not count.

## Files

| File | Contents |
|---|---|
| `realtime_panel.csv` | United States, one row per business day from 1960-03-15. Columns: `unrate`; `sahm` (three-month average unemployment minus its low over the previous 12 months); `payems_3m_change` (thousands); `indpro_yoy` and `cpi_yoy` (per cent on a year earlier); `gdp_qoq_saar` (from 1991, when GDPC1 vintages start); `claims_4wk_ma`; `claims_4wk_change_z` (four-week change in the four-week average, over its standard deviation in a 20-year window); `t10y3m` and `t10y3m_min_18m` (from 1982); `fedfunds_change_24m` (percentage points); the shared names `curve`, `curve_min_18m` and `policy_rate_change_24m` (copies of the three before); `regime_realtime`; `recession_expost` and `usrec_expost` (NBER, known only later, for validation only) |
| `realtime_panel_uk.csv` | United Kingdom from 1999-03-01: `unrate`, `sahm`, `indpro_yoy`, `cpi_yoy`, `gdp_qoq_saar`; `curve` (10-year gilt par yield less Bank Rate) and `curve_min_18m`; `policy_rate_change_24m` (Bank Rate); `regime_realtime`; `recession_expost` |
| `realtime_panel_ea.csv` | Euro area from 2001-01-03: the same columns, with HICP for `cpi_yoy`, the 10-year benchmark yield less 3-month Euribor (monthly averages) for `curve`, and the ECB deposit facility rate for `policy_rate_change_24m` |
| `economies.yaml` | the economies, their regions, regime readings and recession dating |
| `event_macro_state.csv` | The state just before each corpus event, in its economy |
| `cascade_rules.yaml` | The rules, the validation gate and the regime reconciliation events |
| `checks/regime_vs_dating.csv` | Days by real-time tag and dated state, per economy |
| `checks/recession_detection.csv` | For each dated recession in each panel, the first real-time tag onset and its delay |
| `checks/rule_validation.csv` | Each rule at each of its instances, with the economy it was read in |
| `checks/rule_gate.csv` | Each rule's counts, rates and gate result |
| `fixtures/rule_evaluations.csv` | The regime tag and every rule in every economy at fixed dates, for the engine's tests |
| `code/macro_rules.py` | Reference implementation of the regime tag, the economy of a region and rule evaluation; the engine ports it |

## Regime tag

Recessionary when the real-time Sahm-type indicator is at least 0.5 or the economy's activity reading fell: US payrolls over three months, UK and euro-area real GDP in the latest quarter. Non-recessionary when both readings are known and neither holds. Unknown otherwise, which covers every date before the economy's panel starts.

Most of the expansion days the tag calls recessionary fall in the two years after a trough, when unemployment is often still rising. The tag describes the labour market, which turns after output does. The UK tag is the weakest of the three. UK first estimates of GDP have often been revised across zero: the 2008 recession began with a first estimate of growth. The conservative edition dates add weeks of delay. `SUMMARY.md` gives the counts and the delay to each recession.

## Rules

Each rule names an indicator column, a comparison, a threshold and a confirmation window in calendar days. It fires at a date when the indicator is known on that date and every known value in the window ending on it meets the condition. A rule is scoped to a mechanism type or to named edges, and runs in every economy unless it lists `economies` (the claims rule is US only).

A rule is read in the economy of the event an edge leads to: whether a secondary shock follows depends on the state of the economy that receives it. Northern Rock follows the BNP Paribas fund freeze in the UK panel; the Nord Stream halt follows the invasion of Ukraine in the euro-area panel; the June 2022 US CPI shock follows it in the US panel.

The indicators and thresholds were chosen from the economics of each mechanism before the validation was run (each rule's `rationale` says why), and they are not fitted to the corpus.

**Validation.** A rule's positive instances are the source events of the edges in its scope, read in each edge's receiving economy: the cascade happened. Its negative instances are the source events of the near-misses with its mechanism, read in the source event's economy: the cascade did not happen. Each is evaluated on the business day before the source event, and a source event counts once per economy.

**Gate.** A rule passes when the regime reconciliation passes and the rule has at least 3 positive and 2 negative instances with the indicator known, fires at no less than two-thirds of the positives and at no more than a third of the negatives. The thresholds are a proposal awaiting sign-off (addendum section D).

**Status.**

- *Candidate*: the rule is evaluated and logged on every run and changes nothing.
- *Validated*: the rule gates its edges when a scenario runs with contagion. An edge in scope is followed only if the rule fires.
- *Deprecated*: the rule is kept for the record and not evaluated in runs.

Status is changed by hand, and only to validated after the build reports that the rule passes. The build fails if a rule marked validated does not pass.

**Reconciliation.** Before any rule can pass, the real-time regime tag must reproduce one recessionary and one non-recessionary corpus event in each economy (addendum B.3):

- United States: Lehman Brothers (September 2008) recessionary, the Abqaiq attack (September 2019) not;
- United Kingdom: "Blue Monday" (January 2009) recessionary, the EU referendum result (June 2016) not;
- euro area: the Cyprus bail-in (March 2013) recessionary, the French presidential first round (April 2017) not.

## Limits

- Three economies only. Events in other regions read the US state as a proxy for the global cycle; the euro-area panel stands in for non-euro Europe (the Swiss franc floor, for example).
- Instances are few. Most mechanisms have fewer than ten source events with data and some have no near-misses, so a rule that passes the gate is still thinly supported.
- Real-time history is short outside the United States. UK vintages start in 1999 and euro-area vintages in 2001, so the 1992 ERM exit and every earlier European event have no real-time state.
- The UK recession dating is a rule of thumb on revised data, not a committee's judgement.
- Before 1982 the US panel has no 10-year to 3-month spread, and before 1972 no claims z-score or CPI vintage.

## Sources

- FRED and ALFRED, Federal Reserve Bank of St. Louis (UNRATE, PAYEMS, INDPRO, CPIAUCSL, GDPC1, ICSA, T10Y3M, DFF, USREC), via `fred-alfred-macro-series`. NBER business cycle dates via FRED's USREC.
- OECD, Short-term economic statistics revisions, and ECB Data Portal, Real Time Database, via `oecd-ecb-real-time-macro`.
- Bank of England Database (IUDBEDR, IUDMNPY), via `bank-of-england-database-rates-and-fx`.
- ECB Data Portal, financial markets (deposit facility rate, 10-year benchmark yield, 3-month Euribor), via `ecb-data-portal-euro-area-rates`.
- CEPR-EABCN Euro Area Business Cycle Dating Committee, chronology of euro-area business cycles (peaks and troughs to the 2020Q2 trough).
- Sahm, C. (2019), "Direct Stimulus Payments to Individuals", Brookings Hamilton Project, for the recession indicator.

See each source folder's README for its terms.
