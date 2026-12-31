# Real-time macro conditioning: build summary

Panel: 17424 business days, 1960-03-15 to 2026-12-25.

## Regime tag against NBER recession dates

Days on which both the real-time tag and the NBER date are known.

| | NBER recession | NBER expansion |
|---|---|---|
| real-time recessionary | 1510 | 2935 |
| real-time non-recessionary | 551 | 12417 |

The tag agrees with NBER on 80.0% of days. It catches 73.3% of recession days and is wrong on 19.1% of expansion days.

Days from each recession's first month (NBER) to the first real-time recessionary tag (negative: before it):

| Recession start | End | First real-time tag | Days after start |
|---|---|---|---|
| 1960-05-01 | 1961-03-01 | 1960-09-09 | 131 |
| 1970-01-01 | 1970-12-01 | 1969-11-07 | -55 |
| 1973-12-01 | 1975-04-01 | 1974-04-05 | 125 |
| 1980-02-01 | 1980-08-01 | 1980-05-02 | 91 |
| 1981-08-01 | 1982-12-01 | 1981-11-06 | 97 |
| 1990-08-01 | 1991-04-01 | 1990-10-05 | 65 |
| 2001-04-01 | 2001-12-01 | 2001-05-04 | 33 |
| 2008-01-01 | 2009-07-01 | 2008-03-07 | 66 |
| 2020-03-01 | 2020-05-01 | 2020-04-03 | 33 |

Of the 2935 expansion days tagged recessionary, 2753 (94%) fall in the 24 months after an NBER trough, when unemployment is often still rising and payrolls still falling.

## Corpus events

State just before each of 182 events: 36 recessionary, 132 non-recessionary, 14 unknown (before 1960 or data missing).

Reconciliation (addendum B.3 ingestion gate):

| Event | Expected | Real-time | OK |
|---|---|---|---|
| evt_lehman_2008 | recessionary | recessionary | yes |
| evt_abqaiq_2019 | non_recessionary | non_recessionary | yes |

## Cascade-detection rules

| Rule | Indicator | Status | Positives fired | Negatives fired | Passes gate | Why not |
|---|---|---|---|---|---|---|
| CR-0001 | t10y3m_min_18m | candidate | 6 of 9 | 2 of 3 | no | false-alarm rate 0.67 above 1/3 |
| CR-0002 | claims_4wk_change_z | candidate | 0 of 4 | 0 of 5 | no | hit rate 0.00 below 2/3 |
| CR-0003 | indpro_yoy | candidate | 3 of 7 | 0 of 0 | no | 0 negative instances with data, gate needs 2; hit rate 0.43 below 2/3 |
| CR-0004 | cpi_yoy | candidate | 1 of 1 | 0 of 0 | no | 1 positive instance with data, gate needs 3; 0 negative instances with data, gate needs 2 |
| CR-0005 | fedfunds_change_24m | candidate | 2 of 2 | 1 of 2 | no | 2 positive instances with data, gate needs 3; false-alarm rate 0.50 above 1/3 |
