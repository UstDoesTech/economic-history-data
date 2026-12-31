# OECD and ECB real-time macro data: UK and euro-area vintages

Vintage histories of UK and euro-area macro series: what each series looked like at each past date, so that revisions are visible. Fetched by `fetch_realtime.py` (standard library only) for Weathervane's real-time macro panels (`weathervane-macro-conditioning`).

## Sources

| Source | Dataset | Areas | Series | Vintages |
|---|---|---|---|---|
| OECD | Short-term economic statistics revisions (`OECD.SDD.STES`, `DSD_STES_REVISIONS@DF_STES_REVISIONS`), successor of the Main Economic Indicators Original Release Data and Revisions Database | United Kingdom (GBR); euro area (EA19 editions February 2015 to March 2023, EA20 from April 2023) | unemployment rate (% of labour force), industrial production (B-E, index), consumer prices (index), GDP volume (quarterly) | one edition a month: UK from February 1999, euro area from February 2015 |
| ECB | Real Time Database (`RTD`), research database of the Euro Area Business Cycle Network | euro area (moving composition) | unemployment rate (`M.S0.S.L_UNETO.F`), HICP (`M.S0.N.P_C_OV.X`), industrial production excluding construction (`M.S0.W.I_INDTO.X`), GDP volume (`Q.S0.S.G_GDPM_TO_C.E`) | from January 2001, each timestamped |

## Files

- `oecd/<AREA>_<MEASURE>_<ACTIVITY>_<FREQ>.csv`: `edition_first`, `edition_last`, `observation_date`, `value`. A row holds one observation's value in every edition from `edition_first` to `edition_last`, consecutive in that series' list of editions in `oecd/editions.csv`. An observation missing from an edition ends its run.
- `ecb/<KEY>.csv`: `valid_from`, `valid_to`, `observation_date`, `value`, with the ECB's timestamps. A blank `valid_to` means the value is still current. The download (`includeHistory=true`) lists each change to an observation and each deletion; a row runs from one change to the next.
- `MANIFEST.csv` (file sizes and SHA-256), `LAST_REFRESH.txt`.

The downloads are reduced to runs of unchanged values. Either file gives the value of every observation at every time exactly as downloaded.

## Dates

An ECB vintage carries the time it became valid. An OECD edition is a month (`YYYYMM`) with no published release day. `weathervane-macro-conditioning` counts an edition from the first day of the following month, which never uses data before it was published but can be several weeks late.

## Notes

- The euro-area aggregates differ by source: the ECB's moving composition, the OECD's EA19 and EA20. Unemployment rates and growth rates are close across them; index levels are not comparable, so indicators are computed within one vintage at a time.
- The ECB's real-time industrial production stops with the June 2025 vintage and its HICP with the October 2026 vintage; the OECD editions continue industrial production. The OECD's euro-area consumer prices end at December 2025 after Eurostat's 2026 changes to the HICP.
- The OECD API allows 60 queries an hour; the script makes one OECD request and four ECB requests.

## Licence and terms

- OECD: the OECD's terms and conditions let users extract, copy, adapt and share its data for any purpose, commercial included, with appropriate credit to the OECD, and leave it to the user to check whether any data are owned by a third party (https://www.oecd.org/en/about/terms-conditions.html). Cite "OECD, Short-term economic statistics revisions".
- ECB: publicly available ESCB statistics may be reused free of charge on condition that the source is quoted ("Source: ECB statistics") and that the statistics are not modified; third-party data need the originator's permission (https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html). The files here re-encode the downloaded values without changing any. On the database: Giannone, Henry, Lalik and Modugno (2012), "An area-wide real-time database for the euro area", Review of Economics and Statistics 94(4).
- Retrieved: 2026-12-31; weekly after that.
