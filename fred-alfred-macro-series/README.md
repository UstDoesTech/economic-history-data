# FRED and ALFRED: US rates, yields and macro series

Selected US interest rate, yield and macro series from FRED (Federal Reserve Bank of St. Louis), plus full vintage histories from ALFRED for the series that get revised.

**Status: populated.** The refresh workflow ran successfully on 2026-12-22 and re-runs every Monday, so the data is a snapshot as of the last commit (see `LAST_REFRESH.txt`).

## What it fetches

- `series.csv` is the list. Edit it to add or drop series; the `vintages` column marks series that also get an ALFRED vintage history.
- `fred/<ID>.csv` has the latest observations for each series (`observation_date`, value).
- `alfred/<ID>_vintages.csv` has every vintage: `realtime_start`, `realtime_end`, `observation_date`, `value`. It shows what the series looked like at any past date, so revisions are visible.
- `series_metadata.csv` has title, units, frequency, date range and last-updated per series. `MANIFEST.csv` has file sizes and SHA-256. `SKIPPED.csv` lists series left out and why.

Groups: Treasury yields (1M to 30Y), corporate yields, yield spreads and breakevens, policy and money-market rates, mortgage rates, inflation, output, labour, money, FX, fiscal and recession dates. Added for Weathervane (see `WEATHERVANE.md` at the repo root): credit spreads, more FX and the dollar indices, oil and gas spot prices, implied volatility indices and financial conditions indices.

## Setup

1. Get a free API key at https://fred.stlouisfed.org/docs/api/api_key.html.
2. In the GitHub repo, add it as an Actions secret named `FRED_API_KEY` (Settings, Secrets and variables, Actions).
3. Run the "Refresh FRED and ALFRED data" workflow from the Actions tab. It then re-runs every Monday and commits any changes.

To run it locally: `FRED_API_KEY=... python fetch_fred.py` (standard library only; add `--only DGS10,GDPC1` for a partial run, which skips the metadata and manifest files).

## Licence and terms

- FRED's terms of use do not explicitly grant a right to store or redistribute copies, and say third-party owners' restrictions apply: https://fred.stlouisfed.org/docs/api/terms_of_use.html. Check before reuse beyond personal or research use.
- The script skips any series whose FRED notes contain "Copyright". On the first run these were Moody's AAA and BAA yields, the Freddie Mac 30-year and 15-year mortgage rates (MORTGAGE30US, MORTGAGE15US) and the University of Michigan sentiment index (UMCSENT). `SKIPPED.csv` has the current list.
- This product uses the FRED API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
- Retrieved: 2026-12-22 first run; weekly after that.

## Notes

- Values are as FRED publishes them; missing observations are the string ".", as the FRED API returns them.
- Daily series are not fetched with vintages: their histories are mostly unrevised and the files would be very large.
- The Chicago Fed NFCI and ANFCI are re-estimated in full every week, so an ALFRED vintage file would hold the whole history once per week since publication began. They are not fetched with vintages. The weekly commits of `fred/NFCI.csv` record each vintage from the first refresh onwards.
- FRED tags each series as public domain, "copyrighted: citation required" or "copyrighted: pre-approval required". The ICE BofA credit spread series (`BAML…`) are pre-approval required. The CBOE volatility indices, the NFCI family, STLFSI4 and the Moody's spreads are citation required. The skip rule above reads the series notes, not these tags, so `SKIPPED.csv` after each refresh is the record of which of them were left out.
