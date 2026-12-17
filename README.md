# Marin Census

Explore statistics about Marin's people and communities

- **Audience:** County staff
- **Owner:** County of Marin
- **Status:** Alpha.
- **Data:** `marin-data` (`statistics/`): American Community Survey 5-year estimates, 2020–2024, for Marin County, its cities and towns, Census-designated places and census tracts.

## Home screen

The app can be added to a phone's, tablet's or computer's home screen, where it opens in its own window. After one visit with a connection, its pages open offline, and a notice says what needs a connection. It comes from the shared App Shell (`pwa:` in `marin.yml`).

## Run locally

```bash
python3 -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/`. Use HTTP, not `file://`. There is no build step.

## Pages

- **Places** (the default): a directory of places as cards (the name and its population) or a table of ten headline measures that sorts from its headings. The filter column has search and area type (tracts are off until chosen). The shell's Sort group on the cards (population or name, each way). The shell's Copy (Text, HTML, Markdown), Download (CSV, JSON and those) and Share in both layouts; Expand on the table. The layout, sort and filters are in the address.
- **A place** (`?place=marin-city`): all the measures by topic with margins of error and what each rate is out of, the same buttons, and the source.
- **Compare** (`?compare=novato,ross`): two or three places picked on their cards, side by side, with the ten headline measures.
- **Reports**: one tool for comparing places, for a place's profile, and for everything at once. A report is sections; a section is a table of the places and measures you choose, with no limit on how many. The place list is A to Z and narrows by area type, as the list's filter column does: an area type that is unchecked takes its places out of the report, and checking it brings them back. Select all takes what is shown. A table holds at most 11 columns across, so more than that makes several tables (part 1 of 3); the layout is automatic (the longer of places and measures runs down) or set by hand. Margins of error are on or off. The preview is the report. The shell's Copy (Text, HTML, Markdown) and Download (CSV, JSON report file and those) hold exactly that report, the CSV with a column for each margin of error and bound. A section can also have charts: choose bars or columns and any of the section's measures, and each gets a chart card like the ones in Marin Mentions, with its title and the shell's Copy, Download and Fullscreen. A chart shows one measure across the section's places, highest first, with each margin of error marked on its bar (at most 30 places; the 30 highest are shown and a note says so; places with no exact value are not drawn and are counted). It is drawn by the shell's shared chart code from the app's own numbers, with a sentence, a Data table and a readout you can move with the arrow keys, and the report holds it as a picture and as its sentence. A saved report file opens again. The report is in the address (everything is written as `*`). It uses the shell's report core (`window.marinReports`, `docs/reports.md` in marin-app-shell); `assets/report-model.js` turns the sections into the report.
- **Data**: the dataset (publisher, period, geography, retrieval date), the measures with their definitions, units and Census tables, and a download of all places.

## Data

`data/source/` holds files copied from `marin-data` (never edit them): run `python3 ../marin-data/scripts/sync_copies.py .`. Then `python3 scripts/build_data.py` writes `data/census.json`, the one file the page reads. The build only reshapes: nothing is rounded or calculated. `assets/format.js` rounds for display. `bash scripts/check.sh` fails if `data/census.json` is out of date.

## MarinOS search

`search-index.json` is the list MarinOS search reads (the `searchIndex` of this app's catalog entry in `marin-os`): every place, which opens its page, and every measure, which opens the Data tab. `scripts/build_data.py` writes it with `data/census.json`, and `--check` fails if it is out of date.

## Check

`bash scripts/check.sh`, then look at the page in a browser: keyboard, narrow layout, light and dark.

## Shell

Built on the Marin App Shell (`vendor/marinos/`; the version is in `marin.yml`). Do not edit it. See `docs/development.md` for updating it.
