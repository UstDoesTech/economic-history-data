# Real-time macro conditioning: build summary

- United States: 17424 business days, 1960-03-15 to 2026-12-25.
- United Kingdom: 7254 business days, 1999-03-01 to 2026-12-17.
- Euro area: 6782 business days, 2001-01-03 to 2026-12-31.

## Regime tags against recession dating

Days on which both the real-time tag and the dating are known. Dating: United States, NBER business cycle dates (FRED USREC), monthly; United Kingdom, Two or more consecutive quarters of falling real GDP in the latest OECD edition (there is no official UK dating committee); Euro area, CEPR-EABCN Euro Area Business Cycle Dating Committee, quarterly.

| Economy | Recession days tagged | Expansion days tagged | Agreement | Expansion tags within 24 months of a trough |
|---|---|---|---|---|
| United States | 1510 of 2061 (73.3%) | 2935 of 15352 (19.1%) | 80.0% | 2753 of 2935 (94%) |
| United Kingdom | 180 of 571 (31.5%) | 1719 of 6527 (26.3%) | 70.3% | 940 of 1719 (55%) |
| Euro area | 538 of 846 (63.6%) | 1270 of 5936 (21.4%) | 76.7% | 837 of 1270 (66%) |

Days from each dated recession's first day to the first real-time recessionary tag (negative: before it):

| Economy | Recession start | End | First real-time tag | Days after start |
|---|---|---|---|---|
| United States | 1960-05-02 | 1961-03-01 | 1960-09-09 | 130 |
| United States | 1970-01-01 | 1970-12-01 | 1969-11-07 | -55 |
| United States | 1973-12-03 | 1975-04-01 | 1974-04-05 | 123 |
| United States | 1980-02-01 | 1980-08-01 | 1980-05-02 | 91 |
| United States | 1981-08-03 | 1982-12-01 | 1981-11-06 | 95 |
| United States | 1990-08-01 | 1991-04-01 | 1990-10-05 | 65 |
| United States | 2001-04-02 | 2001-12-03 | 2001-05-04 | 32 |
| United States | 2008-01-01 | 2009-07-01 | 2008-03-07 | 66 |
| United States | 2020-03-02 | 2020-05-01 | 2020-04-03 | 32 |
| United Kingdom | 2008-04-01 | 2009-07-01 | 2008-12-01 | 244 |
| United Kingdom | 2020-01-01 | 2020-07-01 | 2019-10-01 | -92 |
| United Kingdom | 2023-07-03 | 2024-01-01 | 2023-11-01 | 121 |
| Euro area | 2008-04-01 | 2009-07-01 | 2008-09-03 | 155 |
| Euro area | 2011-10-03 | 2013-04-01 | 2012-03-07 | 156 |
| Euro area | 2020-01-01 | 2020-07-01 | 2020-04-29 | 119 |

## Corpus events

| Economy | Events | Recessionary | Non-recessionary | Unknown |
|---|---|---|---|---|
| United States | 141 | 29 | 104 | 8 |
| United Kingdom | 14 | 3 | 8 | 3 |
| Euro area | 27 | 9 | 11 | 7 |

Unknown: before the economy's real-time panel starts, or data missing.

Reconciliation (addendum B.3 ingestion gate):

| Event | Economy | Expected | Real-time | OK |
|---|---|---|---|---|
| evt_lehman_2008 | us | recessionary | recessionary | yes |
| evt_abqaiq_2019 | us | non_recessionary | non_recessionary | yes |
| evt_uk_blue_monday_2009 | uk | recessionary | recessionary | yes |
| evt_brexit_2016 | uk | non_recessionary | non_recessionary | yes |
| evt_cyprus_2013 | ea | recessionary | recessionary | yes |
| evt_french_election_2017 | ea | non_recessionary | non_recessionary | yes |

## Cascade-detection rules

| Rule | Indicator | Economies | Status | Positives fired | Negatives fired | Passes gate | Why not |
|---|---|---|---|---|---|---|---|
| CR-0001 | curve_min_18m | ea, uk, us | candidate | 7 of 9 | 2 of 3 | no | false-alarm rate 0.67 above 1/3 |
| CR-0002 | claims_4wk_change_z | us | candidate | 0 of 2 | 0 of 3 | no | 2 positive instances with data, gate needs 3; hit rate 0.00 below 2/3 |
| CR-0003 | indpro_yoy | ea, uk, us | candidate | 3 of 8 | 0 of 0 | no | 0 negative instances with data, gate needs 2; hit rate 0.38 below 2/3 |
| CR-0004 | cpi_yoy | ea, uk, us | candidate | 1 of 1 | 0 of 0 | no | 1 positive instance with data, gate needs 3; 0 negative instances with data, gate needs 2 |
| CR-0005 | policy_rate_change_24m | ea, uk, us | candidate | 2 of 2 | 1 of 2 | no | 2 positive instances with data, gate needs 3; false-alarm rate 0.50 above 1/3 |
