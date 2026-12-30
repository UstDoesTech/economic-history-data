# Weathervane persistence

Data for uplift H of the literature uplifts addendum (persistence-aware windows and horizon honesty). The corpus already computes 12-month and 24-month windows for every event. This folder turns them, together with US real-economy series, into what the validator's persistence advisory and the narrator's persistence note need: how long a category's effects last, measured against what happens after ordinary months.

`code/build_persistence.py` builds it from the event corpus and the factor panel, and the weekly refresh rebuilds it. `SUMMARY.md` gives the current figures.

## Measures

**Market retention.** For each event, the primary factor is chosen by the hindcast's rule (`weathervane-hindcast/hindcast.yaml`). Retention at 3, 12 and 24 months is the factor's move over that window divided by its move over the first month, from the corpus's own windows:

- 1 means the first month's move was kept.
- Below 0.5 means it mostly reversed.
- Above 1.5 means it compounded.

Category tables give the median, and the shares that reversed and compounded by 24 months. Ratios are unstable when the first month's move is small, so the shares are the steadier figures.

**Real economy against random months.** Two US series are followed for 36 months from the month before each event:

- industrial production, as its log deviation from the linear trend of the five years before;
- the unemployment rate, as its change.

For a group of events, the mean path is compared with the mean path after the same number of months drawn at random from every month since 1953 that has the full history (2,000 draws, seeded by group). A month counts as significant when the group's mean is beyond the random months' 90% band in the adverse direction. Reported for each series:

- the peak excess and its month;
- the last significant month and the number of significant months.

The **persistence month** is the later of the two series' last significant months. Each event month counts once per group, and only events whose region is US, global or Canada enter, since the series are American.

A simpler measure was tried first and dropped: the month in which each event's own path reached its worst point. After random months, production and unemployment reach their worst points at similar times (median 15 months), so that measure tracked the business cycle rather than the event.

## The persistence advisory

`code/persistence_rule.py` is the reference rule for the validator (WS3) and the narrator (WS7). It raises the advisory `PERSISTENCE_HORIZON_SHORT` when all of these hold:

- the scenario's category is credit or financial (`persistence.yaml`);
- no hypothesised shock type is symbolic;
- the horizon is shorter than half the persistence month.

The persistence month is the larger of the category's and those of the hypothesised shock types. The advisory carries the narrator's note, for example: "Horizon 3 months. After past credit supply events, US unemployment was still significantly above its usual path 25 months later and industrial production was still significantly below trend 14 months later (8 event months, against random months)." It never blocks.

The fixtures in `fixtures/` (made by `fixtures/make_fixtures.py`, each carrying the duration rows it was judged on) cover the addendum's gates:

- WS3: a 3-month credit spec validates with the advisory present;
- WS7: a symbolic-type scenario attracts no note;
- a 24-month credit spec, a financial spec with no stated type, and a geopolitical spec.

`code/test_persistence.py` checks them.

## What it shows

Read with `SUMMARY.md`; the figures below are from the build committed with this folder.

- **Market moves neither reverse nor compound as a rule.** The median 24-month retention is 0.71 across all events and across risk-off events. Individual events split about evenly between mostly reversing and compounding by 24 months, which is what a random walk after the first month would give. The narrator should not tell a user that a market loss of this kind usually recovers, or usually deepens.
- **Real-economy effects outlast the market windows.** After risk-off events, US unemployment runs significantly above its usual path until month 18, with the largest excess (+0.86 percentage points) at month 12. Industrial production falls about 1.4% below trend within three months, and that shortfall is significant only to month 4.
- **Credit supply and monetary events last longest.** After credit-supply events, unemployment is still significantly elevated 25 months on and production 14 months on. After monetary events the figure is 21 months. Both groups are small (8 and 11 event months).
- **Uncertainty events leave no significant real-economy trace** within 36 months.
- **Events marked `long` in the corpus do last longer:** a persistence month of 15, against 9 for `standard` (`checks/window_profile.csv`), though only five long-profile events are US-relevant.
- **Geopolitical and energy events have too few US-relevant event months** (fewer than five) for a real-economy estimate.

## Files

| File | Content |
|---|---|
| `persistence.yaml` | Spans, trend window, null draws, report months, US-relevant regions, advisory settings |
| `event_durations.csv` | Per event: primary, 1-, 3-, 12- and 24-month moves and retention; production gap and unemployment change at 6, 12, 24 and 36 months |
| `real_paths.csv` | Per event and month 0 to 36: production gap and unemployment change |
| `category_paths.csv` | Per group, series and month: group mean, random-month median and 90% band, excess, significance |
| `category_durations.csv` | Per group: retention medians and shares; peak excess, last significant month and significant months for each series; persistence month |
| `checks/window_profile.csv` | The same for the corpus's window profiles |
| `code/persistence_rule.py`, `code/test_persistence.py` | The advisory rule and its tests |
| `fixtures/` | Advisory fixtures and the script that made them |
| `SUMMARY.md`, `BUILD_INFO.json`, `MANIFEST.csv` | Figures, input checksums, output checksums (code and fixtures excluded) |

The build is deterministic.

## Limits

- **US series only.** Events in other regions enter only through their US effects, so the real-economy measures say nothing about the UK, the euro area or emerging markets.
- **Overlapping events.** Event months close together (several in 2008, for example) are not independent, so the significance bands are narrower than they should be. The last significant month is an indication, not a test result.
- **Market and real-economy series only.** The scarring literature behind uplift H finds R&D and productivity losses over three to seven years. Those are not measured here, and the 36-month span cannot see them.
