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
| [`fred-alfred-macro-series`](fred-alfred-macro-series/) | FRED and ALFRED: US rates, yields and macro series (refreshed weekly by a GitHub Action) | 59 | 10 | Terms apply; check source |
| [`macro-events`](macro-events/) | Derived: 126 macro-events with tail lengths and cascade links (from the JST, Reinhart-Rogoff, Maddison and FRED folders) | 2 | 0 | CC BY-NC-SA 4.0 (follows JST) |

## Not included

- **IMF Historical Public Debt Database and Laeven-Valencia banking crises database:** imf.org returned "Access Denied" to automated requests.
- **World Inequality Database:** the full bulk file is about 1 GB, too large for this repo. Subsets can be pulled by country or indicator.
- **Federico-Tena World Trade Historical Database:** I couldn't find direct file links on its page.
- **Marshall Library A-Z datasets list:** a directory of about 60 portals, not a repository. Apart from Shiller (added) and entries already here (Penn World Table, ESCoE Historical Data UK), the rest are query interfaces (FRED, ALFRED, Bank of England database, FRASER, ONS), licensed or login-only services (Capital IQ, CRSP, ICPSR, UK Data Service, Finaeon) or finance and survey data outside economic history.
- **Historical Statistics of the United States** (Cambridge) and **MeasuringWorth:** behind a paywall or built around calculators, with terms that restrict redistribution.

Several sources above state no licence on their download page. Check each before reusing the data outside research.
