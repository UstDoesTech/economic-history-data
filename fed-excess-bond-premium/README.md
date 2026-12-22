# Federal Reserve Board: excess bond premium and GZ credit spread

Monthly Gilchrist-Zakrajšek (GZ) corporate credit spread, the excess bond premium (EBP) and the model-implied 12-month recession probability, as published and updated by the Federal Reserve Board.

- **`ebp_csv.csv`:** columns `date`, `gz_spread`, `ebp`, `est_prob`, monthly from January 1973.

- **Source:** https://www.federalreserve.gov/econres/notes/feds-notes/ebp_csv.csv, the data file for the FEDS Note "Updating the Recession Risk and the Excess Bond Premium".
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 1, unmodified. `MANIFEST.csv` gives its size and SHA-256; `sources.csv` gives the download URL.
- **Licence:** None stated on the download page. Federal Reserve Board publication. Check before reuse beyond research.
- **Cite as:** Gilchrist, S. and Zakrajšek, E. (2012), "Credit Spreads and Business Cycle Fluctuations", *American Economic Review* 102(4), 1692-1720; Favara, G., Gilchrist, S., Lewis, K. F. and Zakrajšek, E. (2016), "Updating the Recession Risk and the Excess Bond Premium", FEDS Notes, Board of Governors of the Federal Reserve System.

## Notes

- The EBP is the part of the GZ spread not explained by expected default risk. The model is re-estimated when the file is updated, so past values can change between refreshes. The git history of `ebp_csv.csv` keeps each version.
- Values are in percentage points.
