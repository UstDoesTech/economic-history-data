# World Bank Commodity Price Data (the Pink Sheet): monthly

Monthly prices and price indices for about 70 commodities (energy, metals including gold, agriculture and fertilisers) from the World Bank's Commodity Markets Outlook data.

- **`CMO-Historical-Data-Monthly.xlsx`:** sheets `Monthly Prices` (nominal US dollars, from January 1960), `Monthly Indices` (2010 = 100), `Description` and `Index Weights`.

- **Source:** https://www.worldbank.org/en/research/commodity-markets
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`). The World Bank updates the file early each month.
- **Files:** 1, unmodified. `MANIFEST.csv` gives its size and SHA-256; `sources.csv` gives the download URL.
- **Licence:** CC BY 4.0, as listed for the World Bank Commodity Price Data in the World Bank Data Catalog. Check the catalog entry before reuse.
- **Cite as:** World Bank, Commodity Price Data (The Pink Sheet).

## Notes

- Units differ by commodity and are given on the `Monthly Prices` sheet and in `Description`.
- The download URL is a document link on thedocs.worldbank.org. If the World Bank moves the file, the refresh will fail and the URL in `sources.csv` will need updating.
