// Run with: node tests/chart.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const F = require('../assets/format.js');
const C = require('../assets/chart.js');
const data = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'census.json'), 'utf8'));
const test = (name, fn) => { fn(); console.log(`ok  ${name}`); };
const variable = (id) => data.variables.find((v) => v.id === id);
const places = (ids) => ids.map((id) => data.places.find((p) => p.id === id));

test('bars run from the highest to the lowest, with ties by name', () => {
  const s = C.spec(F, places(['san-rafael', 'novato', 'mill-valley', 'belvedere']), variable('population-total'));
  assert.deepEqual(s.bars.map((b) => b.label), ['San Rafael', 'Novato', 'Mill Valley', 'Belvedere']);
  assert.ok(s.bars.every((b, i) => i === 0 || s.bars[i - 1].value >= b.value));
});

test('the margin of error is a whisker, and none when margins are off', () => {
  const on = C.spec(F, places(['novato']), variable('median-household-income'));
  assert.ok(on.bars[0].margin > 0);
  const off = C.spec(F, places(['novato']), variable('median-household-income'), { margins: false });
  assert.equal(off.bars[0].margin, 0);
});

test('a place with no exact value is not drawn, and the sentence says so', () => {
  const s = C.spec(F, places(['belvedere', 'novato', 'san-rafael']), variable('median-household-income')); // Belvedere is "250,000 or more"
  assert.deepEqual(s.bars.map((b) => b.label).sort(), ['Novato', 'San Rafael']);
  assert.equal(s.notDrawn, 1);
  assert.match(C.sentence(s), /1 place has no exact value and is not drawn\./);
  assert.ok(!s.bars.some((b) => b.value === 250000));
});

test('no place with a value gives a sentence and no bars, never a zero bar', () => {
  const s = C.spec(F, places(['belvedere']), variable('median-household-income'));
  assert.equal(s.bars.length, 0);
  assert.match(C.sentence(s), /no place has an exact value to draw/);
});

test('more than 30 places show the 30 highest and say so', () => {
  const s = C.spec(F, data.places.filter((p) => p.kind === 'tract'), variable('population-total'));
  assert.equal(s.bars.length, 30);
  assert.match(s.note, /Showing the 30 highest of 63\./);
});

test('the sentence is the shared chart code\'s, made from the numbers', () => {
  const s = C.spec(F, places(['san-rafael', 'novato', 'belvedere']), variable('population-total'));
  assert.equal(C.sentence(s), 'Largest: San Rafael at 60,433, of 3 shown.');
  assert.equal(s.title, 'Total population by place (people)');
  assert.ok(!('summary' in s), 'the app writes no sentence of its own');
});

test('the shared chart gets each bar\'s words and its margin of error, and no margins when they are off', () => {
  const s = C.spec(F, places(['novato', 'san-rafael']), variable('median-household-income'));
  const d = C.data(s);
  assert.equal(d.kind, 'bars');
  assert.equal(d.format, 'currency');
  assert.deepEqual(d.labels, s.bars.map((b) => b.label));
  assert.deepEqual(d.series[0].values, s.bars.map((b) => b.value));
  assert.deepEqual(d.series[0].texts, s.bars.map((b) => b.text));
  assert.deepEqual(d.series[0].margins, s.bars.map((b) => b.margin));
  assert.ok(!('summary' in d));
  const off = C.data(C.spec(F, places(['novato']), variable('median-age'), { margins: false }));
  assert.equal(off.series[0].margins, undefined);
  assert.equal(off.format, 'number');
  const shared = require('../vendor/marinos/marincharts.js');
  const made = shared.normalize(d);
  assert.deepEqual(made.series[0].values, d.series[0].values, 'the shared code takes the data as it is');
  assert.equal(shared.describe(made, 0).lines[0], `${s.bars[0].text} (± ${shared.formatValue(s.bars[0].margin, 'currency')})`);
});

test('the visible note is only what a person needs to know about places left out', () => {
  assert.equal(C.spec(F, places(['novato']), variable('population-total')).note, '');
  assert.equal(C.spec(F, places(['belvedere', 'novato']), variable('median-household-income')).note, '1 place has no exact value and is not drawn.');
});

test('columns are the other direction of the same bars', () => {
  assert.equal(C.spec(F, places(['novato']), variable('median-age'), { kind: 'columns' }).kind, 'columns');
  assert.equal(C.spec(F, places(['novato']), variable('median-age'), { kind: 'anything' }).kind, 'bars');
});

test('the title says the unit, and the line under the axis says the unit and the margin\'s level', () => {
  assert.equal(C.spec(F, places(['novato']), variable('poverty-rate')).title, 'Poverty rate by place (percent)');
  assert.equal(C.spec(F, places(['novato']), variable('median-household-income')).title, 'Median household income by place (dollars)');
  assert.equal(C.spec(F, places(['novato']), variable('median-age'), { confidence: 0.9 }).marginLabel, '90% margin of error');
  assert.equal(C.spec(F, places(['novato']), variable('median-age')).marginLabel, 'Margin of error');
  assert.equal(C.spec(F, places(['novato']), variable('median-age')).hasWhiskers, true);
  assert.equal(C.spec(F, places(['novato']), variable('median-age'), { margins: false }).hasWhiskers, false);
  assert.equal(C.data(C.spec(F, places(['novato']), variable('poverty-rate'), { confidence: 0.9 })).unit, 'Percent, ± 90% margin of error');
  assert.equal(C.data(C.spec(F, places(['novato']), variable('poverty-rate'), { margins: false })).unit, 'Percent');
});

test('the places a chart leaves out are listed, so its table can list them last', () => {
  const s = C.spec(F, places(['belvedere', 'novato']), variable('median-household-income'));
  assert.deepEqual(s.omitted, ['belvedere']);
  const many = C.spec(F, data.places.filter((p) => p.kind === 'tract'), variable('population-total'));
  assert.equal(many.omitted.length, 63 - 30);
});
