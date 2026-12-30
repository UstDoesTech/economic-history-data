# Wikidata: national elections, referendums and their results

Elections and referendums for 25 countries, with dates and results, as returned by Wikidata's SPARQL endpoint. One file per country, from 1926.

Countries: the US, the UK, France, Germany, Italy, Spain, Japan, Canada, Brazil, Mexico, India, Turkey, South Africa, Argentina, Indonesia, South Korea, Greece, the Netherlands, Portugal, Ireland, Austria, Belgium, Finland, Australia and Switzerland (`countries.csv`, which also lists the historical states counted for each, such as West Germany and the Weimar Republic).

- **`raw/<ISO2>.csv`:** One query answer per country, with rows sorted and otherwise unmodified. Wikidata returns rows in no fixed order, so the sort keeps a file unchanged between refreshes unless its content changed. Columns:
  - `e`, `label`: the Wikidata item and its English label.
  - `country`: the country item.
  - `t`, `prec`: the date (P585) and its precision: 11 is a day, 10 a month, 9 a year.
  - `cls`, `clsLabel`: the item's class.
  - `jur`: the jurisdiction (P1001).
  - `art`: the English Wikipedia article.
  - `succ`, `succLabel`, `partyLabel`: successful candidates (P991) and their party (P102).
  - `win`, `winLabel`: winners (P1346).

  An item has one row for each combination of these values.
- **`countries.csv`:** The country list, the country's Wikidata ids and any extra election classes queried for it.
- **`code/fetch_elections.py`:** The download script. It uses the standard library only.

Source and refresh:
- **Source:** https://query.wikidata.org/ (the QLever mirror of Wikidata if the main endpoint fails).
- **Retrieved:** 2026-12-30. The "Refresh open sources" workflow re-runs the script every Monday, and the "Fetch elections from Wikidata" workflow runs it when the script or the country list changes (see `LAST_REFRESH.txt`).
- **Files:** 25 country files. `MANIFEST.csv` gives each file's size and SHA-256.
- **Licence:** CC0 (Wikidata's structured data).
- **Cite as:** Wikidata, https://www.wikidata.org/, queried as in `code/fetch_elections.py`.

## Notes

- **Local and other votes:** Wikidata files local, regional, colonial and by-elections under the same classes as national votes, so the files hold far more than national votes. This folder keeps the answers as returned. [`weathervane-event-corpus`](../weathervane-event-corpus/) selects the national votes with the rules in its `elections_rules.yaml` and corrects or adds votes in `elections_overrides.yaml`. Its `elections/review.csv` lists every item left out and why.
- **Results:** coverage is uneven. Presidential items usually carry the successful candidate. Parliamentary items often do not, so the corpus takes the largest party and whether the prime minister's party stayed in office from [`parlgov-elections-and-cabinets`](../parlgov-elections-and-cabinets/) where it covers the country.
- **Dates:**
  - Some items give only a year or month. The corpus marks those votes `date_uncertain` and does not measure them.
  - Some items carry wrong dates, and some recent votes are not yet in Wikidata. The overrides file records each correction.
- **Download checks:** a download replaces a stored file only if it parses with the expected header and has at least half the stored file's rows.
