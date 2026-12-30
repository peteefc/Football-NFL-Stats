LG.push(['A-League', 'A-League'], ['National League', 'National League']);
const pf = x => x == null ? '–' : Math.round(x * 100) + '%';
const _mtableG = mtable;
mtable = function (g) {
  const h = g.note ? `<p class="note">${g.note}</p>` : _mtableG(g);
  const H = g.home && g.home.goals, A = g.away && g.away.goals;
  if (!H || !A) return h;
  const row = (l, k, f) => `<tr><td>${l}</td><td>${f(H[k].home)}</td><td>${f(A[k].away)}</td></tr>`;
  const p = g.proj && g.proj.goals;
  return h + `<table><tr><th>Goals</th><th>${g.home_name}<br>at home</th><th>${g.away_name}<br>away</th></tr>` +
    row('Scored per game', 'for', v) + row('Conceded per game', 'against', v) + row('Total goals in their games', 'total', v) +
    (p ? `<tr><td>Projected goals</td><td class="lk">${v(p.home)}</td><td class="lk">${v(p.away)}</td></tr>` : '') +
    row('Over 2.5 goals', 'over25', pf) + row('Both teams scored', 'btts', pf) + '</table>';
};
tabs();
