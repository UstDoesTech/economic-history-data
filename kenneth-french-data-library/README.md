# Kenneth R. French Data Library: daily factors and industry portfolios

Daily Fama-French factor returns and industry portfolio returns from the Kenneth R. French Data Library (Tuck School of Business, Dartmouth).

- **`F-F_Research_Data_Factors_daily_CSV.zip`:** US market excess return (Mkt-RF), SMB, HML and the risk-free rate (RF), daily from 1 July 1926. Mkt-RF + RF is a daily US total-market return over the whole period.
- **`F-F_Research_Data_5_Factors_2x3_daily_CSV.zip`:** the five-factor set (adds RMW and CMA), daily from 1963.
- **`F-F_Momentum_Factor_daily_CSV.zip`:** the momentum factor, daily from 3 November 1926.
- **`12_Industry_Portfolios_daily_CSV.zip`** and **`49_Industry_Portfolios_daily_CSV.zip`:** value- and equal-weighted daily returns for US industry portfolios from 1926.
- **`49_Industry_Portfolios_CSV.zip`:** the monthly and annual version of the 49 industry portfolios, which also holds the number of firms and the average firm size in each portfolio each month. `weathervane-sector-connectedness` uses those two tables to weight the 49 industries into 14 sectors by market capitalisation.
- **`Developed_3_Factors_Daily_CSV.zip`** and **`Europe_3_Factors_Daily_CSV.zip`:** three-factor sets for developed markets and Europe, daily from July 1990.
- **`Emerging_5_Factors_CSV.zip`:** five-factor set for emerging markets, monthly from July 1989.

- **Source:** https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html
- **Retrieved:** 2026-12-22, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`). The library itself updates monthly, with returns lagging about two months.
- **Files:** 9 zip files, unmodified as downloaded; each holds one CSV. Kept zipped because the 49-industry file is 21 MB unzipped against 4 MB zipped, and the library rewrites it every month. `MANIFEST.csv` gives each file's size and SHA-256; `sources.csv` lists the download URLs.
- **Licence:** None stated on the page. Built from the CRSP database. Check before reuse beyond research.
- **Cite as:** Fama, E. F. and French, K. R. (1993), "Common risk factors in the returns on stocks and bonds", *Journal of Financial Economics* 33(1), 3-56; Fama, E. F. and French, K. R. (2015), "A five-factor asset pricing model", *Journal of Financial Economics* 116(1), 1-22; and the Kenneth R. French Data Library.

## Notes

- Returns are in percent. Each CSV has a few lines of notes above the header, and the industry files hold several tables one after another (value-weighted, then equal-weighted, and so on), each with its own heading line.
- The file header says the risk-free rate comes from Ibbotson Associates until May 2024 and from the ICE BofA US 1-Month Treasury Bill Index from June 2024.
- The library revises history when CRSP data or methodology change, so successive commits can differ before the latest month.
