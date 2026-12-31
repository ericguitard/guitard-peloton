import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = fs.readFileSync('work/report-app.js', 'utf8');
const start = source.indexOf('const challengeNow = Date.now();');
const end = source.indexOf('const chips = [];', start);
assert.ok(start > 0 && end > start);
const code = source.slice(start, end) + '\nresult = { rows: challengeRows, notice: challengeNotice };';
const card = (year, month, overrides = {}) => ({ id: 'a'.repeat(32), title: `Monthly ${year}-${month}`, description: '',
  joined: true, status: 'current', completed: false, value: 0, display_value: '0', display_unit: 'reps',
  start: `${year}-${String(month).padStart(2, '0')}-01T00:00:00Z`,
  end: `${year + (month === 12 ? 1 : 0)}-${String(month % 12 + 1).padStart(2, '0')}-01T00:00:00Z`,
  tiers: [{ value: 3500, title: 'Gold', display_value: '3500', display_unit: 'reps' }], ...overrides });
const render = (cards, now) => {
  const context = { ACTIVE_CHALLENGES: cards, Date: { now: () => Date.parse(now), parse: Date.parse },
    formatMetric: value => Number(value).toLocaleString('en-CA') };
  vm.runInNewContext(code, context);
  return context.result;
};
for (const year of [2027, 2028, 2036, 2100]) for (let month = 1; month <= 12; month++) {
  const result = render([card(year, month)], `${year}-${String(month).padStart(2, '0')}-15T12:00:00Z`);
  assert.equal(result.rows.length, 1);
  assert.equal(result.rows[0].status, 'Current: 0 reps · Gold: 3,500 reps');
}
const now = '2027-01-15T00:00:00Z';
for (const overrides of [{joined: false}, {joined: 'true'}, {joined: null}, {completed: true}, {value: 3500}, {status: 'past'}]) {
  assert.equal(render([card(2027, 1, overrides)], now).rows.length, 0);
}
assert.equal(render([card(2026, 12), card(2027, 2)], now).rows.length, 0);
const refreshed = render([card(2027, 1, {value: 60, display_value: '60', tiers: [{value: 5000, title: 'Gold', display_value: '5000', display_unit: 'reps'}]})], now).rows[0];
assert.equal(refreshed.status, 'Current: 60 reps · Gold: 5,000 reps');
assert.equal(refreshed.pct, 1);
assert.equal(render([], now).rows.length, 0, 'Removed membership leaves no stale cards');
console.log('Monthly future years, membership, credited progress, actual goals and lifecycle compiled UI checks passed.');
