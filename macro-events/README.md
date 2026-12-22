# Macro-events: tails and cascades

73 macro-events (52 global, 21 US) detected from the datasets in this repo, each with how long its tail lasts and whether it cascades into other events.

- `events.csv` is the catalogue. One row per event.
- `code/` rebuilds it: `python code/build_events.py` (needs pandas and openpyxl, reads the JST workbook and the FRED CSVs from the sibling folders).

## Where events come from

- **Global events** (`scope` "Global"): clusters of country-level shocks in the Jordà-Schularick-Taylor macrohistory data (18 economies, 1870-2020; `jorda-schularick-taylor-macrohistory-r6/`). A cluster is a run of years in which at least a minimum number of economies show the same kind of shock. The thresholds are in `detection_rule` and are mine, not JST's. Types: banking crisis, output contraction, inflation, deflation, equity crash, housing bust, rate shock and currency depreciation.
- **US events** (`scope` "US"): NBER recessions (1948 on), US yield-curve inversions, the 2021-23 inflation surge and the 2022-23 tightening cycle, from the FRED series in `fred-alfred-macro-series/`. JST stops in 2020, so FRED is the only source for anything after.
- **Names and `context`** are my labels, added after detection. They are not in any source dataset.

## Columns

- `start`, `end`: the acute window. Years for global events; year-month for US events. `acute_years` is its length.
- `tail_years_median`, `tail_years_p75`, `tail_years_max`: the tail, in years **after the acute window ends**, until the event's own indicator normalises (`tail_metric` says which). The median, p75 and max are across the affected economies. US rows have a single value.
- `tail_is_lower_bound`: true when the tail runs to the end of the data, so the real tail is at least that long. Blank when every affected economy was still unrecovered (the value is left empty).
- `gdp_recovery_years_median`, `gdp_loss_pct_median`: years from onset until real GDP per head regains its pre-event peak, and the median peak-to-trough loss. 0 means GDP never fell below its pre-event peak in the annual data. Later shocks can lengthen the recovery.
- `us_unemployment_tail_years`: for global events from 1950 with the US among the affected economies, years after the window until US unemployment is back within 1 point of its rate at the start.
- `cascade_class`, `is_cascade`, `triggers`, `triggered_by`: see below.

## Cascades

Event B is listed as triggered by event A when all of these hold: B is a different type; B starts 0-2 years after A (same-year ties go in the order rates, housing, equities, banks, FX, inflation, output, deflation); and at least half the economies in the smaller of the two events appear in both (at least 3 in common for global events). `cascade_class` is `cascade` when an event triggers two or more others, `single_link` for one, `none` for zero.

**This is timing and geography, not causation.** The Great Depression row, for example, "triggers" the 1930 banking, equity and deflation events only because the output contraction is dated a year earlier in the annual data. Treat the links as candidates to check against the historical literature.

## Cascade events

| Event | Years | Tail (years) | Triggers |
|---|---|---|---|
| WWI-era real house-price erosion | 1913-1920 | 11 | 2 |
| Post-WWI equity bust | 1918-1921 | 7 | 3 |
| Post-WWI currency depreciation against the dollar | 1919-1920 | 1 | 3 |
| Post-WWI deflation | 1921-1922 | 1 | 2 |
| Great Depression | 1929-1932 | 4 | 5 |
| Great Depression house-price fall | 1930-1932 | 16 | 2 |
| Great Depression equity crash | 1930-1931 | 5 | 2 |
| 1949 devaluation wave | 1948-1949 | 1 | 2 |
| 1970s interest-rate shocks and Volcker tightening | 1973-1981 | 12.5 | 5 |
| Great Inflation | 1973-1983 | 2.5 | 4 |
| 1973-74 bear market | 1974-1977 | 8 | 2 |
| US yield-curve inversion 1980-09 to 1982-07 | 1980-09-1982-07 | 0.33 | 2 |
| Early-1990s housing bust | 1991-1992 | 8.5 | 2 |
| Global financial crisis | 2007-2008 | 12+ | 4 |
| GFC equity crash | 2008-2009 | 6 | 3 |
| COVID-19 recession | 2020-2020 |  | 3 |

## Limitations

- JST is annual, so events within a year cannot be ordered. The Panic of 1907 and the Baring crisis show no downstream links partly for this reason.
- The 18 JST economies are advanced economies. Emerging-market crises, sovereign defaults, wars and oil shocks are not detected as events. They appear only through their effects (for example the 1970s inflation).
- Thresholds were set by looking at which clusters they produce, so the event list reflects my choices. Smaller thresholds give more, smaller events.
- Real bank credit is deflated by CPI, which flatters credit in deflations such as the 1930s.
- JST ends in 2020, so tails for the GFC credit and housing events run into the data end. These are flagged as lower bounds. The COVID global row has no tail; the US row has one from FRED.
- The FRED layer is a snapshot. Rerunning after the weekly refresh can move the US tails slightly, because FRED revises its series.

## Licence

JST data is CC BY-NC-SA 4.0, so this derived table is for non-commercial use with the same licence and attribution to Jordà, Schularick and Taylor. FRED terms apply to the US rows: see `fred-alfred-macro-series/README.md`.
