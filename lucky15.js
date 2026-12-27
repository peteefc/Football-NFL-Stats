const l15Today = () => {
  const L = R && R.l15;
  if (!L || !L.length) return '';
  const all = L.reduce((t, s) => t * s.p_win, 1), none = L.reduce((t, s) => t * (1 - s.p_win), 1);
  return '<h2>Lucky 15</h2>' + L.map(s => `<div class="bet"><span>${s.horse}<small>${s.course} ${hhmm(s.off)}, ${s.race_name}</small></span><span class="r"><span class="big">${Math.round(s.p_win * 100)}%</span><small>to win</small></span></div>`).join('') +
    `<p class="note">Four selections from four different races, played as 15 bets: 4 singles, 6 doubles, 4 trebles and a four-fold. The chance that at least one wins is about ${Math.round((1 - none) * 100)}%, and all four about ${Math.round(all * 100)}%. Locked in for today. Many bookmakers add a bonus when some of them win, which is not counted here.</p>`;
};
const _rtL = racingToday;
racingToday = () => {
  const h = _rtL(), m = "<h2>Today's races: top three</h2>", l = l15Today();
  return h.includes(m) ? h.replace(m, l + m) : h + l;
};

const l15Row = d => {
  if (!d.l15 || !d.l15.length) return '';
  const done = d.l15.every(s => s.outcome && s.outcome !== 'unknown'), p = d.l15_points;
  const o = !done ? null : (p == null ? 'unknown' : (p > 0 ? 'won' : 'lost'));
  const wins = d.l15.filter(s => s.outcome === 'won').length;
  return `<div class="bet"><span>Lucky 15<small>${d.l15.map(s => `${s.horse} (${s.outcome || 'waiting'})`).join(', ')}</small></span><span class="r">${outcomeChip(o)}<small>${wins} of 4 won ${pts(p)}</small></span></div>`;
};
racingHistory = function () {
  if (!RH || !RH.days.length) return empty('No selections tracked yet. The first day is saved at the next 6am run.');
  const days = [...RH.days].reverse(), naps = days.map(d => d.nap).filter(Boolean), ews = days.map(d => d.ew).filter(Boolean);
  const sum = a => a.reduce((t, s) => t + (s.points || 0), 0);
  const cnt = (a, o) => a.filter(s => s.outcome === o).length;
  const nSet = naps.filter(s => s.outcome === 'won' || s.outcome === 'lost').length;
  const l15 = days.filter(d => d.l15_points != null), l15Total = l15.reduce((t, d) => t + d.l15_points, 0);
  let h = `<h2>Record</h2><div class="bet"><span>Horse of the day<small>${pts(sum(naps)) || '0.00'} points at SP, 1 point per bet</small></span><span class="r"><span class="big">${cnt(naps, 'won')} of ${nSet}</span><small>won</small></span></div>` +
    `<div class="bet"><span>Each-way bets<small>${pts(sum(ews)) || '0.00'} points at SP, 2 points per bet</small></span><span class="r"><span class="big">${cnt(ews, 'won')} won, ${cnt(ews, 'placed')} placed</span><small>${cnt(ews, 'lost')} lost</small></span></div>` +
    `<div class="bet"><span>Lucky 15<small>15 points staked a day at SP, no bonus</small></span><span class="r"><span class="big">${pts(l15Total) || '0.00'}</span><small>points over ${l15.length} days</small></span></div>`;
  for (const d of days) {
    h += `<h2>${new Date(d.date + 'T12:00').toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long'})}</h2>` + selRow('Horse of the day', d.nap) + selRow('Each-way', d.ew) + l15Row(d);
  }
  return h + '<p class="note">Points assume starting price and standard each-way terms. Check the real terms with your bookmaker.</p>';
};
