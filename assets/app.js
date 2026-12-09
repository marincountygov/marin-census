// Marin Census: places as cards or a table, one page for each place, and a Data tab.
// vendor/marinos/marinos.js owns the shell, the filter column and the menus. assets/format.js shows the numbers.
// Every number comes from data/census.json (built from marin-data) exactly as published; nothing is calculated here.
//
// What goes where (marin-ui "Filter column" and "Results header"):
//   filter column  Search and Area types: what narrows which places show, and nothing else
//   toolbar        sort (cards), layout (cards or table), then the shell's Copy, Download, Share and, for the table, Expand
//   address        keeps the filters (the column does), the layout and the sort
// The table has a fixed set of columns, the headline measures, and Compare has the same ones. Choosing other measures is
// for Reports; every measure is on a place's page and in the downloads. The shell draws the cards (marinCards), and a
// place's page and the comparison (marinRecordPage).
(() => {
  'use strict';

  const F = window.MarinCensusFormat;
  const $ = (id) => document.getElementById(id);
  const DATA_URL = 'data/census.json';
  const DEFAULT_KINDS = ['County', 'City or town', 'Census-designated place'];
  const DEFAULT_SORT = { key: 'population-total', dir: -1 };

  // What the Reports tab (assets/reports.js) uses from this file, once the data has loaded.
  let resolveReady;
  window.marinCensus = { ready: new Promise((resolve) => { resolveReady = resolve; }) };

  const app = {
    data: null,
    column: null,
    byId: {},
    layout: 'cards', // 'cards' or 'table'
    sort: DEFAULT_SORT, // { key, dir }
    shown: [], // the measures the table has columns for
    filtered: [],
    drawn: false, // the list on the page matches the filters, the layout and the sort
    startTitle: document.title, // the Places tab's title: the list's, a place's or the comparison's
    listActions: null, // the list's buttons: Expand is there only for the table
  };

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    children.flat().forEach((child) => { if (child !== null && child !== undefined) node.append(child); });
    return node;
  }

  const svg = (paths) => {
    const node = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    node.setAttribute('viewBox', '0 0 24 24');
    node.setAttribute('aria-hidden', 'true');
    node.innerHTML = paths;
    return node;
  };

  // ---- the address -------------------------------------------------------------------------------------------
  // The filter column keeps its own choices in the address (q, kind). This keeps the layout and the sort.

  function readAddress() {
    const params = new URLSearchParams(window.location.search);
    app.layout = params.get('view') === 'table' ? 'table' : 'cards';
    const sort = params.get('sort');
    app.sort = DEFAULT_SORT;
    if (sort) {
      const dir = sort.startsWith('-') ? -1 : 1;
      const key = sort.replace(/^-/, '');
      if (key === 'name' || key === 'kind' || app.byId[key]) app.sort = { key, dir };
    }
  }

  function writeAddress() {
    const params = new URLSearchParams(window.location.search);
    const set = (name, value) => (value === null ? params.delete(name) : params.set(name, value));
    set('view', app.layout === 'table' ? 'table' : null);
    const isDefaultSort = app.sort.key === DEFAULT_SORT.key && app.sort.dir === DEFAULT_SORT.dir;
    set('sort', isDefaultSort ? null : `${app.sort.dir < 0 ? '-' : ''}${app.sort.key}`);
    const query = params.toString();
    const next = `${window.location.pathname}${query ? `?${query}` : ''}${window.location.hash}`; // keep the hash: the shell's tabs use it
    if (next !== `${window.location.pathname}${window.location.search}${window.location.hash}`) window.history.replaceState(window.history.state, '', next);
  }

  // ---- the source line ---------------------------------------------------------------------------------------

  function sourceLine() {
    return app.data.source.label;
  }

  // ---- the buttons above a table ------------------------------------------------------------------
  // The shell's action buttons (<marin-actions>): Copy, Download, Share and, for a table, Expand. The shell says what happened.
  //   spec.formats()   { text, html, markdown } of what is on screen
  //   spec.csv() / spec.json()   the file contents of Download
  //   spec.fileName    the name of the files
  //   spec.expand      the selector of what opens at the size of the screen, or none
  //   spec.wholePage   true where the group also carries the page's Bookmark and Print
  //
  // The host is a placeholder the group replaces, or the page's own <marin-actions> written in index.html.

  const barActions = (wholePage, expand) => ['copy', 'download', 'share', ...(wholePage ? ['bookmark', 'print'] : []), ...(expand ? ['expand'] : [])];

  function actionBar(host, spec) {
    const own = host.localName === 'marin-actions';
    const group = own ? host : document.createElement('marin-actions');
    if (!own) {
      group.setAttribute('context', spec.expand ? 'table' : 'section');
      host.replaceWith(group);
    }
    const part = (name) => () => spec.formats()[name];
    return window.marinActions(group, {
      actions: barActions(spec.wholePage, spec.expand),
      copy: ['text', 'html', 'markdown'],
      download: ['csv', 'json', 'text', 'html', 'markdown'],
      fileName: spec.fileName,
      expand: spec.expand || null,
      formats: { text: part('text'), html: part('html'), markdown: part('markdown'), csv: spec.csv, json: spec.json },
    });
  }

  // ---- what Copy and Download hold ---------------------------------------------------------------------------

  const withMargin = (e) => (e.margin ? `${e.text} ${e.margin}` : e.text);

  function listRows() {
    if (app.layout === 'table') {
      return {
        head: ['Place', 'Area type', ...app.shown.map((v) => v.name)],
        rows: app.filtered.map((p) => [p.name, p.kindLabel, ...app.shown.map((v) => withMargin(F.entry(v, p)))]),
      };
    }
    const population = app.byId['population-total'];
    return { head: ['Place', 'Population'], rows: app.filtered.map((p) => [p.name, F.entry(population, p).text]) };
  }

  function placeRows(place) {
    const level = F.confidence(app.data.source.confidenceLevel);
    const rows = [];
    app.data.measures.forEach((m) => {
      const v = app.byId[m.id];
      const e = F.entry(v, place);
      const denominator = v.denominator && app.byId[v.denominator];
      rows.push([m.topic, v.name, e.text, e.margin, denominator ? `${F.entry(denominator, place).text} ${denominator.name}` : '']);
    });
    return { head: ['Topic', 'Measure', 'Estimate', `Margin of error (${level})`, 'Out of'], rows };
  }

  function datasetFacts() {
    const s = app.data.source;
    const nouns = { county: ['county', 'county'], city: ['city or town', 'cities and towns'], cdp: ['Census-designated place', 'Census-designated places'], tract: ['census tract', 'census tracts'] };
    const counts = Object.keys(app.data.kinds).map((kind) => { const n = app.data.places.filter((p) => p.kind === kind).length; return `${n} ${nouns[kind][n === 1 ? 0 : 1]}`; });
    return [
      ['Dataset', s.name],
      ['Publisher', s.publisher],
      ['Period', s.period.replace('/', '–')],
      ['Margin of error', `${F.confidence(s.confidenceLevel)} confidence level`],
      ['Geography', s.geographyVintage],
      ['Retrieved', s.retrieved],
      ['Areas', `${app.data.places.length}: ${counts.join(', ')}`],
      ['Measures', String(app.data.measures.length)],
    ];
  }

  function measureRows() {
    return app.data.measures.map((m) => {
      const v = app.byId[m.id];
      return [v.name, m.topic, v.description, v.unit, v.censusTables.join(', ')];
    });
  }
  const MEASURE_HEAD = ['Measure', 'Topic', 'Definition', 'Unit', 'Census table'];

  // ---- sorting -----------------------------------------------------------------------------------------------

  function compare(a, b) {
    const { key, dir } = app.sort;
    if (key === 'name') return dir * a.name.localeCompare(b.name, 'en', { numeric: true });
    if (key === 'kind') return dir * (Object.keys(app.data.kinds).indexOf(a.kind) - Object.keys(app.data.kinds).indexOf(b.kind));
    const x = F.entry(app.byId[key], a).sort;
    const y = F.entry(app.byId[key], b).sort;
    if (x === null || y === null) return x === y ? 0 : (x === null ? 1 : -1); // no value is last, either way
    return dir * (x - y);
  }

  // The cards' Sort group (<marin-sort>): Population and Name, each way. Its keys are the address's own sort values.
  const SORT_CHOICES = [
    { key: '-population-total', label: 'Population, high to low', icon: 'arrow-down-wide-narrow' },
    { key: 'population-total', label: 'Population, low to high', icon: 'arrow-up-narrow-wide' },
    { key: 'name', label: 'Name, A to Z', icon: 'arrow-down-a-z' },
    { key: '-name', label: 'Name, Z to A', icon: 'arrow-down-z-a' },
  ];

  const sortFromKey = (value) => ({ key: value.replace(/^-/, ''), dir: value.startsWith('-') ? -1 : 1 });

  // ---- cards -------------------------------------------------------------------------------------------------

  const placeLink = (place) => `?place=${encodeURIComponent(place.id)}`;

  function drawCards() {
    const population = app.byId['population-total'];
    $('census-cards').innerHTML = window.marinCards(app.filtered.map((place) => ({
      id: place.id,
      name: place.name,
      href: placeLink(place),
      figures: [['Population', F.entry(population, place).text]],
    })), { compare: true });
  }

  // ---- the table ---------------------------------------------------------------------------------------------

  // The table's columns are fixed: the headline measures, in the order of topics.json.
  function shownMeasures() {
    return app.data.measures.filter((m) => app.data.headlineMeasures.includes(m.id)).map((m) => app.byId[m.id]);
  }

  function columnsOfTable() {
    return [
      { key: 'name', label: 'Place' },
      { key: 'kind', label: 'Area type' },
      ...app.shown.map((v) => ({ key: v.id, label: v.name })),
    ];
  }

  function cell(variable, place) {
    const e = F.entry(variable, place);
    const node = el('td', { className: `census-cell census-cell--${e.kind}` }, el('span', { className: 'census-value', textContent: e.text }));
    if (e.margin) node.append(el('span', { className: 'census-margin', textContent: e.margin }));
    return node;
  }

  // The shell sorts by the headings (marinSortTable) and says the new order; this script draws the rows in that order. The
  // heading is drawn once, with the order it starts in; the shell keeps it from then on.
  function drawHead() {
    const table = $('census-table');
    if (table.tHead.rows.length) return;
    const now = (key) => (app.sort.key === key ? (app.sort.dir > 0 ? 'ascending' : 'descending') : 'none');
    table.tHead.innerHTML = `<tr>${columnsOfTable().map((col) => `<th scope="col" aria-sort="${now(col.key)}"><button type="button" class="sort-button" data-sort-key="${col.key.replace(/[^\w-]/g, '')}"></button></th>`).join('')}</tr>`;
    table.tHead.querySelectorAll('button').forEach((button, i) => { button.textContent = columnsOfTable()[i].label; });
    window.marinSortTable(table);
  }

  // A sort chosen with the cards' Sort group: the table's heading is drawn again with it.
  function forgetTableHead() {
    const old = $('census-table');
    if (!old.tHead.rows.length) return;
    const table = old.cloneNode(false);
    table.append(old.caption.cloneNode(true), document.createElement('thead'), document.createElement('tbody'));
    old.replaceWith(table);
    document.querySelectorAll('#census-table-scroll ~ .sort-status').forEach((line) => line.remove());
  }

  function drawRows() {
    const rows = app.filtered.map((place) => {
      const tr = el('tr');
      tr.append(el('th', { scope: 'row' }, el('a', { href: placeLink(place), textContent: place.name })), el('td', { textContent: place.kindLabel }));
      app.shown.forEach((v) => tr.append(cell(v, place)));
      return tr;
    });
    $('census-table').tBodies[0].replaceChildren(...rows);
  }

  // ---- the line above the results ----------------------------------------------------------------------------

  // The count, then only the choices that narrow it beyond how the page opens.
  function resultsLine() {
    const state = app.column.filterState;
    const kinds = (state.groups && state.groups.kind) || [];
    const all = Object.values(app.data.kinds);
    const narrowed = kinds.length && kinds.length < all.length && !(kinds.length === DEFAULT_KINDS.length && DEFAULT_KINDS.every((k) => kinds.includes(k)));
    const filters = [];
    if (narrowed) filters.push(window.marinResultsLine.values(kinds, ' or '));
    if (state.search && state.search.trim()) filters.push(`“${state.search.trim()}”`);
    return window.marinResultsLine({ count: window.marinResultsLine.count(app.filtered.length, 'place', 'places'), filters });
  }

  // ---- put it on the page ------------------------------------------------------------------------------------

  function showLayout() {
    const table = app.layout === 'table';
    $('census-cards').hidden = table;
    $('census-table-scroll').hidden = !table;
    $('sort-group').hidden = table; // the table sorts from its headings
    if (app.listActions) window.marinActions(app.listActions, { actions: barActions(true, table) });
    document.querySelectorAll('[data-layout]').forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.layout === app.layout)));
  }

  function update() {
    app.drawn = !$('census-places').hidden;
    if (!app.drawn) return; // a place's page is on show: the list is drawn when it comes back
    app.shown = shownMeasures();
    app.filtered = app.column.filter(app.data.places).slice().sort(compare);
    app.column.updateCounts(app.data.places);
    app.column.setResults(app.filtered.length, resultsLine());
    showLayout();
    if (app.layout === 'table') { drawHead(); drawRows(); } else { drawCards(); }
    writeAddress();
  }


  function setLayout(layout) {
    if (app.layout === layout) return;
    app.layout = layout;
    update();
  }

  // ---- one place ---------------------------------------------------------------------------------------------

  const placeJson = (places) => JSON.stringify({ source: app.data.source, variables: app.data.variables, places }, null, 1) + '\n';

  // A value, and under it its margin of error or what it is out of.
  const stacked = (value, small) => [el('span', { className: 'census-value', textContent: value }), small ? el('span', { className: 'census-margin', textContent: small }) : null].filter(Boolean);

  // What is on a place's page; the shell draws it. One table for each topic. The rows are the measures in the order of
  // topics.json: they are in different units (people, dollars, percent), so there is nothing to sort.
  function placePage(place) {
    const head = ['Measure', 'Estimate', `Margin of error (${F.confidence(app.data.source.confidenceLevel)})`, 'Out of'];
    const row = (m) => {
      const v = app.byId[m.id];
      const e = F.entry(v, place);
      const denominator = v.denominator && app.byId[v.denominator];
      return [v.name, stacked(e.text, e.kind === 'missing' ? e.reason : ''), e.margin, denominator ? stacked(F.entry(denominator, place).text, denominator.name) : ''];
    };
    const formats = (name) => () => { const { head: columns, rows } = placeRows(place); return F.formats(place.name, columns, rows, sourceLine())[name]; };
    return {
      name: place.name,
      sections: app.data.topics.map((topic) => ({ heading: topic.name, table: { head, rows: app.data.measures.filter((m) => m.topic === topic.name).map(row) } })),
      source: app.data.source.url ? { text: sourceLine(), href: app.data.source.url } : sourceLine(),
      fileName: `marin-census-${place.id}`,
      download: ['csv', 'json', 'text', 'html', 'markdown'],
      formats: { text: formats('text'), html: formats('html'), markdown: formats('markdown'), csv: () => F.csv(app.data, [place]), json: () => placeJson([place]) },
    };
  }

  // The shell shows the list, a place's page (?place=) or the comparison (?compare=), and says which.
  function startPages() {
    $('census-place').addEventListener('marin-record-page', (event) => {
      const onList = event.detail.id === null && !event.detail.compare.length;
      app.startTitle = onList ? 'Marin Census | Marin County' : document.title;
      setPageTitle();
      if (onList && !app.drawn) update();
    });
    // Back and Forward can land on a list with another layout or sort. This runs before the shell puts focus on the card.
    window.addEventListener('popstate', () => {
      const params = new URLSearchParams(window.location.search);
      if (params.has('place') || params.has('compare')) return;
      const before = JSON.stringify([app.layout, app.sort]);
      readAddress();
      if (JSON.stringify([app.layout, app.sort]) === before) return;
      forgetTableHead();
      app.drawn = false;
      update();
    });
    const measures = app.data.measures.filter((m) => app.data.headlineMeasures.includes(m.id)).map((m) => app.byId[m.id]);
    window.marinRecordPage({
      list: '#census-places',
      page: '#census-place',
      param: 'place',
      noun: ['place', 'places'],
      find: (id) => app.data.places.find((p) => p.id === id),
      draw: placePage,
      compare: {
        name: (place) => place.name,
        fields: [['Area type', (place) => place.kindLabel], ...measures.map((v) => [v.name, (place) => withMargin(F.entry(v, place))])],
      },
    });
  }

  // ---- the Data tab ------------------------------------------------------------------------------------------

  function drawData() {
    const facts = datasetFacts().map(([name, value]) => {
      const content = name === 'Dataset' && app.data.source.url ? el('a', { href: app.data.source.url, textContent: value }) : value;
      return [el('dt', { textContent: name }), el('dd', {}, content)];
    });
    $('dataset-facts').replaceChildren(el('dl', { className: 'details' }, facts.flat()));
    drawMeasureTable();
    // Shown once the Dataset facts above it are in, so it is not pushed down when they arrive.
    $('measures-region').hidden = false;
  }

  // The shell sorts the rows by the headings (marinSortTable), from each row's data-sort-cN.
  function drawMeasureTable() {
    const sortable = ['Topic', 'Unit', 'Census table']; // columns whose values repeat; a measure's name is its own
    const table = $('measures-table');
    table.tHead.innerHTML = `<tr>${MEASURE_HEAD.map((name, i) => (sortable.includes(name)
      ? `<th scope="col" aria-sort="none"><button type="button" class="sort-button" data-sort-key="c${i}"></button></th>`
      : '<th scope="col"></th>')).join('')}</tr>`;
    table.tHead.querySelectorAll('th').forEach((th, i) => { (th.querySelector('button') || th).textContent = MEASURE_HEAD[i]; });
    table.tBodies[0].replaceChildren(...measureRows().map((row) => {
      const tr = el('tr', {}, el('th', { scope: 'row', textContent: row[0] }), row.slice(1).map((text) => el('td', { textContent: text })));
      row.forEach((text, i) => { tr.dataset[`sortC${i}`] = text; });
      return tr;
    }));
    window.marinSortTable(table);
  }

  // ---- the tabs ----------------------------------------------------------------------------------------------
  // The shell shows the section the hash names and marks its own navigation. This marks #page-tabs the same way.

  const TAB_TITLES = { start: 'Places', reports: 'Reports', data: 'Data' };
  const currentTab = () => ({ '#data': 'data', '#reports': 'reports' }[window.location.hash] || 'start');

  // The page title names the tab (WCAG 2.4.2); a place's own page names the place.
  function setPageTitle() {
    const tab = currentTab();
    document.title = tab === 'start' ? app.startTitle : `${TAB_TITLES[tab]} | Marin Census`;
  }

  function syncPageTabs() {
    const current = currentTab();
    setPageTitle();
    document.querySelectorAll('#page-tabs a[data-tab]').forEach((link) => {
      if (link.dataset.tab === current) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }

  // ---- tables that scroll sideways ---------------------------------------------------------------------------
  // A box that scrolls must be reachable by keyboard (WCAG 2.1.1): when its table is wider than it, the box takes a tab
  // stop, a region role and the table's name. A box that does not scroll takes none, so there are no needless stops.

  function markScrollBox(box) {
    const table = box.querySelector('table');
    const caption = table && table.querySelector('caption');
    const name = ((caption && caption.textContent) || (table && table.getAttribute('aria-label')) || '').trim();
    if (name && box.scrollWidth > box.clientWidth + 1) {
      box.tabIndex = 0;
      box.setAttribute('role', 'region');
      box.setAttribute('aria-label', name);
    } else {
      box.removeAttribute('tabindex');
      box.removeAttribute('role');
      box.removeAttribute('aria-label');
    }
  }

  function watchScrollBoxes() {
    const seen = new WeakSet();
    const sizes = new ResizeObserver((entries) => entries.forEach((entry) => markScrollBox(entry.target.closest('.table-scroll') || entry.target)));
    const scan = () => document.querySelectorAll('.table-scroll').forEach((box) => {
      if (!seen.has(box)) {
        seen.add(box);
        sizes.observe(box);
        const table = box.querySelector('table');
        if (table) sizes.observe(table);
      }
      markScrollBox(box);
    });
    let queued = false;
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      window.requestAnimationFrame(() => { queued = false; scan(); });
    }).observe(document.body, { childList: true, subtree: true });
    scan();
  }

  // ---- start -------------------------------------------------------------------------------------------------

  function wireActionBars() {
    const find = (name) => document.querySelector(`[data-actions="${name}"]`);
    const listFormats = () => { const { head, rows } = listRows(); return F.formats('Marin places', head, rows, sourceLine()); };
    const places = find('places');
    app.listActions = actionBar(places, {
      fileName: 'marin-census-places',
      wholePage: true,
      expand: '#census-results-region',
      formats: listFormats,
      csv: () => F.csv(app.data, app.filtered),
      json: () => placeJson(app.filtered),
    });
    actionBar(find('dataset'), {
      fileName: 'marin-census-all-places',
      formats: () => F.formats('Dataset', ['Item', 'Value'], datasetFacts(), sourceLine()),
      csv: () => F.csv(app.data, app.data.places),
      json: () => placeJson(app.data.places),
    });
    const measures = find('measures');
    actionBar(measures, {
      fileName: 'marin-census-measures',
      expand: '#measures-region',
      formats: () => F.formats('Measures', MEASURE_HEAD, measureRows()),
      csv: () => F.rowsCsv(MEASURE_HEAD, measureRows()),
      json: () => JSON.stringify(app.data.measures.map((m) => app.byId[m.id]), null, 1) + '\n',
    });
  }

  async function start() {
    const loading = $('census-loading');
    try {
      const response = await fetch(DATA_URL);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      app.data = await response.json();
    } catch (error) {
      loading.hidden = true;
      $('census-error').hidden = false;
      return;
    }
    app.byId = Object.fromEntries(app.data.variables.map((v) => [v.id, v]));
    readAddress();
    drawData();
    wireActionBars();
    Object.assign(window.marinCensus, { data: app.data, F, el, svg, actionBar });
    resolveReady(window.marinCensus);
    watchScrollBoxes();
    syncPageTabs();
    window.addEventListener('hashchange', syncPageTabs);
    // Places is home: a link to ./ (a fresh page, like the title), so it leaves a place's page and clears the filters.
    document.querySelector('#page-tabs').addEventListener('click', (event) => {
      if (event.target.closest("a[href^='#']")) window.scrollTo({ top: 0, behavior: 'instant' });
    });

    app.column = document.querySelector('[data-filter-column]');
    await new Promise((resolve) => {
      if (app.column.filter) resolve();
      else app.column.addEventListener('marin-filter-ready', resolve, { once: true });
    });
    app.column.addEventListener('marin-filter-change', update);

    window.marinSort($('sort-group'), { choices: SORT_CHOICES, default: '-population-total' });
    $('sort-group').addEventListener('marin-sort', (event) => { app.sort = sortFromKey(event.detail.key); forgetTableHead(); update(); });
    document.querySelectorAll('[data-layout]').forEach((button) => button.addEventListener('click', () => setLayout(button.dataset.layout)));
    $('census-table-scroll').addEventListener('marin-sort', (event) => {
      app.sort = { key: event.detail.key, dir: event.detail.direction === 'ascending' ? 1 : -1 };
      update();
    });

    loading.hidden = true;
    startPages(); // shows the list, a place or the comparison, and draws the list once
  }

  document.addEventListener('DOMContentLoaded', start);
})();
