// Render Peloton-credited Annual totals independently of workout/date filters.
export function buildAnnual(records, legacyProgress, workoutTotals, selectedYear, now = Date.now()) {
  const numeric = (n) => typeof n === 'number' && Number.isFinite(n) && n >= 0;
  const format = (n) => n.toLocaleString('en-CA', { maximumFractionDigits: 0 });
  const valid = Object.values(records || {}).filter((r) => r && r.joined === true && /^[2-9][0-9]{3}$/.test(String(r.year)) &&
    /^[0-9a-f]{32}$/.test(r.id) && numeric(r.value) && numeric(r.goal) && r.goal > 0 &&
    Number.isFinite(Date.parse(r.start)) && Date.parse(r.end) > Date.parse(r.start));
  const byYear = new Map(valid.map((r) => [String(r.year), r]));
  const calendarYear = String(new Date(now).getFullYear());
  const started = valid.filter((r) => Date.parse(r.start) <= now).sort((a, b) => Number(b.year) - Number(a.year));
  const year = String(selectedYear || (byYear.has(calendarYear) ? calendarYear : started[0]?.year || valid[0]?.year || calendarYear));
  const make = (y) => {
    const r = byYear.get(String(y));
    const fallback = numeric(legacyProgress?.[y]) ? legacyProgress[y] : workoutTotals[y] || 0;
    const value = r ? r.value : fallback;
    const goal = r?.goal;
    const reached = !!r && value >= goal;
    const start = r ? Date.parse(r.start) : now;
    const end = r ? Date.parse(r.end) : now;
    const elapsed = Math.max(0, Math.min(1, (now - start) / (end - start || 1)));
    const left = Math.max(0, (end - now) / 86400000);
    const gap = r ? value - goal * elapsed : 0;
    const mark = !r ? 'Workout history' : reached ? 'Earned' : now < start ? 'Upcoming' : now >= end ? 'Missed' : 'In progress';
    return { y: String(y), year: String(y), title: r?.title || 'The Annual ' + y,
      mins: format(value), goal: r ? format(goal) : '—', goalKnown: !!r,
      goalLabel: r ? format(goal) + ' minutes' : 'Goal unavailable',
      badge: r ? (goal % 1000 === 0 ? format(goal / 1000) + 'K' : format(goal)) : '—',
      description: r ? 'Joined Annual challenge · Goal and progress from Peloton' : 'Update to load your joined Annual challenge from Peloton',
      pct: r ? Math.min(100, Math.round(100 * value / goal)) : 0,
      pctTxt: r ? format(Math.round(100 * value / goal)) + '%' : '—',
      pacePct: Math.round(100 * elapsed),
      paceTxt: !r ? 'Peloton goal unavailable' : reached ? 'Goal reached' : now < start ? 'Starts ' + new Date(start).toLocaleDateString('en-CA') : now >= end ? 'Year finished' : format(Math.abs(gap)) + ' min ' + (gap >= 0 ? 'ahead of pace' : 'behind pace'),
      needTxt: !r || reached || now < start || now >= end ? '' : 'Need ' + format(Math.ceil(Math.max(0, goal - value) / left)) + ' min/day for the rest of ' + y,
      paceStyle: 'color: ' + (reached || gap >= 0 ? '#147D46' : '#DF1C2F'),
      mark, style: reached ? 'color: #9A6200; font-weight: 700' : 'color: #5B6069' };
  };
  const years = [...new Set([...Object.keys(workoutTotals), ...byYear.keys()])].sort((a, b) => Number(a) - Number(b));
  return { annual: make(year), annualYears: years.map(make), years: [...byYear.keys()] };
}
