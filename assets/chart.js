// A bar or column chart of one measure across places. The shared chart code (marincharts.js, from the App Shell) draws it;
// this file only says what to draw. `spec` is pure (Node tests run it): it picks the bars, orders them and notes the
// places left out. `data` turns a spec into what `marinChart` takes, with the margin of error and each bar's own words.
// `sentence` is the shared code's sentence for the chart, so the report says what the page says.
(() => {
  const MAX_BARS = 30; // the report core holds 30 labels in a chart
  const shared = () => (typeof module !== 'undefined' && module.exports ? require('../vendor/marinos/marincharts.js') : window.marinCharts);

  // What to draw. `places` are place records of data/census.json, `variable` the measure, `F` the formatter.
  // A place with no exact value (not available, or only "or more") is not drawn and is counted.
  const UNIT_WORDS = { percent: 'percent', persons: 'people', households: 'households', 'housing units': 'housing units', USD: 'dollars', years: 'years', 'persons per household': 'people per household' };

  function spec(F, places, variable, options) {
    const opts = options || {};
    const margins = opts.margins !== false;
    const all = places.map((place) => {
      const value = place.values[variable.id];
      const exact = value && value.v !== undefined;
      const margin = exact && margins && value.m !== undefined ? value.m : 0;
      return { label: place.name, value: exact ? value.v : null, margin, text: F.entry(variable, place).text, id: place.id };
    });
    const exact = all.filter((bar) => bar.value !== null).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label, 'en'));
    const bars = exact.slice(0, MAX_BARS);
    const notDrawn = all.length - exact.length;
    const unitWords = UNIT_WORDS[variable.unit] || variable.unit;
    const notes = [];
    if (exact.length > MAX_BARS) notes.push(`Showing the ${MAX_BARS} highest of ${exact.length}.`);
    if (notDrawn) notes.push(`${notDrawn} ${notDrawn === 1 ? 'place has' : 'places have'} no exact value and ${notDrawn === 1 ? 'is' : 'are'} not drawn.`);
    const level = opts.confidence ? `${Math.round(opts.confidence * 100)}% margin of error` : 'Margin of error';
    return {
      kind: opts.kind === 'columns' ? 'columns' : 'bars', variable: variable.id, name: variable.name, unit: variable.unit, unitWords,
      title: `${variable.name} by place (${unitWords})`, note: notes.join(' '),
      bars, notDrawn, margins, marginLabel: level,
      omitted: all.filter((bar) => bar.value === null).map((bar) => bar.id).concat(exact.slice(MAX_BARS).map((bar) => bar.id)).filter((id, i, list) => list.indexOf(id) === i),
      hasWhiskers: margins && bars.some((bar) => bar.margin > 0),
    };
  }

  // What `marinChart` draws: the places, the values, each value's own words ("45.2%", "$120,000") and, when margins are on,
  // the margin of error as a mark on each bar. The line under the axis says the unit and the margin's level.
  function data(chartSpec) {
    const unit = chartSpec.unitWords.charAt(0).toUpperCase() + chartSpec.unitWords.slice(1);
    const series = { name: chartSpec.name, values: chartSpec.bars.map((b) => b.value), texts: chartSpec.bars.map((b) => b.text) };
    if (chartSpec.hasWhiskers) series.margins = chartSpec.bars.map((b) => b.margin || null);
    return {
      title: chartSpec.title, kind: chartSpec.kind, axis: 'Place', format: chartSpec.unit === 'USD' ? 'currency' : 'number',
      unit: chartSpec.hasWhiskers ? `${unit}, ± ${chartSpec.marginLabel}` : unit,
      labels: chartSpec.bars.map((b) => b.label), series: [series],
    };
  }

  // The chart's sentence, made by the shared code from the numbers, then the note on places left out. Before the shared
  // code has loaded (no chart drawn yet), the note alone.
  function sentence(chartSpec) {
    const S = shared();
    const made = S && chartSpec.bars.length ? S.normalize(data(chartSpec)) : null;
    if (!chartSpec.bars.length) return [`${chartSpec.name}: no place has an exact value to draw.`, chartSpec.note].filter(Boolean).join(' ');
    return [made ? made.summary : '', chartSpec.note].filter(Boolean).join(' ');
  }

  const api = { MAX_BARS, spec, data, sentence };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else window.MarinCensusChart = api;
})();
