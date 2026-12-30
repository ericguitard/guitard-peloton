import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const source = fs.readFileSync('work/report-app.js', 'utf8');
const start = source.indexOf('const BADGES0 = ');
const end = source.indexOf('const W = D.w', start);
assert.ok(start >= 0 && end > start, 'Compiled catalogue matching logic is present');
const code = source.slice(start, end) + '\nresult = BADGES;';
const image = 'data:image/png;base64,iVBORw0KGgo=';
const event = { name: 'Future Event 2027', year: '2027', image, count: 999 };
const evaluate = (specialEventBadges, badges) => {
  const context = { state: { loaded: { specialEventBadges, badges } } };
  vm.runInNewContext(code, context);
  return context.result;
};

for (const count of [0, 1, 3, 0]) {
  const earned = count ? { [event.name]: { count, cat: 'Special Events' } } : {};
  const rows = evaluate([event, event], earned).filter(b => b.n === event.name);
  assert.equal(rows.length, 1, 'One catalogue card across repeated updates');
  assert.equal(rows[0].e, count, 'Peloton count alone determines earned status');
  assert.equal(rows[0].y, '2027');
  assert.equal(rows[0].src, image);
}
const alias = { ...event, name: 'Peloton’s 2026 Countdowns', year: '2026' };
const rows = evaluate([alias], { [alias.name]: { count: 1, cat: 'Special Events' } });
assert.equal(rows.filter(b => /Top 10 2026|2026 Countdowns/.test(b.n)).length, 1);
assert.equal(rows.find(b => b.n === 'Top 10 2026').e, 1);
assert.ok(!evaluate([{ ...event, image: 'https://example.test/image.svg' }], {}).some(b => b.n === event.name));
console.log('Dynamic badge discovery, artwork, year, status transitions, aliases and unsafe-image rejection passed.');
