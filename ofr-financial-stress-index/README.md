# Office of Financial Research: Financial Stress Index

Daily OFR Financial Stress Index (OFR FSI) and its breakdowns by category (credit, equity valuation, safe assets, funding, volatility) and by region (United States, other advanced economies, emerging markets).

- **`fsi.csv`:** daily from 3 January 2000.

- **Source:** https://www.financialresearch.gov/financial-stress-index/ (data file https://www.financialresearch.gov/financial-stress-index/data/fsi.csv)
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 1, unmodified. `MANIFEST.csv` gives its size and SHA-256; `sources.csv` gives the download URL.
- **Licence:** None stated on the download page. US government publication (Office of Financial Research, US Treasury). Check before reuse beyond research.
- **Cite as:** Monin, P. J. (2019), "The OFR Financial Stress Index", *Risks* 7(1), 25; and Office of Financial Research, OFR Financial Stress Index.

## Notes

- The index is zero at average stress; positive values mean above-average stress. The category and region columns sum to the headline index.
- The OFR re-estimates the index, so past values can change between refreshes. The git history of `fsi.csv` keeps each version.
