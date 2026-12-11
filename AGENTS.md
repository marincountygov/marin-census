# Working on Marin Census

## Architecture

A static, zero-build MarinOS app on the Marin App Shell (`vendor/marinos/`, version in `platform.shell` in `marin.yml`). It follows `marin-digital-standards`. The primary view is `#start` in `index.html`; app code is `assets/app.js` and `assets/app.css`. `assets/gate.js` is the login and loads first.

`data/source/` is copied from `marin-data` and never edited here (`python3 ../marin-data/scripts/sync_copies.py .`); `scripts/build_data.py` turns it into `data/census.json`, the one file the page reads. The statistics come from `marin-data` (`statistics/README.md` there): schemaGov observations built from the ACS 5-year estimates. This app reads them; it does not calculate or round them. Margins of error, the source and what was left out must be shown with a value. A place with no observation shows nothing rather than a guess.

Reading an observation:
- Resolve its variable by `@id`, never by a Census code. A subset such as age 65+ is its own variable.
- A 5-year estimate has `observationPeriod` (for example `2020/2024`), not a date. Never show it as one year.
- `value` can be absent. An observation with only `minValue` is an open-ended median: show it as "250,000 or more" (`maxValue` alone, "or less"). Never show the bound as an exact number.
- `marginOfError` and its `confidenceLevel` are optional. Show them when present; do not invent them.
- A statistical area is a `Place` with `areaType`. Governed areas are jurisdictions. Do not treat a community, a Census place and a tract as the same thing.

## Tabs and tables

The tabs are Places, Reports, Data: Data is always last. Every table has a border and each cell has one, the same as Marin Budget's tables (see `.table-scroll table` in `assets/app.css`).

## The list view

Read `marin-ui/docs/components.md` ("Filter column", "Results header", "Cards") before changing it. The list is a directory of places and stays simple: the filter column has Search and Area types and nothing else. Cards are the default layout (the name, then Population); the table has a fixed set of columns, the headline measures in `data/source/topics.json` (copied from marin-data `statistics/topics.json`, which also groups the measures for the Census tab of a place in Marin Pulse; change it there). The toolbar has, in order: sort (cards only), layout, then Copy, Copy link, Download and Fullscreen (table only). Copy, Copy link and Download are in a `.doc-actions` that is a direct child of the toolbar, never inside an `.action-group`. The shell draws each card (`marinCards`) with Compare and Share, and Compare puts up to three places side by side with the headline measures. Choosing other measures belongs to Reports (the shell's `docs/reports.md`), not to the list: do not add column pickers or measure filters here. The source is on a place's page and the Data tab, not on the list. The layout and sort are kept in the address; always keep `location.hash`, because the shell's tabs use it. Do not add a control the rules do not describe.

## A place's page and the comparison

The shell draws both (`marinRecordPage`), and runs the address, the title, the h1, focus and Back; `placePage` in `assets/app.js` says what is on a place's page. It is the reference for the page of a thing in every MarinOS app (`marin-ui/docs/components.md`, "The page of a thing"): change the layout there, not here. Do not draw the list again on Back, or the card loses focus.

## Reports

The Reports tab is the only place that chooses measures; keep that out of the list. A report is made by the shell's core (`window.marinReports`), never by hand: `assets/report-model.js` (pure, tested in Node) turns sections into the report object, `assets/reports.js` is the screens and the address. A cell's raw value carries `{ value, margin }` or a one-sided bound (`min`/`max`), so the CSV keeps both, and a value the Census does not give is empty, never zero. A section has no limit on places or measures: more than 11 across (the core allows 12 columns) become several tables, the core holds 10 tables, and the page says when some are left out. A list of choices never scrolls inside the page: show it in full, or narrow it with a filter, and put a border round a group so its edges are clear. The core's HTML has inline styles for pasting into Word; the preview drops them because the page's policy forbids inline styles. Do not add inline styles or write report HTML anywhere else.

## Order

Every list of choices in a filter is A to Z by label (the filter column's area types, a section's area types and places), and a report's tables list places A to Z (`M.byName`). Do not set `"order": "data"` in `filters.json`. Area types are the one exception: they run Z to A (County, City or town, Census-designated place, Census tract), in the filter column (`"order": "data"` in `filters.json`, which is the data's order) and in a section. Measures stay in topic order, since they are not filter labels. A chart ranks its bars by value.

## Source line

The source is the dataset's name and link, nothing else: no margin-of-error or confidence-level sentence. The margin's level is in the column headings (place page) and the chart legend.

## Charts

Charts are Marin Mentions' charts: Chart.js (`vendor/chart.min.js`, the same copy, with `vendor/CHART_LICENSE.md`) on a canvas in an `.app-card` whose `<h3>` is the title, in Mentions' blue (`#0777cf`), with the page's text and grid colors, and no buttons of its own: Charts is an item of the toolbar's Copy menu (through `marinCopyRich`) and Charts (PNG) an item of its Download menu. Every copy is in Copy and every download in Download; never add a second button for the same function. Do not draw a chart another way. Before changing a chart, read how `marin-mentions/assets/app.js` does it (`renderBarChart`, `describeChart`, `chartImage`, `downloadChartPng`, `copyStatsToClipboard`) and keep to it.

`assets/chart.js`: `spec` (pure, tested in Node) picks and orders the bars and writes the sentence; `render` draws it with Chart.js (one small plugin adds the margin-of-error whisker and each bar's value, which Chart.js has no option for); `exportImage` makes the picture for Download and Copy, with the title above the chart and the card's background. The canvas has `role="img"` and an `aria-label` of the title and the sentence, and the card holds the same numbers as a visually hidden table. A chart is drawn from our own numbers, never from a saved file's data: an opened report file shows only the chart's sentence. A chart never draws a value the Census does not give or an open-ended one ("250,000 or more"); it counts them in its sentence. A chart's table is not shown in the preview but stays in Copy and Download (the report core puts a chart on a table). Chart.js does not follow forced colors, as in Mentions.

## Accessibility of the Reports sidebar

`tests/a11y_reports.py` is the test (it runs axe-core too, with a marin-app-shell checkout next to this repo). It checks what a screen reader hears is unique (a section's fields are a `fieldset` whose legend is "Section N", and repeated controls say which section: "Move up, section 2"), focus is never under another element (the Report/Reset row does not stick), targets are 24 px, a table that scrolls sideways is a focusable named region (`watchScrollBoxes` in `assets/app.js`), changes are announced after a pause in `#report-announce`, the report is a region named by its title with a "Skip to the report" link, and a removed section or a reset has Undo. Do not use `role="group"` on a div (Pico lays it out inline-flex): use a `fieldset`. In forced colors a checked checkbox shows a mark (shell 2.4.0 and later); the test fails if it does not.

## Boundaries

- Do not edit `vendor/marinos/`. Adopt a new shell with its installer and update `platform.shell`.
- After a reviewed change to `security.json`, run `python3 scripts/sync-security-meta.py --write`.
- Do not use "view" in button or link text. No breadcrumbs, intro text above the content, or explanatory notes unless asked.

## Outside code

Do not add a library, package, font, GitHub Action, container, outside script or copied code on your own. This goes for people and tools, tests included.

1. Try without it: the browser, Node or Python, the App Shell, Marin UI, or something already on `marin-digital-standards/security/approved-dependencies.json`.
2. If that does not work, stop. Fill in the request form in `marin-digital-standards/security/dependencies.md` and give it to the platform owner.
3. Add it only after the list has it, at the exact version listed.

`.github/workflows/shared-checks.yml` checks every pull request against the list. Never change that file, or hide a file from the check, to make it pass.

## Before finishing

Run `python3 scripts/build_data.py` if the data changed, then `bash scripts/check.sh --browser`, then check the page in a browser: keyboard operation, narrow layout, light and dark.

## References

`marin-data`, `marin-app-shell`, `marin-ui`, `marin-digital-standards`, `marin-os` (catalog entry): https://github.com/marincountygov
