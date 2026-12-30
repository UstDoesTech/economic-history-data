# ParlGov: parliamentary elections, cabinets and parties

ParlGov's database of parliamentary and European Parliament elections, cabinets and parties for 37 EU and OECD democracies, most from 1900 or 1945. It has one row per party per election or cabinet, with vote shares, seats, the prime minister's party and the parties in each cabinet.

- **`view_election.csv`:** One row per party per election. Columns: `election_type` (`parliament` or `ep`), `election_date`, `vote_share`, `seats`, `seats_total`, party names, `left_right`, and the ids that link elections, the previous parliamentary election and the previous cabinet.
- **`view_cabinet.csv`:** One row per party per cabinet. Columns: `start_date`, `cabinet_name`, `caretaker`, `cabinet_party` (1 if in the cabinet), `prime_minister` (1 for the prime minister's party), `seats`, and the election and cabinet ids.
- **`view_party.csv`:** Parties, with party family and positions on several expert scales.

- **Source:** https://www.parlgov.org/ (development version, CSV, UTF-8)
- **Retrieved:** 2026-12-30, then weekly by the "Refresh open sources" workflow (see `LAST_REFRESH.txt`).
- **Files:** 3, unmodified. `MANIFEST.csv` gives each file's size and SHA-256; `sources.csv` lists the download URLs.
- **Licence:** CC BY-SA 4.0.
- **Cite as:** Döring, H., Huber, C. and Manow, P. (2022), *Parliaments and governments database (ParlGov): Information on parties, elections and cabinets in established democracies*, development version.

## Notes

- Coverage ends at different dates by country: several 2023–2025 elections (the UK in 2024, the Netherlands in 2023 and 2025, among others) are not yet in the development version. [`wikidata-national-elections`](../wikidata-national-elections/) covers them, along with presidential elections, referendums and countries outside ParlGov.
- The US, Brazil, Mexico, India, South Africa, Argentina, Indonesia and South Korea are not covered.
- [`weathervane-event-corpus`](../weathervane-event-corpus/) uses the files to record each election's largest party and whether the prime minister's party stayed in office.
