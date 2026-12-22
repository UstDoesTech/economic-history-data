# Macro-events: tails and cascades

126 macro-events from three sources (52 JST, 53 Reinhart-Rogoff, 21 US/FRED), each with how long its tail lasts and whether it cascades into other events.

- `events.csv` is the catalogue. One row per event.
- `code/` rebuilds it: `python code/build_events.py` (needs pandas and openpyxl; reads the JST, Reinhart-Rogoff, Maddison and FRED folders in this repo).

## Where events come from

- **JST** (`scope` "Global (JST, 18 economies)"): clusters of country-level shocks in the Jordà-Schularick-Taylor macrohistory data, 1870-2020 (`jorda-schularick-taylor-macrohistory-r6/`). Types: banking crisis, output contraction, inflation, deflation, equity crash, housing bust, rate shock and currency depreciation. The thresholds in `detection_rule` are mine.
- **Reinhart-Rogoff** (`scope` "Global (Reinhart-Rogoff, 69 countries)"): clusters of country-level crises dated by Reinhart and Rogoff, 1800-2014, from the country pages in `reinhart-rogoff-this-time-is-different/chapter_16/fig_16.2_213_data2.xlsx`. Their crisis flags are used as published. Only the cluster thresholds are mine.
- **US** (`scope` "US (FRED / NBER)"): NBER recessions (1948 on), US yield-curve inversions, the 2021-23 inflation surge and the 2022-23 tightening cycle, from `fred-alfred-macro-series/`. JST and RR stop in 2020 and 2014, so FRED is the only source for anything later.
- **Names and `context`** are my labels, added after detection. They are not in any source dataset.

## Reinhart-Rogoff definitions

The workbook's guide sheet gives these definitions. They apply to each country-year before I cluster anything.

| Type in `events.csv` | RR definition |
|---|---|
| `INFL` | Annual inflation above 20% |
| `FX` | Annual depreciation of 15% or more against the anchor currency, or a silver debasement of 5% or more, or a currency conversion |
| `EQUITY` | Real stock prices down more than 25% (cumulative) |
| `DEFAULT_EXT` | Default on or rescheduling of external sovereign debt |
| `DEFAULT_DOM` | Default on or rescheduling of domestic debt, including deposit freezes |
| `BANK` | Banking crisis, dated by events rather than a numeric threshold |

Reinhart and Rogoff date inflation and currency crises by quantitative thresholds and defaults and banking crises from a chronology of events ([Reinhart and Rogoff, AER 2011](https://scholar.harvard.edu/files/rogoff/files/from_financial_crash.pdf)). The book's Tables 1.1 and 1.2 summarise both approaches, but the copies in this repo have no cell text, so the guide sheet is the only definition source here.

A cluster is a run of years in which a minimum number of countries start a new crisis (for stock crashes, are in one). `detection_rule` gives the numbers. Counts are absolute because the sample is fixed at 69 countries, with zeros recorded before independence.

## Columns

- `start`, `end`: the acute window. Years for global events; year-month for US events. `acute_years` is its length.
- `tail_years_median`, `tail_years_p75`, `tail_years_max`: the tail, in years **after the acute window ends**, until the event's own indicator normalises (`tail_metric` says which). The median, p75 and max are across the affected economies. US rows have a single value. Blank when the window reaches the end of the data.
- `tail_is_lower_bound`: true when the tail runs to the end of the data, so the real tail is at least that long.
- `gdp_recovery_years_median`, `gdp_loss_pct_median`: years from onset until real GDP per head regains its pre-event peak, and the median peak-to-trough loss. JST events use JST's GDP series; RR events use the Maddison Project 2023 series. 0 means GDP never fell below its pre-event peak in the annual data. Later shocks can lengthen the recovery.
- `us_unemployment_tail_years`: for JST events from 1950 with the US among the affected economies, years after the window until US unemployment is back within 1 point of its rate at the start.
- `cascade_class`, `is_cascade`, `triggers`, `triggered_by`: see below.
- `overlaps_with`: IDs of events from another source that cover the same type of crisis in an overlapping window (within a year). These are usually the same historical event seen through a different sample, for example `E2007_BANK` and `R2007_BANK`. They are cross-references only and are not counted as cascades.

How each tail is measured:

| Type | Source | Tail |
|---|---|---|
| Sovereign default (RR) | RR | Years after the wave ends until each country's default episode ends, as RR date it |
| Banking crisis (JST) | JST | Years until real bank loans regain their peak |
| Banking crisis, stock crash (RR) | RR + Maddison | Years until real GDP per head regains its pre-crisis peak |
| Output contraction | JST | Years until real GDP per head regains its pre-contraction peak |
| Inflation | JST, RR | Years until annual inflation is below 5% (JST) or 10% (RR) |
| Deflation | JST | Years until annual inflation is non-negative |
| Equity, housing | JST | Years until the real price index regains its pre-event level |
| Currency depreciation | JST, RR | Years until depreciation is below 5% a year |
| Rate shock | JST | Years until the short-term rate is within 1 point of its pre-shock level |
| US recession | FRED | Years after the NBER trough until unemployment is back within 1 point of its starting rate |

## Cascades

Event B is listed as triggered by event A when all of these hold: both are from the same source (US rows can also link to JST events); B is a different type; B starts 0-2 years after A (same-year ties go in the order rates, housing, equities, banks, FX, inflation, external default, domestic default, output, deflation); and at least half the countries in the smaller of the two events appear in both (at least 3 in common for global events). `cascade_class` is `cascade` when an event triggers two or more others, `single_link` for one, `none` for zero.

**This is timing and geography, not causation.** The Great Depression row, for example, "triggers" the 1930 banking, equity and deflation events only because the output contraction is dated a year earlier in the annual data. Treat the links as candidates to check against the historical literature. Some RR links do match Reinhart and Rogoff's own findings that currency crashes, inflation and banking crises tend to accompany or precede default (1930-33 currency crashes before the 1931 and 1932 defaults, for instance).

## Cascade events

| Event | Source | Years | Tail (years) | Triggers |
|---|---|---|---|---|
| WWI-era real house-price erosion | JST | 1913-1920 | 11 | 2 |
| Post-WWI equity bust | JST | 1918-1921 | 7 | 3 |
| Post-WWI currency crashes | RR | 1918-1920 | 1 | 2 |
| Post-WWI currency depreciation against the dollar | JST | 1919-1920 | 1 | 3 |
| Post-WWI deflation | JST | 1921-1922 | 1 | 2 |
| Great Depression | JST | 1929-1932 | 4 | 5 |
| Great Depression house-price fall | JST | 1930-1932 | 16 | 2 |
| Great Depression equity crash | JST | 1930-1931 | 5 | 2 |
| Currency crashes and gold-standard exits, 1930-33 | RR | 1930-1933 | 0 | 2 |
| Post-WWII devaluations, 1945-50 | RR | 1945-1950 | 1 | 2 |
| 1949 devaluation wave | JST | 1948-1949 | 1 | 2 |
| 1970s interest-rate shocks and Volcker tightening | JST | 1973-1981 | 12.5 | 5 |
| Great Inflation | JST | 1973-1983 | 2.5 | 4 |
| 1973-74 bear market | JST | 1974-1977 | 8 | 2 |
| Stock market crashes 1979-1982 | RR | 1979-1982 | 0 | 2 |
| Second oil-shock inflation, 1979-80 | RR | 1979-1980 | 4 | 3 |
| US yield-curve inversion 1980-09 to 1982-07 | US | 1980-09-1982-07 | 0.33 | 2 |
| Early-1980s currency crashes | RR | 1980-1984 | 1 | 3 |
| 1980s debt crisis: external defaults | RR | 1980-1986 | 4 | 2 |
| Early-1990s housing bust | JST | 1991-1992 | 8.5 | 2 |
| Currency crashes 2005 | RR | 2005-2005 | 1 | 2 |
| Global financial crisis stock market crashes | RR | 2007-2008 | 0 | 2 |
| Global financial crisis | JST | 2007-2008 | 12+ | 4 |
| GFC equity crash | JST | 2008-2009 | 6 | 3 |
| COVID-19 recession | JST | 2020-2020 |  | 3 |

## Limitations

- JST and RR are annual, so events within a year cannot be ordered. The Panic of 1907 and the Baring crisis show few downstream links partly for this reason.
- JST covers 18 advanced economies. RR covers 69 countries across all regions, but its flags are only as good as the sources behind them. RR say themselves that their domestic default catalogue is a lower bound.
- RR stock-crash flags start in 1939 for many countries, so stock-crash events before then rest on few countries. RR has no price series to measure a stock-crash tail, so it uses GDP.
- Euro-area members are counted as separate countries, which inflates clusters around euro-wide moves. The `R2005_FX` row is one example, and its links to 2007-08 events are probably spurious.
- Thresholds were set by looking at which clusters they produce, so the event list reflects my choices. Smaller thresholds give more, smaller events.
- Real bank credit (JST) is deflated by CPI, which flatters credit in deflations such as the 1930s.
- Tails for events near the end of each dataset run into the data end. These are flagged as lower bounds, or left blank when the window itself ends with the data. The COVID JST row has no tail; the US row has one from FRED.
- The FRED layer is a snapshot. Rerunning after the weekly refresh can move the US tails slightly, because FRED revises its series.

## Licence

JST data is CC BY-NC-SA 4.0, so this derived table is for non-commercial use with the same licence and attribution to Jordà, Schularick and Taylor. The RR files carry no licence statement on the source site: cite Reinhart and Rogoff (2009) and check before reuse. FRED terms apply to the US rows: see `fred-alfred-macro-series/README.md`.
