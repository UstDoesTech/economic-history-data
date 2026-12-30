# Weathervane sector connectedness

Net directional spillovers between US equity sectors, for the connectedness column of Weathervane's resilience lens (uplift J of the literature uplifts addendum). Each sector gets one annotation, **net transmitter** or **net receiver**, with the estimation window it comes from and how stable that role has been. The figures describe how shocks to sector returns have spread between sectors in the window. They do not forecast anything and are not an input to the engine's calculations.

Rebuilt every week from the Ken French industry portfolios and the factor panel by `code/build_connectedness.py`. `SUMMARY.md` gives the current figures.

## Method

The method follows Nguyen, Chevapatrakul and Mateut (2022), who apply the Diebold and Yilmaz (2012, 2014) connectedness measures to 14 US sectors with macroeconomic controls.

1. **Sector returns.** Daily value-weighted returns of the 49 Fama-French industries are combined into the 14 non-government BEA sectors the paper uses (`sectors.yaml` gives the mapping), weighting each industry by its market capitalisation at the end of the previous month (number of firms times average firm size, from the monthly 49-industry file). The 12 Fama-French industries are also used as published, since that is the grain of `sector_moves.csv` in the event corpus. Excess returns subtract the Fama-French daily risk-free rate.
2. **Controls.** Daily changes in the 3-month Treasury yield, the term spread (10-year minus 3-month), the Moody's Baa-Aaa spread and the log broad dollar index, from `weathervane-factor-panel/daily/`. Levels are carried forward over days the bond market is closed and equities trade.
3. **Model.** A VARX(1) of the sector excess returns on their own lag, a constant and the same-day control changes, estimated by OLS.
4. **Connectedness.** The generalized forecast-error variance decomposition (Pesaran and Shin 1998) at a 10-session horizon, with each row normalised to sum to 100. Entry (i, j) is the share of sector i's forecast-error variance due to shocks to sector j. FROM others is the row sum off the diagonal, TO others the column sum off the diagonal, and NET = TO minus FROM. Total spillover is the average FROM. All are in percent.
5. **Role.** Estimated over the trailing three years of data. A positive NET makes the sector a net transmitter, a negative one a net receiver. The rolling series (200-session windows, stepped every 5 sessions) gives the share of windows ending in those three years in which the NET had the same sign: stable at 80% or more, mixed from 60%, unstable below. The latest 200-session NET is given alongside, so a role that is turning shows up.

## Annotation for the lens

`net_roles.csv` has one row per sector and grain. A lens row renders as the role, the window and the stability, for example "net transmitter, 2023-10-30 to 2026-10-30, stable". It is a column, not a chart, and it carries no recommendation.

## Replication check

The addendum's WS2 gate asks that the estimation reproduce the paper's qualitative ranking on the overlapping sample. On 3 January 2005 to 31 December 2020 the build requires manufacturing, professional and business services and wholesale trade to be the three largest transmitters (TO others) and agriculture the smallest, and stops with an error otherwise. `checks/replication.csv` sets every sector's TO, FROM and NET beside the published Table 2, with ranks and sign agreement. `checks/replication_subperiods.csv` does the same for the paper's four sub-periods (Table 6), reported but not gated.

The data differ from the paper's. The paper sorts CRSP stocks by NAICS code; here, Fama-French industries defined by SIC code are mapped to the NAICS sectors, so the boundaries are approximate (`sectors.yaml` notes where). The paper deducts the 3-month bill yield; here the 1-month bill rate the library supplies is used. With these differences the build reproduces the published total spillover to within a point and the ranking of TO and NET with Spearman correlations above 0.95; `SUMMARY.md` gives the current figures.

## Files

| File | Content |
|---|---|
| `sectors.yaml` | The 14-sector mapping from the 49 industries, the 12 industries, and the paper's published results used by the checks |
| `net_roles.csv` | Per grain and sector: role, NET, TO, FROM, window dates and sessions, stability, latest 200-session NET |
| `connectedness/<grain>_trailing_3y.csv` | Full connectedness table for the trailing three years (rows receive, columns transmit) |
| `connectedness/<grain>_latest_200d.csv` | The same for the latest 200 sessions |
| `connectedness/<grain>_since_1987.csv` | The same from 1987, when all the controls are available |
| `connectedness/sectors14_2005_2020.csv` | The same on the paper's sample |
| `rolling/<grain>_rolling.csv` | Per 200-session window (start and end dates): total spillover and each sector's TO, FROM and NET |
| `returns/sectors14_daily.csv`, `returns/industry12_daily.csv` | Daily excess returns, percent (14 sectors from 1969, when the last of the 49 industries starts; 12 industries from 1926) |
| `checks/replication.csv`, `checks/replication_subperiods.csv` | Comparison with the published tables |
| `SUMMARY.md`, `BUILD_INFO.json`, `MANIFEST.csv` | Figures, input checksums and versions, output checksums |

Each table in `connectedness/` begins with a comment line giving its window, number of sessions, model and total spillover.

## Notes

- The Ken French library publishes with a lag of about two months, so the latest window ends that far back. The window dates are in every file.
- The paper's mapping of firms to sectors uses NAICS codes from 2005 on; the industry mapping here applies the same SIC-based boundaries throughout, so the long history is consistent but sector boundaries do not move as firms change business.
- Rolling windows start in 1987 because the Baa-Aaa spread is daily only from 1986.
- The build is deterministic: the same inputs give byte-identical outputs.

## References

- Diebold, F. X. and Yilmaz, K. (2012), "Better to give than to receive: predictive directional measurement of volatility spillovers", *International Journal of Forecasting* 28(1), 57-66.
- Diebold, F. X. and Yilmaz, K. (2014), "On the network topology of variance decompositions: measuring the connectedness of financial firms", *Journal of Econometrics* 182(1), 119-134.
- Nguyen, L. X. D., Chevapatrakul, T. and Mateut, S. (2022), "Shock transmissions and business linkages among US sectors", *Annals of Operations Research*, doi:10.1007/s10479-022-04979-8 (CC BY 4.0).
- Pesaran, M. H. and Shin, Y. (1998), "Generalized impulse response analysis in linear multivariate models", *Economics Letters* 58(1), 17-29.
