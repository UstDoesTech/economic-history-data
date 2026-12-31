# ECB Data Portal: euro-area policy rates and market yields

Euro-area rates from the ECB Data Portal's financial market (`FM`) dataset, downloaded as published by `scripts/fetch_sources.py` from `sources.csv`. Used by `weathervane-macro-conditioning` for the euro-area yield curve and policy-rate indicators. These series are not revised.

| File | Series | Frequency | From |
|---|---|---|---|
| `FM.D.U2.EUR.4F.KR.DFR.LEV.csv` | ECB deposit facility rate | daily | 1999 |
| `FM.D.U2.EUR.4F.KR.MRR_FR.LEV.csv` | ECB main refinancing operations, fixed rate | daily | 1999 |
| `FM.M.U2.EUR.4F.BB.U2_10Y.YLD.csv` | euro-area 10-year government benchmark bond yield | monthly average | 1970 |
| `FM.M.U2.EUR.RT.MM.EURIBOR3MD_.HSTA.csv` | 3-month Euribor | monthly average | 1994 |

Each file is the ECB's `csvdata` format (`KEY`, the series dimensions, `TIME_PERIOD`, `OBS_VALUE`). `MANIFEST.csv` has sizes and SHA-256; `LAST_REFRESH.txt` the last download.

## Licence and terms

Publicly available ESCB statistics may be reused free of charge on condition that the source is quoted ("Source: ECB statistics") and that the statistics are not modified; third-party data need the originator's permission (https://www.ecb.europa.eu/stats/ecb_statistics/governance_and_quality_framework/html/usage_policy.en.html). Euribor is administered by the European Money Markets Institute and is third-party data in that sense: check EMMI's terms before reuse beyond research.

Retrieved: 2026-12-31; weekly after that.
