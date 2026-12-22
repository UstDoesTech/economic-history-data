# Datasets for the Weathervane scenario engine

Weathervane's factor model, regime masks, event corpus and calibration use open data only. This file maps each input to the folder that holds it in this repo and lists what is still missing. The data in each folder stays as downloaded; the splices and masks described below are applied in Weathervane's own ingestion layer, not here.

## Coverage

| Weathervane input | Role | Folder | Series or file | Daily from |
|---|---|---|---|---|
| US total equity market | factor | `kenneth-french-data-library` | Mkt-RF + RF | 1926-07 |
| US sector returns | sector grain, connectedness | `kenneth-french-data-library` | 12 and 49 industry portfolios | 1926-07 |
| Developed and Europe equity | factor | `kenneth-french-data-library` | Developed and Europe 3 factors | 1990-07 |
| Emerging markets equity | factor | `kenneth-french-data-library` | Emerging 5 factors | monthly, 1989-07 |
| US Treasury yields | factor | `fred-alfred-macro-series` | DTB3, DGS1MO to DGS30, DFII10 | 1954-01 (DTB3) |
| UK gilt yields, Bank Rate, SONIA | factor | `bank-of-england-database-rates-and-fx` | IUDSNPY, IUDMNPY, IUDLNPY, IUDBEDR, IUDSOIA | 1993-11 (10y) |
| US credit spreads, daily | factor | none | BAMLC0A0CM, BAMLC0A4CBBB, BAMLH0A0HYM2, BAA10Y, AAA10Y skipped (copyright) | not held |
| Euro and EM credit spreads | factor | none | BAMLHE00EHYIOAS, BAMLEMCBPIOAS skipped (copyright) | not held |
| US credit spread, long history | factor (monthly), identification | `fed-excess-bond-premium` | gz_spread, ebp | monthly, 1973-01 |
| Sterling and other FX | factor | `bank-of-england-database-rates-and-fx`, `fred-alfred-macro-series` | XUDLUSS, XUDLERS, XUDLBK67; DEXUSUK, DEXUSEU, DEXJPUS, DEXSZUS, DEXCHUS | 1971-01 (DEXUSUK) |
| Dollar indices | factor | `fred-alfred-macro-series` | DTWEXM (to 2019), DTWEXBGS, DTWEXAFEGS, DTWEXEMEGS | 1973-01 (DTWEXM) |
| Oil and gas | factor | `fred-alfred-macro-series` | DCOILBRENTEU, DCOILWTICO, DHHNGSP; WTISPLC (monthly from 1946) | 1986-01 |
| Commodities, long history | factor (monthly), corpus | `world-bank-commodity-prices-pink-sheet` | Monthly Prices sheet, including gold | monthly, 1960-01 |
| Implied volatility | factor | `fred-alfred-macro-series` | VXOCLS only (1986-01 to 2021-09); VIXCLS, OVXCLS, GVZCLS, VXEEMCLS skipped (copyright) | 1986-01 |
| Financial conditions and stress | regime masks, skew calibration | `fred-alfred-macro-series`, `ofr-financial-stress-index` | NFCI, ANFCI and sub-indices, STLFSI4; OFR FSI | weekly 1971 (NFCI); daily 2000 (OFR) |
| Geopolitical risk | corpus dating, shock typing | `caldara-iacoviello-geopolitical-risk` | GPR daily; GPRH monthly from 1900 | 1985-01 |
| Policy uncertainty | corpus dating, shock typing | `baker-bloom-davis-economic-policy-uncertainty` | US daily EPU; US, UK, Europe, global monthly | 1985-01 |
| Macro conditioning, recession dates | regime tagging | `fred-alfred-macro-series` | USREC, CPIAUCSL, UNRATE, INDPRO, PAYEMS (with vintages) | monthly |
| Long-run context | corpus, pre-1926 events | `shiller-us-stock-housing-and-long-term-data`, `jorda-schularick-taylor-macrohistory-r6`, `reinhart-rogoff-this-time-is-different`, `bank-of-england-millennium-of-macroeconomic-data`, `macro-events` | as described in each folder | monthly or annual |

The FRED fetcher leaves out any series whose FRED notes contain the word "copyright" (`fred-alfred-macro-series/SKIPPED.csv`). On the 2026-12-22 run this removed all seven credit spread series and VIX, OVX, GVZ and VXEEM. NFCI, its sub-indices and STLFSI4 came through. FRED tags the ICE BofA series as "pre-approval required" and the Moody's and CBOE series as "citation required".

## Rules for Weathervane's ingestion layer

These close the open items that blocked the first clean data snapshot. Each produces a derived series and leaves the downloaded files unchanged.

- **Long daily US equity history.** Daily total-market return = Mkt-RF + RF (both in percent) from `F-F_Research_Data_Factors_daily`, cumulated to an index from 1 July 1926. FRED's SP500 is limited to ten years and is tagged pre-approval required.
- **DTB3 and DGS3MO.** DTB3 is quoted on a bank-discount basis and DGS3MO on a bond-equivalent basis. Convert DTB3 to bond-equivalent yield (BEY = 365·d / (360 − 91·d), with d as a decimal) before splicing at 1981-09-01, and report the mean gap over the overlap rather than adjusting for it.
- **DTWEXM and DTWEXBGS.** Different currency baskets. Splice daily log changes at 2006-01-02 and flag the basket change.
- **VXOCLS and VIXCLS.** VXO (S&P 100, pre-2003 method) runs higher than VIX. Splice daily log changes at 1990-01-02. If a level series is needed, rescale VXO by the regression of VIX on VXO over 1990-2003 and record the coefficients. This rule applies only if VIXCLS is brought into the repo; at present only VXOCLS is held, and it ends in September 2021.
- **WTI on 2020-04-20.** DCOILWTICO is −36.98. Keep the raw value and mask the log returns for 2020-04-20 and 2020-04-21. Brent is the oil factor in the engine.
- **NFCI vintages.** Not fetched from ALFRED (the full history is re-estimated weekly). Stress masks record the commit of `fred/NFCI.csv` they were built from, so mask membership cannot change after the fact.

## Not yet in the repo

| Dataset | Use | Status |
|---|---|---|
| Daily gold spot price | factor | FRED dropped the LBMA series. Monthly gold is in the Pink Sheet; GVZCLS covers gold volatility only. No open daily source found. |
| Daily non-US equity index levels (FTSE, DAX) and non-US sector indices | factor, sector grain | Stooq did not respond from the build workspace. To be tested from the GitHub Actions runner. |
| ECB rates and the CISS stress index | factor, euro-area regime masks | The ECB Data Portal API did not respond from the build workspace. To be tested from the runner. |
| Daily credit spreads (ICE BofA, Moody's) and CBOE volatility indices (VIX, OVX, GVZ) | factor | Skipped by the FRED copyright rule. Open fallbacks now held: the GZ spread (monthly, from 1973) for credit and VXO (to 2021) for equity volatility; realised volatility can be computed from index returns. The Moody's and CBOE series are tagged citation required, the ICE BofA series pre-approval required. |
| Dutch gas (TTF) | factor | No open source. Proxy only. |
| ONS Business Insights and Conditions Survey; BoE Decision Maker Panel | firm adaptation evidence | Not started. |
| IMF PortWatch chokepoint transits | corpus, monitoring | Not started. |
| Philadelphia Fed Survey of Professional Forecasters | calibration benchmark | Not started; the source responds. |
| UCDP conflict data | corpus | Not started. |
| EM-DAT disasters | corpus | Free for non-commercial use only. Not to be automated until the licence is reviewed. |
