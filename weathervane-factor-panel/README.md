# Weathervane factor panel

Derived: daily and monthly time series built from the raw folders in this repo, in the form the Weathervane scenario engine uses. Prices, indices and volatility are given as log changes; yields and spreads as changes in percentage points. Each series is spliced, masked and documented by code, so the panel can be rebuilt from the raw files at any time.

`WEATHERVANE.md` at the repo root explains which Weathervane input each series serves.

## Files

| File | Contents |
|---|---|
| `daily/levels_<decade>.csv` | 40 daily factors, levels. Trading sessions from 1926-06-30 (see Conventions). |
| `daily/changes_<decade>.csv` | The same 40 factors as daily changes. |
| `daily/us_industry12_<decade>.csv` | Daily log returns of the 12 value-weighted US industry portfolios, from 1926-07-01. |
| `monthly/levels.csv`, `monthly/changes.csv` | 19 monthly factors for long-history work, from January 1871 (dated the first of the month). |
| `conditioning/weekly.csv` | NFCI, ANFCI, NFCI risk, credit and leverage sub-indices, STLFSI4, as published (dated the Friday ending each week). |
| `conditioning/daily.csv` | OFR Financial Stress Index and its components, daily geopolitical risk (GPRD, acts, threats), US daily policy uncertainty. |
| `conditioning/monthly.csv` | NBER recession indicator, CPI, unemployment, industrial production, GZ spread, excess bond premium and recession probability, monthly GPR and historical GPRH, UK and global policy uncertainty. |
| `conditioning/regime_flags_daily.csv` | Per trading session: `us_recession`, `nfci_positive`, `stlfsi_positive`, `ofr_positive` (1, 0, or blank where the source has no data). |
| `catalogue.csv` | One row per factor: group, units, change convention, date range, number of observations, sources, copyright flag and how it was constructed. |
| `checks/splices.csv` | Diagnostics for each splice over the overlap of its two inputs. |
| `checks/cross_source.csv` | Agreement between sources that measure the same thing (GBP/USD from FRED and the Bank of England). |
| `checks/masked_observations.csv` | Every observation the build leaves out, with the reason. |
| `checks/one_day_reversals.csv` | Moves of more than 10 robust standard deviations that reverse by at least 80% the next day. Listed for review; nothing is removed because of this list. |
| `BUILD_INFO.json` | SHA-256 of every input file read, and the pandas and numpy versions. |
| `MANIFEST.csv` | Size and SHA-256 of every output file. |
| `code/build_panel.py` | Builds everything above. |

The daily files are split by decade so that a weekly rebuild rewrites only the current decade's files.

## Daily factors

- **Equity (log changes):** `EQ_US` (US total market from 1926), `EQ_DEVELOPED`, `EQ_EUROPE` (from July 1990). Each is the French Data Library market excess return plus that file's risk-free rate, cumulated to an index of 100 on the day before the first return. Returns are in US dollars.
- **Rates (percentage points):** US 3-month, 2, 5, 10 and 30-year, 10-year real, effective fed funds; UK 5, 10 and 20-year gilt par yields, Bank Rate, SONIA.
- **Credit (percentage points):** Moody's Baa and Aaa yields over the 10-year Treasury (from 1986 and 1983), their difference, and the ICE BofA US IG, BBB, high-yield, euro high-yield and EM corporate option-adjusted spreads. FRED serves only the latest three years of the ICE BofA series; the repo keeps observations that leave FRED's window (see `fred-alfred-macro-series/README.md`), so their history starts on 22 December 2023 and grows from there.
- **FX (log changes):** GBP/USD, EUR/USD, USD/JPY, USD/CHF, USD/CNY, GBP/EUR, the sterling effective rate, the broad dollar index (spliced) and the advanced and emerging dollar indices. Each name gives the quote: `FX_GBPUSD` is US dollars per pound.
- **Commodities (log changes):** Brent, WTI, Henry Hub.
- **Volatility (log changes):** US equity implied volatility (VIX, with rescaled VXO before 1990), oil (OVX), gold (GVZ), EM equity (VXEEM).

`catalogue.csv` gives the full list with sources and date ranges.

## Monthly factors

US total market (French, compounded by month, from 1926); the S&P Composite and long-term bond yield from Shiller (from 1871); the 10-year and 3-month Treasury yields; Moody's Baa and Aaa yields and the Baa-Aaa and Baa-10-year spreads (from 1919); the GZ credit spread (from 1973); WTI (from 1946); and from the World Bank Pink Sheet, average crude, Brent, European and US natural gas, gold, silver, copper and wheat (from 1960). The Pink Sheet and Shiller prices are monthly averages, not month-end values.

## Conventions

- A change on date *t* is the change from the series' previous observation to *t*. Missing days are not filled, so a change after a holiday covers the whole gap. Daily changes add up to the change in level over any period, except for `CM_WTI` across its two masked days.
- Trading sessions are the weekdays on which at least one daily factor has an observation, plus the New York Stock Exchange's Saturday sessions before May 1952 (1,158 days, from the French data). The effective fed funds rate is published for every calendar day and does not count towards sessions, and the weekend month-end values ICE BofA publishes for its indices are dropped. A factor is blank on sessions it has no observation.
- Builds before 2026-12-24 left out the Saturday sessions and counted US holidays (where only the fed funds rate had a value) as sessions, so daily changes before 1952 did not add up to the change in level. Levels were not affected.
- Values are written with up to ten significant figures.

## Splices and masks

| Series | Rule | Diagnostic (`checks/splices.csv`) |
|---|---|---|
| `RATE_US_3M` | DTB3 converted from bank-discount to bond-equivalent yield (BEY = 365d / (360 − 91d)) to 1982-07-30, DGS3MO from 1982-08-02. | Mean absolute gap 1.8bp over 1982-08 to 1983-12. DGS3MO starts in September 1981, but before August 1982 its gap to the converted DTB3 averages 6.6bp, with months up to 14bp, so the splice is placed later. |
| `FX_USD_BROAD` | DTWEXM daily log changes to 2006-01-02, DTWEXBGS after; the level is rebuilt from the spliced changes. | Daily log changes correlate at 0.93 over 2006-2019; DTWEXBGS moves about 23% less than DTWEXM. The currency basket changes at the splice. |
| `VOL_US_EQUITY` | VIX from 1990-01-02; before that, VXO rescaled by VIX = 1.876 + 0.864 × VXO, fitted by OLS over 1990-2003. | R² 0.97 over 3,527 days. |
| `CM_WTI` | Level kept as published, including −36.98 on 2020-04-20; the log changes for 2020-04-20 and 2020-04-21 are left out. | `checks/masked_observations.csv` |
| `VOL_EM_EQUITY` | VXEEMCLS on 2021-04-22 (53.51, between 20.16 and 19.42) is dropped as an error in the source. | `checks/masked_observations.csv` |

The figures in this table are from the build of 2026-12-22. The current values are in `checks/`.

## Regime flags

- `us_recession` is the NBER recession indicator (USREC) for the month containing the day.
- `nfci_positive` and `stlfsi_positive` take the value for the week containing the day (weeks end on Friday). The Chicago Fed publishes each week's NFCI on the following Wednesday, so these flags classify history; they are not what was known on the day.
- `ofr_positive` is the same day's OFR FSI above zero.
- NFCI is re-estimated in full every week, so a flag can change between builds. `BUILD_INFO.json` records the exact input file each build used.

## Rebuild

```
pip install pandas openpyxl xlrd
python weathervane-factor-panel/code/build_panel.py
```

The "Refresh open sources" workflow rebuilds the panel every Monday after downloading the raw sources, and commits it if anything changed. The output depends only on the input files: two builds from the same inputs are byte-identical.

## Licence

Derived from the folders listed in `BUILD_INFO.json`; each input's terms apply to the series built from it (see each folder's README). Factors built from FRED series whose notes carry a copyright notice are marked `copyright_in_notes` = yes in `catalogue.csv`: the Moody's and ICE BofA credit series and the Cboe volatility indices. Cite the original sources, not this folder.

## Notes

- The French Data Library updates monthly with about a two-month lag, so the equity factors end earlier than the rates and FX factors.
- Non-US equity, sector and implied-volatility coverage is limited to what the open sources provide; `WEATHERVANE.md` lists the gaps.
