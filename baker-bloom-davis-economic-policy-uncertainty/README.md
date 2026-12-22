# Baker, Bloom and Davis: Economic Policy Uncertainty indices

Newspaper-based Economic Policy Uncertainty (EPU) indices.

- **`All_Daily_Policy_Data.csv`:** US daily news-based EPU index from 1 January 1985 (columns `day`, `month`, `year`, `daily_policy_index`).
- **`US_Policy_Uncertainty_Data.xlsx`:** US monthly news-based EPU from January 1900, newest month first.
- **`UK_Policy_Uncertainty_Data.xlsx`:** UK monthly EPU from January 1998.
- **`Europe_Policy_Uncertainty_Data.xlsx`:** European monthly EPU, by country, from 1987.
- **`Global_Policy_Uncertainty_Data.xlsx`:** GDP-weighted global monthly EPU from 1997.

- **Source:** https://www.policyuncertainty.com/
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 5, unmodified. `MANIFEST.csv` gives each file's size and SHA-256; `sources.csv` lists the download URLs.
- **Licence:** None stated on the download pages. Check before reuse beyond research.
- **Cite as:** Baker, S. R., Bloom, N. and Davis, S. J. (2016), "Measuring Economic Policy Uncertainty", *Quarterly Journal of Economics* 131(4), 1593-1636.

## Notes

- The daily index is updated every day at the source, so each commit is a snapshot from its refresh date.
- The site has further indices (trade policy, categorical, other countries) not included here.
