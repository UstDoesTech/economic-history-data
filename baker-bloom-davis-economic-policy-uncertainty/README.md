# Baker, Bloom and Davis: Economic Policy Uncertainty indices

Newspaper-based Economic Policy Uncertainty (EPU) indices.

- **`All_Daily_Policy_Data.csv`:** US daily news-based EPU index from 1 January 1985 (columns `day`, `month`, `year`, `daily_policy_index`).
- **`US_Policy_Uncertainty_Data.xlsx`:** US monthly news-based EPU from January 1900, newest month first.
- **`UK_Policy_Uncertainty_Data.xlsx`:** UK monthly EPU from January 1998.
- **`Europe_Policy_Uncertainty_Data.xlsx`:** European monthly EPU, by country, from 1987.
- **`Global_Policy_Uncertainty_Data.xlsx`:** GDP-weighted global monthly EPU from 1997.

- **Source:** https://www.policyuncertainty.com/
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 5, unmodified. `MANIFEST.csv` gives each file's size and SHA-256; `sources.csv` lists the download URLs; `REFRESH_STATUS.csv` gives the date the daily file was last downloaded successfully.
- **Licence:** None stated on the download pages. Check before reuse beyond research.
- **Cite as:** Baker, S. R., Bloom, N. and Davis, S. J. (2016), "Measuring Economic Policy Uncertainty", *Quarterly Journal of Economics* 131(4), 1593-1636.

## Notes

- The daily index is updated every day at the source, so each commit is a snapshot from its refresh date. The authors revise the most recent days as more articles are counted.
- The site sits behind a web firewall (Sucuri) that now and then answers an automated request for the daily file with an HTML page instead of the CSV; this happened on the 28 December 2026 refresh, after working on 24 December. The refresh script now repeats a download that fails its checks three times over about five minutes and logs what came back. If all attempts fail, the stored file is kept and the run reports a warning rather than a failure for up to 14 days after the last successful download (`max_stale_days` in `sources.csv`), then fails.
- FRED republishes the same daily index as `USEPUINDXD` (in `fred-alfred-macro-series`). Its history matches this file exactly except for the latest two weeks or so, where FRED lags the authors' revisions. When this file is older than FRED's, the factor panel extends it with FRED's later days and records how many in its `BUILD_INFO.json`.
- The site has further indices (trade policy, categorical, other countries) not included here.
