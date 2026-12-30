import './test-monthly-challenges.mjs';
import './test-annual-challenges.mjs';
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
const gif = 'data:image/gif;base64,R0lGODlh';
assert.equal(evaluate([{ ...event, image: gif }], {}).find(b => b.n === event.name).src, gif);
const localImage = 'badges/synced/' + 'a'.repeat(64) + '.gif';
assert.equal(evaluate([{ ...event, image: localImage }], {}).find(b => b.n === event.name).src, localImage);
for (const invalid of ['badges/synced/../private.png', '/badges/synced/' + 'a'.repeat(64) + '.png', localImage + '?redirect=other']) {
  assert.ok(!evaluate([{ ...event, image: invalid }], {}).some(b => b.n === event.name));
}
assert.ok(!evaluate([{ ...event, image: 'https://example.test/image.svg' }], {}).some(b => b.n === event.name));
for (const [name, year] of [['Holiday 2026', '2026'], ['Holiday 2022', '2022'], ['Turkey Burn 2018', '2018']]) {
  const changedImage = 'data:image/png;base64,' + Buffer.concat([Buffer.from('iVBORw0KGgo=', 'base64'), Buffer.from('new pixels')]).toString('base64');
  for (const updatedImage of [image, changedImage]) {
    const refreshed = evaluate([{ name, year, image: updatedImage }], { [name]: { count: 2, cat: 'Special Events' } });
    const cards = refreshed.filter(b => b.n === name && b.y === year);
    assert.equal(cards.length, 1, 'Refreshing an existing historical card never duplicates it');
    assert.equal(cards[0].src, updatedImage, 'Existing artwork is replaced across all years');
    assert.equal(cards[0].e, 2, 'Artwork changes do not alter Peloton earned counts');
  }
}
const futureEvents = ['2027', '2028', '2036', '2100'].map(year => ({ name: 'Future Event ' + year, year, image: localImage }));
const futureCatalogue = evaluate(futureEvents, { 'Future Event 2027': { count: 2, cat: 'Special Events' } });
for (const event of futureEvents) {
  assert.equal(futureCatalogue.find(b => b.n === event.name).src, localImage, 'Future-year actual image path is retained');
}
const navStart = source.indexOf('const bv = st.badgeView;');
const navEnd = source.indexOf('const groups = [];', navStart);
assert.ok(navStart >= 0 && navEnd > navStart);
const navCode = source.slice(navStart, navEnd) + '\nnav = { badgeYears, badgeYear, badgePage, badgeTotalPages, bEarned, shown };';
const navigation = (selectedYear, view = 'all') => {
  const context = { BADGES: futureCatalogue, st: { badgeYear: selectedYear, badgeView: view, badgePage: 1 } };
  vm.runInNewContext(navCode, context);
  return context.nav;
};
const existingSelection = navigation('2026');
assert.equal(existingSelection.badgeYear, '2026', 'New years never move the selected year');
for (const event of futureEvents) {
  const nav = navigation(event.year);
  assert.ok(Array.from(nav.badgeYears).includes(event.year), 'Future years are navigable without workout-year data');
  assert.equal(nav.badgeYear, event.year);
  assert.equal(nav.shown.length, 1);
}
assert.equal(navigation('2027', 'earned').bEarned, 1);
assert.equal(navigation('2027', 'missing').shown.length, 0);
assert.equal(navigation('2028', 'missing').shown.length, 1);
console.log('Dynamic badge discovery, artwork, year, status transitions, aliases and unsafe-image rejection passed.');
