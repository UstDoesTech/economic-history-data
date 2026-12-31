# economic-history-data

Public economic history datasets, kept as downloaded from their original sources. Each folder has a README with the source, licence and citation, and a manifest with file sizes and checksums.

| Folder | Dataset | Files | Size (MB) | Licence |
|---|---|---|---|---|
| [`reinhart-rogoff-this-time-is-different`](reinhart-rogoff-this-time-is-different/) | Reinhart and Rogoff, This Time Is Different | 115 | 114 | Authors' data; cite the book |
| [`maddison-project-database-2023`](maddison-project-database-2023/) | Maddison Project Database 2023 | 1 | 5 | CC BY 4.0 |
| [`penn-world-table-11`](penn-world-table-11/) | Penn World Table 11.0 | 5 | 13 | CC BY 4.0 |
| [`jorda-schularick-taylor-macrohistory-r6`](jorda-schularick-taylor-macrohistory-r6/) | Jordà-Schularick-Taylor Macrohistory Database, Release 6 | 7 | 9 | CC BY-NC-SA 4.0 (non-commercial) |
| [`bank-of-england-millennium-of-macroeconomic-data`](bank-of-england-millennium-of-macroeconomic-data/) | Bank of England: A Millennium of Macroeconomic Data for the UK (v3.1) | 1 | 28 | Not stated on page; check |
| [`bank-of-england-historical-balance-sheets-and-lender-of-last-resort`](bank-of-england-historical-balance-sheets-and-lender-of-last-resort/) | Bank of England historical balance sheets and lender-of-last-resort dataset | 3 | 16 | Not stated on page; check |
| [`schmelzing-eight-centuries-of-real-interest-rates`](schmelzing-eight-centuries-of-real-interest-rates/) | Schmelzing: Eight centuries of global real interest rates, 1311-2018 | 1 | 2 | Not stated on page; check |
| [`clio-infra`](clio-infra/) | Clio Infra | 87 | 37 | Not stated on page; check |
| [`allen-unger-commodity-prices`](allen-unger-commodity-prices/) | Allen-Unger Global Commodity Prices Database | 974 | 36 | CC BY-SA 4.0 |
| [`gpih-global-prices-and-incomes`](gpih-global-prices-and-incomes/) | Global Price and Income History Group (UC Davis) data files | 168 | 52 | Not stated on page; check |
| [`tradhist-cepii-bilateral-trade-1827-2014`](tradhist-cepii-bilateral-trade-1827-2014/) | TRADHIST (CEPII): historical bilateral trade and gravity data, 1827-2014 | 10 | 137 | Etalab 2.0 |
| [`ricardo-trade-1800-1938`](ricardo-trade-1800-1938/) | RICardo: trade between nations, c. 1800-1938 | 4008 | 101 | ODbL 1.0 |
| [`riksbank-historical-monetary-statistics-sweden`](riksbank-historical-monetary-statistics-sweden/) | Sveriges Riksbank: Historical Monetary and Financial Statistics for Sweden | 22 | 8 | Not stated on page; check |
| [`slavevoyages-transatlantic-slave-trade`](slavevoyages-transatlantic-slave-trade/) | SlaveVoyages: Trans-Atlantic Slave Trade Database | 5 | 37 | Not stated on page; check |
| [`nber-macrohistory-database`](nber-macrohistory-database/) | NBER Macrohistory Database | 3494 | 14 | Not stated on page; check |
| [`escoe-historical-data-uk`](escoe-historical-data-uk/) | ESCoE Historical Data UK | 105 | 133 | Not stated; check source |
| [`shiller-us-stock-housing-and-long-term-data`](shiller-us-stock-housing-and-long-term-data/) | Shiller: US stock market, housing and long-term data | 3 | 2 | Not stated; check source |
| [`fred-alfred-macro-series`](fred-alfred-macro-series/) | FRED and ALFRED: US rates, yields, credit, FX, commodities, volatility, financial conditions and macro series (refreshed weekly by a GitHub Action) | 92 | 13 | Terms apply; check source |
| [`macro-events`](macro-events/) | Derived: 126 macro-events with tail lengths and cascade links (from the JST, Reinhart-Rogoff, Maddison and FRED folders) | 2 | 0 | CC BY-NC-SA 4.0 (follows JST) |
| [`weathervane-factor-panel`](weathervane-factor-panel/) | Derived: daily and monthly factor panel for the Weathervane scenario engine, with splices, masks, conditioning series, regime flags and checks (rebuilt weekly from the folders above) | 45 | 16 | Follows each input; see folder README |
| [`weathervane-event-corpus`](weathervane-event-corpus/) | Derived: 182 dated market events (1873-2026) with directed links, near-misses and firm-adaptation evidence, and an election layer of 996 national votes in 25 countries since 1926; market moves around each computed from the factor panel (rebuilt weekly) | 22 | 5 | Editorial content written for this repo; computed files follow the panel's inputs |
| [`weathervane-covariance-references`](weathervane-covariance-references/) | Derived: regime-tagged covariance matrices (full, calm, stress and by shock type; daily, weekly and monthly) with stress windows taken from the event corpus (rebuilt weekly) | 19 | 3 | Follows the panel's inputs |
| [`weathervane-sector-connectedness`](weathervane-sector-connectedness/) | Derived: net directional spillovers between US sectors (Diebold-Yilmaz connectedness from a VARX with macro controls), 14 sectors and 12 industries, with a dated net transmitter or receiver role for each and a replication check against Nguyen, Chevapatrakul and Mateut (2022) (rebuilt weekly) | 21 | 7 | Follows the Ken French and FRED inputs |
| [`weathervane-tail-asymmetry`](weathervane-tail-asymmetry/) | Derived: downside and upside tail scales of the event corpus's market moves by scenario category, a reference skewed Student-t (skew_t) implementation with tests, engine fixtures, and an NFCI skewness check (rebuilt weekly) | 21 | 1 | Code: as the repo; computed files follow the corpus's inputs |
| [`weathervane-hindcast`](weathervane-hindcast/) | Derived: hindcast of Weathervane's shock propagation over the event corpus since 1992, with point-in-time covariance references, scored by event group, regime and method against gates and a committed baseline, with the propagation reference implementation and engine fixture, copula sensitivity and a two-primary hindcast (rebuilt weekly, checked nightly) | 27 | 3 | Follows the corpus's and panel's inputs |
| [`weathervane-persistence`](weathervane-persistence/) | Derived: how long event effects last (market retention at 3 to 24 months; US production and unemployment paths against random months), the persistence advisory rule and its fixtures (rebuilt weekly) | 20 | 1 | Follows the corpus's and panel's inputs |
| [`weathervane-retrieval`](weathervane-retrieval/) | Derived: shock-type compatibility matrix, re-rank and type-mismatch reference implementation, type signatures from the corpus and the retrieval evaluation (rebuilt weekly) | 15 | 1 | Code and configuration: as the repo; computed files follow the corpus's inputs |
| [`weathervane-macro-conditioning`](weathervane-macro-conditioning/) | Derived: US macro data as it was known at the time (ALFRED vintages), a real-time regime tag checked against NBER dates, and cascade-detection rules with their validation against the corpus's edges and near-misses (rebuilt weekly) | 17 | 2 | Follows `fred-alfred-macro-series` (FRED terms); code and configuration: as the repo |
| [`kenneth-french-data-library`](kenneth-french-data-library/) | Kenneth R. French Data Library: daily US factors from 1926, US industry portfolios (daily, and monthly with firm counts and sizes), developed, Europe and emerging factors (refreshed weekly) | 9 | 6 | Not stated; check source |
| [`fed-excess-bond-premium`](fed-excess-bond-premium/) | Federal Reserve Board: GZ credit spread, excess bond premium and recession probability, monthly from 1973 (refreshed weekly) | 1 | 0 | Not stated; check source |
| [`ofr-financial-stress-index`](ofr-financial-stress-index/) | Office of Financial Research Financial Stress Index, daily from 2000 (refreshed weekly) | 1 | 1 | Not stated; check source |
| [`caldara-iacoviello-geopolitical-risk`](caldara-iacoviello-geopolitical-risk/) | Caldara-Iacoviello Geopolitical Risk Index: daily from 1985, monthly historical from 1900 (refreshed weekly) | 2 | 6 | Not stated; check source |
| [`baker-bloom-davis-economic-policy-uncertainty`](baker-bloom-davis-economic-policy-uncertainty/) | Baker-Bloom-Davis Economic Policy Uncertainty: US daily, US, UK, Europe and global monthly (refreshed weekly) | 5 | 0 | Not stated; check source |
| [`bank-of-england-database-rates-and-fx`](bank-of-england-database-rates-and-fx/) | Bank of England Database: gilt par yields, Bank Rate, SONIA and sterling exchange rates, including the pre-euro currencies to 2001, daily (refreshed weekly) | 19 | 1 | Check Bank of England terms |
| [`wikidata-national-elections`](wikidata-national-elections/) | Wikidata: elections and referendums with dates and results, 25 countries from 1926 (refreshed weekly) | 25 | 2 | CC0 |
| [`parlgov-elections-and-cabinets`](parlgov-elections-and-cabinets/) | ParlGov: parliamentary elections, cabinets and parties in EU and OECD democracies (refreshed weekly) | 3 | 1 | CC BY-SA 4.0 |
| [`world-bank-commodity-prices-pink-sheet`](world-bank-commodity-prices-pink-sheet/) | World Bank Commodity Price Data (Pink Sheet), monthly from 1960 (refreshed weekly) | 1 | 1 | CC BY 4.0 |

Folders marked "refreshed weekly" (other than FRED) are re-downloaded every Monday by the "Refresh open sources" workflow, which runs `scripts/fetch_sources.py` over each folder's `sources.csv`. A download replaces the stored file only if it matches the file's type and is at least half its size; a download that fails these checks is tried again three times over about five minutes, and if it still fails the stored file is kept and the run is marked failed. A file whose `sources.csv` row sets `max_stale_days` (one so far: the daily policy-uncertainty index, which FRED also carries) only raises a warning until its stored copy is that many days old. `WEATHERVANE.md` maps the datasets used by the Weathervane scenario engine to these folders and lists what is still missing.

## Not included

- **IMF Historical Public Debt Database and Laeven-Valencia banking crises database:** imf.org returned "Access Denied" to automated requests.
- **World Inequality Database:** the full bulk file is about 1 GB, too large for this repo. Subsets can be pulled by country or indicator.
- **Federico-Tena World Trade Historical Database:** I couldn't find direct file links on its page.
- **Marshall Library A-Z datasets list:** a directory of about 60 portals, not a repository. Apart from Shiller (added) and entries already here (Penn World Table, ESCoE Historical Data UK), the rest are query interfaces (FRED, ALFRED, Bank of England database, FRASER, ONS), licensed or login-only services (Capital IQ, CRSP, ICPSR, UK Data Service, Finaeon) or finance and survey data outside economic history.
- **Historical Statistics of the United States** (Cambridge) and **MeasuringWorth:** behind a paywall or built around calculators, with terms that restrict redistribution.

Several sources above state no licence on their download page. Check each before reusing the data outside research.
