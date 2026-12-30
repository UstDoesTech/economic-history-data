# Bank of England Database: UK gilt yields, policy rates and sterling exchange rates

Daily series from the Bank of England's Interactive Database (IADB), one CSV per series code.

| File | Series | Daily from |
|---|---|---|
| `IUDSNPY.csv` | 5-year nominal par yield, gilts | December 1993 |
| `IUDMNPY.csv` | 10-year nominal par yield, gilts | November 1993 |
| `IUDLNPY.csv` | 20-year nominal par yield, gilts | January 2000 |
| `IUDBEDR.csv` | Bank Rate | January 1975 |
| `IUDSOIA.csv` | SONIA | January 1997 |
| `XUDLUSS.csv` | US dollar per pound sterling, spot | January 1975 |
| `XUDLERS.csv` | Euro per pound sterling, spot | January 1999 |
| `XUDLBK67.csv` | Sterling effective exchange rate index | January 1990 |
| `XUDLDMS.csv` | Deutsche mark per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLFFS.csv` | French franc per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLILS.csv` | Italian lira per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLSPS.csv` | Spanish peseta per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLNGS.csv` | Dutch guilder per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLBFS.csv` | Belgian franc per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLASS.csv` | Austrian schilling per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLIPS.csv` | Irish pound per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLPES.csv` | Portuguese escudo per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLGDS.csv` | Greek drachma per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |
| `XUDLFMS.csv` | Finnish markka per pound sterling, spot (discontinued with the euro) | January 1975 to December 2001 |

- **Source:** https://www.bankofengland.co.uk/boeapps/database/ (each file's query URL is in `sources.csv`)
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 19, unmodified CSV output of the IADB download. `MANIFEST.csv` gives each file's size and SHA-256.
- **Licence:** Check the Bank of England's terms of use (https://www.bankofengland.co.uk/legal) before reuse beyond research.
- **Cite as:** Bank of England, Bankstats / Interactive Database, series codes as listed.

## Notes

- Each CSV has two columns, `DATE` (for example `02 Jan 1975`) and the series code.
- The IADB query start date is 1 January 1963; each series begins at its own first observation. A start date of 1950 returns an error page rather than data.
- Longer gilt yield histories at monthly or annual frequency are in `bank-of-england-millennium-of-macroeconomic-data/`.
- The pre-euro currency rates (`XUDLDMS` to `XUDLFMS`) were added on 2026-12-30. [`weathervane-event-corpus`](../weathervane-event-corpus/) crosses them through `XUDLUSS` to get each currency per US dollar, to measure market reactions to elections before 2002.
