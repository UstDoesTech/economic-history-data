# Weathervane event corpus

Derived: 156 dated market events from 1873 to 2026, the directed links between them, and the cascades that did not happen, with the market moves around each event computed from [`weathervane-factor-panel`](../weathervane-factor-panel/). Built for the Weathervane scenario engine, which uses past events as analogues when sizing a hypothetical shock.

The editorial files say what happened and when. The build computes how markets moved. No market move is typed into the editorial files, and the build rebuilds everything from the panel each week.

## Files

**Editorial (edited by hand, validated by the build)**

| File | Contents |
|---|---|
| `events.yaml` | Dated market events: date, region, categories, shock type, expected market direction, description, notes on the anchor date and on confounding events, references and sources. |
| `edges.yaml` | Directed links from one event to another through a named transmission mechanism, with evidence strength, policy response and a regime-adjustment note. |
| `near_misses.yaml` | Events after which a known mechanism could have produced a cascade but did not, each with the adverse moves a cascade would have produced. |
| `adaptation.yaml` | Entries of real-economy evidence on how firms adapted to an event, from published studies. |
| `taxonomy.yaml` | Controlled vocabularies, with definitions, for every coded field. |
| `references.yaml` | Full citations for every reference id used. |

**Computed by `code/build_corpus.py`**

| File | Contents |
|---|---|
| `events.csv` | One row per event: anchor session, region, tags and computed data coverage. |
| `observed/daily_moves.csv` | Each event × daily factor × window: start and end dates and levels, change, number of observations, trailing standard deviation and z-score. |
| `observed/sector_moves.csv` | Each event × US industry (12 portfolios) × window: log return and z-score. |
| `observed/monthly_moves.csv` | Each event × monthly factor × window, back to 1871. |
| `context.csv` | Conditions at each event: NFCI, STLFSI4 and OFR stress indices before the anchor; daily geopolitical risk and US policy uncertainty on the anchor with their percentile in the prior year; excess bond premium and its 3-month change; GZ spread; NBER recession indicator. |
| `edges.csv` | Edges with `lag_days` computed from the two events' dates, and source and target regions. |
| `near_misses.csv` | Each near-miss check measured, whether it materialised, and the near-miss's status. |
| `composition.csv` | Counts by region, shock type, decade, market direction and mechanism type. |
| `checks/anchor_check.csv` | For each event, the session within three of the anchor with the largest cross-factor move. |
| `checks/direction_check.csv` | Each event's expected market direction against the measured moves. |
| `SUMMARY.md` | Generated on every build: current counts, coverage, direction and anchor check results, near-miss outcomes and composition. |
| `BUILD_INFO.json`, `MANIFEST.csv` | SHA-256 of every input read, and size and SHA-256 of every output. |

## Windows

Windows count trading sessions in the panel's calendar from the event's anchor (`event_date`). For each factor, the start is its last observation before the anchor; an event is skipped for a factor whose last observation is more than 10 sessions before the anchor.

| Window | End |
|---|---|
| `pre5` | Runs from five sessions before the start to the start: what moved before the event. |
| `d1` | The factor's first observation on or after the anchor, so a market closed on the anchor day (9/11, Sandy, US holidays) is measured from its reopening. |
| `d5`, `1m`, `3m`, `12m`, `24m` | The factor's last observation on or before the 5th, 21st, 63rd, 252nd or 504th session counted from the anchor. |

Monthly windows (`monthly_moves.csv`) start at the month before the anchor month and end at the anchor month (`1mo`), two months later (`3mo`), 11 (`12mo`) or 23 (`24mo`); `pre3mo` covers the three months before the start.

Changes follow the panel's conventions: log changes for prices, indices and volatility, changes in percentage points for yields and spreads. Every window is computed for every event; an event's `window_profile` says which windows carry its story (`long` for events whose effects persist, `slow` for those event windows fit poorly). Windows that would run past the end of the data are left out, so recent events have no 12-month or 24-month rows yet.

**z-scores.** `z` = change / (trailing standard deviation of daily changes × √(number of observations in the window)). The standard deviation uses the factor's last 252 daily changes before the anchor (at least 120; monthly: last 36 monthly changes, at least 24). It puts moves in different eras and factors on one scale. Fat tails make large z-scores more common than a normal distribution implies.

## Graph: edges and near-misses

The schema follows the corpus graph addendum (draft v0.1), with two changes: `lag_days` is computed rather than entered, and the mechanism list gains `conflict_escalation` for the 2023-2026 Middle East sequence. The addendum's worked fixture, Vienna 1873 to the US Panic of 1873, is edge E-0001; its computed lag is 132 days, as in the addendum. The 32 edges span 8 mechanism types, which meets the addendum's fixture gate (at least 10 edges across at least 3 mechanisms).

`conditional_magnitude` is narrative on every edge: no magnitude has yet been derived from data. `regime_adjustment` is filled in on every edge; an empty note means not yet reviewed. `evidence_strength` is `recurring_pattern` where the same mechanism links several pairs in the corpus or the literature.

A near-miss names the adverse moves a cascade would have produced (`checks`). A check materialises when the move is adverse and its z-score is above 2. If any check materialises, the near-miss is marked `review: a check materialised`, because the data then disagree with calling it a near-miss. On the build of 2026-12-29, 17 of 18 near-misses were confirmed by the data. The exception is NM-0008: after the February 2018 volatility unwind, Baa spreads over Treasuries widened by 14bp in a month (z = 2.03), just over the threshold.

## Checks

The checks are for review. Nothing is changed or removed because of them.

- **Anchor check.** For the sessions from three before to three after the anchor, the root-mean-square z-score of the daily changes in seven core factors (US and European equity, US 10-year yield, Baa spread, broad dollar, Brent, US equity volatility). `review` is true when another session has an intensity of at least 2 and 1.5 times the anchor's. On the 2026-12-29 build, 22 events were flagged (`SUMMARY.md` lists the current ones). Most have a confounding event nearby or a documented delay between the news and the biggest move (the 1939 Labor Day closure), which is recorded in the event's notes (for example the Fed's 50bp cut two sessions after Northern Rock, or the S&P downgrade of Greece four days after its bailout request). Two (1931 and the US Labor Day of 2011) are flagged on a single factor.
- **Direction check.** A risk-off score is the mean of −z(equity), z(US equity volatility) and z(Baa spread) over the five-session window, using European equities for European and UK events and US equities otherwise. A risk-off event agrees when the score is above 0.5, a risk-on event when it is below −0.5, and a negligible event when no z-score exceeds 2. `agree_first_session_only` marks events that agree on the first session and reverse within five (the 2024 yen unwind, for example). Mixed and sector-rotation events are not tested. On the 2026-12-29 build: 93 agree, 23 agree on the first session only, 11 weak, 6 disagree, 21 not tested and 2 without daily data (`SUMMARY.md` has the current counts and lists the weak and disagreeing events). The six disagreements are each explained in the event's notes, or are findings in their own right (equities rose after the April 2026 blockade). Emerging-market events whose reaction stayed local (the Brazil downgrade of 2015, South Africa's finance minister in 2015, Argentina's 2019 primary) are coded `negligible`, because `market_direction` describes the broad factors the check reads; their notes describe the local moves.
- **Coverage.** `events.csv` gives `data_coverage`: `daily_all_groups` when equity, rates, credit, FX, commodities and volatility all have a five-session window, `daily_partial` with the missing groups listed (events before 1980, and recent events until the equity data catch up), and `monthly_only` (the two 1873 events).

## Composition

The addendum asks for composition to be tracked by region and mechanism as well as by count. On the 2026-12-29 build the corpus leans towards the US (60 of 156 events) and towards the period since 2000 (126 events). Emerging-market regions outside China, where sudden stops and peg breaks dominate, have 19 events, one of them in Sub-Saharan Africa (`africa`, added to the taxonomy on 29 December 2026). `composition.csv` is rebuilt with every build, so changes in balance are visible over time.

## Dates and sources

`event_date` is the market anchor: the first trading session that could price the news. Where it differs from the calendar date of the event, `anchor_note` says why. The anchor dates of 7 events in the original seed were corrected on review against the data (9/11, North Korea 2017, Harvey, Sandy, Ebola, the Fitch downgrade and the 2026 Iran strikes). The 2026 events were dated from contemporary news reports, listed under `sources`.

Thirteen events were added in December 2026 from the covariance references' screen for market stress inside the calm mask (`weathervane-covariance-references/checks/unlisted_stress.csv`): Smoot–Hawley (1930), the October 1937 panic, Munich (1938), the outbreak of war in 1939, the invasion of France (1940), the September 1946 break, the 1962 flash crash, WorldCom (2002), the second UK bank rescue and the Financial Stability Plan (2009), the European second-wave lockdowns (2020), and the post-midterm and late-November AI selloffs (2026). Each was dated from contemporary or historical sources, listed under `sources`. The GameStop squeeze (2021) was recoded from negligible to risk-off on the same evidence. Episodes the screen still shows are mostly the persistent stress of 1932–34, run-ups to dated events, and stress that outlasted an event's window.

Every entry has `curation_status: draft`. Descriptions and notes were checked against the cited studies where one is given; most events still need sources added at editorial review.

## Rebuild

```
pip install -r weathervane-event-corpus/code/requirements.txt
python weathervane-event-corpus/code/build_corpus.py
```

The build reads the panel's committed files, so rebuild the panel first if its inputs changed. The "Refresh open sources" workflow does both every Monday. The "Check event corpus" workflow runs the build on any pull request that changes this folder, so an editorial change that fails validation (an unknown region, an edge to a missing event, a reference not in `references.yaml`) fails before merge. Two builds from the same inputs are byte-identical.

## Licence

Editorial content: written for this repo. Computed files follow the terms of the panel inputs they are built from (see `weathervane-factor-panel/README.md`). Cite the original data sources and studies, not this folder.

## Notes

- Shiller's long-term bond yield (`RATE_US_10Y_LONG`, used for the 1873 events) has identical monthly changes within many years before 1953, which suggests interpolation from annual data; its short monthly windows carry little information.
- The French Data Library ends about two months before the other daily series, so recent events have no equity windows until it updates.
- ICE BofA spreads start in December 2023 (FRED serves three years; the repo keeps what leaves its window); credit windows before then use Moody's Baa and Aaa spreads.
