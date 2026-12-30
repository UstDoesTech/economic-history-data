# FRED and ALFRED: US rates, yields and macro series

Selected US interest rate, yield and macro series from FRED (Federal Reserve Bank of St. Louis), plus full vintage histories from ALFRED for the series that get revised.

**Status: populated.** The refresh workflow ran successfully on 2026-12-22 and re-runs every Monday, so the data is a snapshot as of the last commit (see `LAST_REFRESH.txt`).

## What it fetches

- `series.csv` is the list. Edit it to add or drop series; the `vintages` column marks series that also get an ALFRED vintage history.
- `fred/<ID>.csv` has the latest observations for each series (`observation_date`, value). Series marked `keep_history` = yes in `series.csv` are the exception: FRED serves them only as a rolling window, so each refresh merges FRED's download into the stored file instead of replacing it (see Notes).
- `alfred/<ID>_vintages.csv` has every vintage: `realtime_start`, `realtime_end`, `observation_date`, `value`. It shows what the series looked like at any past date, so revisions are visible.
- `series_metadata.csv` has title, units, frequency, date range and last-updated per series, and `copyright_in_notes` = yes where FRED's notes for the series carry a copyright notice, and `kept_from` = the first date held in the file for `keep_history` series. `MANIFEST.csv` has file sizes and SHA-256. `SKIPPED.csv` lists series that could not be fetched and why.

Groups: Treasury yields (1M to 30Y), corporate yields, yield spreads and breakevens, policy and money-market rates, mortgage rates, inflation, output, labour, money, FX, fiscal and recession dates. Added for Weathervane (see `WEATHERVANE.md` at the repo root): credit spreads, more FX and the dollar indices, oil and gas spot prices, implied volatility indices and financial conditions indices, and the Baker-Bloom-Davis daily policy uncertainty index (`USEPUINDXD`) as a second copy of the file in `baker-bloom-davis-economic-policy-uncertainty`.

## Setup

1. Get a free API key at https://fred.stlouisfed.org/docs/api/api_key.html.
2. In the GitHub repo, add it as an Actions secret named `FRED_API_KEY` (Settings, Secrets and variables, Actions).
3. Run the "Refresh FRED and ALFRED data" workflow from the Actions tab. It then re-runs every Monday and commits any changes.

To run it locally: `FRED_API_KEY=... python fetch_fred.py` (standard library only; add `--only DGS10,GDPC1` for a partial run, which skips the metadata and manifest files).

## Licence and terms

- FRED's terms of use do not explicitly grant a right to store or redistribute copies, and say third-party owners' restrictions apply: https://fred.stlouisfed.org/docs/api/terms_of_use.html. Check before reuse beyond personal or research use.
- This repo is for open, research use. Series whose FRED notes carry a copyright notice are included and flagged in `series_metadata.csv` (`copyright_in_notes`). Their owners' terms apply to any reuse: Moody's (AAA, BAA, BAA10Y, AAA10Y), ICE Data Indices (the `BAML…` credit spreads), Cboe (VIXCLS, OVXCLS, GVZCLS, VXEEMCLS), Freddie Mac (MORTGAGE30US, MORTGAGE15US) and the University of Michigan (UMCSENT). Cite the owner and FRED when using them. Until 2026-12-22 the script skipped these series; it now fetches them.
- This product uses the FRED API but is not endorsed or certified by the Federal Reserve Bank of St. Louis.
- Retrieved: 2026-12-22 first run; weekly after that.

## Notes

- Values are as FRED publishes them; missing observations are the string ".", as the FRED API returns them.
- Daily series are not fetched with vintages: their histories are mostly unrevised and the files would be very large.
- The Chicago Fed NFCI and ANFCI are re-estimated in full every week, so an ALFRED vintage file would hold the whole history once per week since publication began. They are not fetched with vintages. The weekly commits of `fred/NFCI.csv` record each vintage from the first refresh onwards.
- FRED tags each series as public domain, "copyrighted: citation required" or "copyrighted: pre-approval required". The ICE BofA credit spread series (`BAML…`) are pre-approval required. The CBOE volatility indices, the NFCI family, STLFSI4 and the Moody's spreads are citation required. For the `BAML…` series, FRED's tag means ICE's approval is needed before reuse; check ICE's terms before using them beyond research.
- **Rolling-window series.** FRED serves only the latest three years of the ICE BofA spreads (`BAML…`), so a plain refresh loses the oldest week each time. These five series are marked `keep_history` in `series.csv`: the refresh keeps observations that have left FRED's window and takes FRED's value wherever dates overlap, so revisions still come through. From 2026-12-29 the files therefore hold observations that FRED no longer serves, back to 22 December 2023 (the week that had already dropped out was restored from this repo's history). ICE's terms apply to those observations as to the rest.
