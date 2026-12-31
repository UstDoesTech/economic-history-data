# Datasets for the Weathervane scenario engine

Weathervane's factor model, regime masks, event corpus and calibration use open data only. This file maps each input to the folder that holds it in this repo and lists what is still missing. The data in each source folder stays as downloaded. The splices and masks below are applied in [`weathervane-factor-panel/`](weathervane-factor-panel/), a derived folder rebuilt from the source folders every week: 40 daily factors from 1926, 19 monthly factors from 1871, conditioning series and regime flags, in Weathervane's change conventions. The event corpus, with the observed market moves around 182 events and every national vote in 25 countries since 1926, the links between them and the cascades that did not happen, is in [`weathervane-event-corpus/`](weathervane-event-corpus/), rebuilt from the panel every week. The covariance references the engine propagates through (full, calm, stress and by shock type, with stress windows taken from the corpus) are in [`weathervane-covariance-references/`](weathervane-covariance-references/), rebuilt after the corpus. Net directional spillovers between US sectors, for the connectedness column of the resilience lens (uplift J), are in [`weathervane-sector-connectedness/`](weathervane-sector-connectedness/). The downside and upside tail scales of the corpus's moves by scenario category, with the reference `skew_t` marginal, its validator rule and engine fixtures (uplift F), are in [`weathervane-tail-asymmetry/`](weathervane-tail-asymmetry/). The hindcast of the propagation over the corpus, with point-in-time references and a committed baseline (uplift I), is in [`weathervane-hindcast/`](weathervane-hindcast/). How long event effects last, for the persistence advisory (uplift H), is in [`weathervane-persistence/`](weathervane-persistence/); the shock-type compatibility matrix, re-rank and retrieval evaluation (uplift G) are in [`weathervane-retrieval/`](weathervane-retrieval/). US, UK and euro-area macro data as it was known at the time (from ALFRED, OECD and ECB vintages), the regime tags and the cascade-detection rules with their validation (corpus graph addendum B) are in [`weathervane-macro-conditioning/`](weathervane-macro-conditioning/).

## Coverage

| Weathervane input | Role | Folder | Series or file | Daily from |
|---|---|---|---|---|
| US total equity market | factor | `kenneth-french-data-library` | Mkt-RF + RF | 1926-07 |
| US sector returns | sector grain, connectedness | `kenneth-french-data-library` | 12 and 49 industry portfolios (daily returns; monthly firm counts and sizes for sector weights) | 1926-07 |
| Developed and Europe equity | factor | `kenneth-french-data-library` | Developed and Europe 3 factors | 1990-07 |
| Emerging markets equity | factor | `kenneth-french-data-library` | Emerging 5 factors | monthly, 1989-07 |
| US Treasury yields | factor | `fred-alfred-macro-series` | DTB3, DGS1MO to DGS30, DFII10 | 1954-01 (DTB3) |
| UK gilt yields, Bank Rate, SONIA | factor | `bank-of-england-database-rates-and-fx` | IUDSNPY, IUDMNPY, IUDLNPY, IUDBEDR, IUDSOIA | 1993-11 (10y) |
| US credit spreads, long history | factor | `fred-alfred-macro-series` | BAA10Y, AAA10Y (daily); BAA, AAA (monthly from 1919-01) | 1983-01 (AAA10Y), 1986-01 (BAA10Y) |
| US credit spreads, ICE BofA | factor | `fred-alfred-macro-series` | BAMLC0A0CM, BAMLC0A4CBBB, BAMLH0A0HYM2 | 2023-12 (FRED serves three years; the repo keeps older observations from 2026-12-29) |
| Euro and EM credit spreads | factor | `fred-alfred-macro-series` | BAMLHE00EHYIOAS, BAMLEMCBPIOAS | 2023-12 (FRED serves three years; the repo keeps older observations from 2026-12-29) |
| US credit spread, long history | factor (monthly), identification | `fed-excess-bond-premium` | gz_spread, ebp | monthly, 1973-01 |
| Sterling and other FX | factor | `bank-of-england-database-rates-and-fx`, `fred-alfred-macro-series` | XUDLUSS, XUDLERS, XUDLBK67; DEXUSUK, DEXUSEU, DEXJPUS, DEXSZUS, DEXCHUS | 1971-01 (DEXUSUK) |
| Dollar indices | factor | `fred-alfred-macro-series` | DTWEXM (to 2019), DTWEXBGS, DTWEXAFEGS, DTWEXEMEGS | 1973-01 (DTWEXM) |
| Oil and gas | factor | `fred-alfred-macro-series` | DCOILBRENTEU, DCOILWTICO, DHHNGSP; WTISPLC (monthly from 1946) | 1986-01 |
| Commodities, long history | factor (monthly), corpus | `world-bank-commodity-prices-pink-sheet` | Monthly Prices sheet, including gold | monthly, 1960-01 |
| Implied volatility | factor | `fred-alfred-macro-series` | VXOCLS (to 2021-09), VIXCLS, OVXCLS, GVZCLS, VXEEMCLS | 1986-01 (VXO), 1990-01 (VIX), 2007-05 (OVX), 2008-06 (GVZ) |
| Financial conditions and stress | regime masks, skew calibration | `fred-alfred-macro-series`, `ofr-financial-stress-index` | NFCI, ANFCI and sub-indices, STLFSI4; OFR FSI | weekly 1971 (NFCI); daily 2000 (OFR) |
| Geopolitical risk | corpus dating, shock typing | `caldara-iacoviello-geopolitical-risk` | GPR daily; GPRH monthly from 1900 | 1985-01 |
| Policy uncertainty | corpus dating, shock typing | `baker-bloom-davis-economic-policy-uncertainty` | US daily EPU; US, UK, Europe, global monthly | 1985-01 |
| Elections and referendums | election layer, election-scenario analogues | `wikidata-national-elections`, `parlgov-elections-and-cabinets` | national votes, dates, winners; parliamentary results and cabinets | 1926 |
| Non-US exchange rates for election reactions | election layer | `fred-alfred-macro-series`, `bank-of-england-database-rates-and-fx` | DEXCAUS, DEXUSAL, DEXBZUS, DEXMXUS, DEXINUS, DEXKOUS, DEXSFUS; pre-euro sterling rates XUDLDMS to XUDLFMS | 1971 (FRED), 1975 (BoE) |
| Macro conditioning, recession dates | regime tagging | `fred-alfred-macro-series` | USREC, CPIAUCSL, UNRATE, INDPRO, PAYEMS (with vintages) | monthly |
| Real-time macro state and cascade rules | regime tag, cascade-detection rules (addendum B), for the US, the UK and the euro area | `weathervane-macro-conditioning` | realtime_panel.csv, realtime_panel_uk.csv, realtime_panel_ea.csv; economies.yaml; cascade_rules.yaml; code/macro_rules.py; fixtures/ | business days: US from 1960-03, UK from 1999-03, euro area from 2001-01 |
| UK and euro-area macro vintages | real-time panels | `oecd-ecb-real-time-macro` | OECD revisions editions (UK from 1999, euro area from 2015); ECB Real Time Database (euro area from 2001) | monthly editions |
| Euro-area policy rates and yields | euro-area curve and policy-rate indicators | `ecb-data-portal-euro-area-rates` | deposit facility and main refinancing rates (daily); 10-year benchmark yield and 3-month Euribor (monthly) | 1999 (daily), 1970 (monthly) |
| Event corpus | magnitude derivation, analogue retrieval, hindcast | `weathervane-event-corpus` | events.yaml, edges.yaml, near_misses.yaml; observed/daily_moves.csv, monthly_moves.csv, sector_moves.csv; context.csv | 1873 (monthly), 1926 (daily) |
| Covariance references | shock propagation, Monte Carlo, risk measures | `weathervane-covariance-references` | references.csv, covariances.csv, factors.csv; masks/ | 1871 (monthly), 1990 (daily and weekly) |
| Sector connectedness | resilience lens: net transmitter or receiver column | `weathervane-sector-connectedness` | net_roles.csv; connectedness/, rolling/; checks/replication.csv | 1969 (14 sectors), 1926 (12 industries); rolling from 1987 |
| Tail asymmetry and skew_t | marginal family, derive.py defaults, validator rule, engine fixtures | `weathervane-tail-asymmetry` | evidence.csv; code/skew_t.py; fixtures/; checks/nfci_skewness.csv | follows the corpus |
| Hindcast | propagation validation (uplift I), method arbitration, model monitoring feed | `weathervane-hindcast` | summary.csv; checks/comparisons.csv; baseline/ | events from 1992 |
| Persistence | persistence advisory and note (uplift H) | `weathervane-persistence` | category_durations.csv; code/persistence_rule.py; fixtures/ | follows the corpus |
| Shock-type retrieval | analogue re-ranking and type-mismatch rule (uplift G) | `weathervane-retrieval` | compatibility.yaml; code/rerank.py; checks/eval_gates.csv | follows the corpus |
| Long-run context | corpus, pre-1926 events | `shiller-us-stock-housing-and-long-term-data`, `jorda-schularick-taylor-macrohistory-r6`, `reinhart-rogoff-this-time-is-different`, `bank-of-england-millennium-of-macroeconomic-data`, `macro-events` | as described in each folder | monthly or annual |

Series whose FRED notes carry a copyright notice are included and flagged `copyright_in_notes` in `fred-alfred-macro-series/series_metadata.csv`; their owners' terms apply to reuse (see that folder's README). FRED serves only the most recent three years of the ICE BofA series. Since 2026-12-29 the refresh keeps observations that have left FRED's window (the series are marked `keep_history`), so the files reach back to 22 December 2023 and their history grows from there; see the folder's README.

## Splice and mask rules

These close the open items that blocked the first clean data snapshot. `weathervane-factor-panel/code/build_panel.py` applies them; `weathervane-factor-panel/checks/` holds the diagnostics. The downloaded files are left unchanged.

- **Long daily US equity history.** Daily total-market return = Mkt-RF + RF (both in percent) from `F-F_Research_Data_Factors_daily`, cumulated to an index from 1 July 1926. FRED's SP500 is limited to ten years and is tagged pre-approval required.
- **DTB3 and DGS3MO.** DTB3 is quoted on a bank-discount basis and DGS3MO on a bond-equivalent basis. Convert DTB3 to bond-equivalent yield (BEY = 365·d / (360 − 91·d), with d as a decimal) and use it to 1982-07-30, with DGS3MO from 1982-08-02. DGS3MO starts on 1981-09-01, but until August 1982 its gap to the converted DTB3 averages 6.6bp, with months up to 14bp; from August 1982 it is about 1bp. Report the gap rather than adjusting for it.
- **DTWEXM and DTWEXBGS.** Different currency baskets. Splice daily log changes at 2006-01-02 and flag the basket change.
- **VXOCLS and VIXCLS.** VXO (S&P 100, pre-2003 method) runs higher than VIX. Before 1990-01-02, use VXO rescaled by the regression of VIX on VXO over 1990-2003 (VIX = 1.876 + 0.864 × VXO, R² 0.97 on the 2026-12-22 build), and take log changes of the spliced level so that levels and changes agree. VXOCLS ends in September 2021.
- **WTI on 2020-04-20.** DCOILWTICO is −36.98. Keep the raw value and mask the log returns for 2020-04-20 and 2020-04-21. Brent is the oil factor in the engine.
- **VXEEMCLS on 2021-04-22.** 53.51, between 20.16 and 19.42, with no matching move in other volatility indices. Dropped as an error in the source.
- **Daily policy uncertainty.** `EPU_US_DAILY` comes from the authors' file in `baker-bloom-davis-economic-policy-uncertainty`. If that file is older than FRED's copy (`USEPUINDXD`), because its last download was refused, the panel extends it with FRED's later days; the authors' values win wherever both exist. `weathervane-factor-panel/BUILD_INFO.json` records how many days came from FRED.
- **NFCI vintages.** Not fetched from ALFRED (the full history is re-estimated weekly). Stress masks record the exact NFCI file they were built from (`weathervane-factor-panel/BUILD_INFO.json` gives its SHA-256), so mask membership cannot change after the fact.

## Not yet in the repo

| Dataset | Use | Status |
|---|---|---|
| Daily gold spot price | factor | FRED dropped the LBMA series. Monthly gold is in the Pink Sheet; GVZCLS covers gold volatility only. No open daily source found. |
| Daily non-US equity index levels (FTSE, DAX) and non-US sector indices | factor, sector grain | Stooq did not respond from the build workspace. To be tested from the GitHub Actions runner. |
| ECB CISS stress index and euro-area yields as factors | factor, euro-area regime masks | The ECB Data Portal API now responds (policy rates, the 10-year yield and Euribor are in `ecb-data-portal-euro-area-rates`). CISS not yet fetched. |
| ICE BofA credit spreads before 2023-12 | factor | FRED serves three years only, and the repo's kept history starts in December 2023. Long credit history is covered by Moody's BAA10Y/AAA10Y (daily) and BAA/AAA (monthly from 1919) and the GZ spread (monthly from 1973). |
| Dutch gas (TTF) | factor | No open source. Proxy only. |
| Local daily market series for election reactions: Turkish lira, Argentine peso, Indonesian rupiah, and euro-area national equity indices and government bond yields | election layer | FRED has none of these currencies; national euro-area indices and yields are not in the open sources here. Those votes are measured on regional series (`measured_on` = regional in `weathervane-event-corpus/elections/elections.csv`), which understates the local reaction. |
| ONS Business Insights and Conditions Survey; BoE Decision Maker Panel | firm adaptation evidence | Not started. |
| IMF PortWatch chokepoint transits | corpus, monitoring | Not started. |
| Philadelphia Fed Survey of Professional Forecasters | calibration benchmark | Not started; the source responds. |
| UCDP conflict data | corpus | Not started. |
| EM-DAT disasters | corpus | Free for non-commercial use only. Not to be automated until the licence is reviewed. |
