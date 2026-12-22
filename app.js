const $ = s => document.querySelector(s), v = x => x == null ? '–' : x;
const LG = [['Premier League', 'Premier League'], ['Championship', 'Championship'], ['League One', 'League 1'], ['League Two', 'League 2']];
const MK = {pass: 'Passing yards', rush: 'Rushing yards', rec: 'Receiving yards'};
let S = {sport: 'football', tab: 'Premier League'}, D = {};
const load = async n => { try { return await (await fetch('data/' + n + '.json?' + Date.now())).json(); } catch { return null; } };
const day = d => new Date(d + 'T12:00').toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long'});
const empty = t => `<p class="empty">${t}</p>`;
const NOTE = '<p class="note">Statistical leans only, not advice. Compare each projection with your bookmaker\'s line and bet within your limits.</p>';

function mtable(g) {
  const H = g.home, A = g.away;
  if (!H || !A) return empty('Team stats not found for this fixture.');
  const row = (l, k) => `<tr><td>${l}</td><td>${v(H[k].home)}</td><td>${v(A[k].away)}</td></tr>`;
  return `<table><tr><th></th><th>${g.home_name}<br>at home</th><th>${g.away_name}<br>away</th></tr>
  ${row('Corners won', 'corners_for')}${row('Corners conceded', 'corners_against')}${row('Total corners in their games', 'corners_total')}
  <tr><td>Projected corners</td><td class="lk">${v(g.proj && g.proj.home)}</td><td class="lk">${v(g.proj && g.proj.away)}</td></tr>
  ${row('Cards (yellow + red)', 'cards_for')}${row('Total cards in their games', 'cards_total')}</table>`;
}

const pc = (a, avg) => `<td><b>${avg}</b><small>${a.join(' ')}</small></td>`;
function ptable(team, rows) {
  if (!rows || !rows.length) return '';
  return `<h3>${team}: last 5 games, average in bold</h3><table><tr><th>Player</th><th>Fouls</th><th>Fouls won</th><th>Shots</th></tr>` +
    rows.map(p => `<tr><td>${p.name}</td>${pc(p.fouls, p.avg_f)}${pc(p.won, p.avg_w)}${pc(p.shots, p.avg_s)}</tr>`).join('') + '</table>';
}

function fixtures(d, lg) {
  if (!d) return empty('Football data has not loaded yet. Run the workflow, then reload.');
  const gs = d.games.filter(g => g.league === lg);
  if (!gs.length) return empty('No fixtures in the next 7 days for this league.');
  const havePl = d.players && Object.keys(d.players).length;
  let cur = '', h = '';
  for (const g of gs) {
    if (g.date !== cur) { cur = g.date; h += `<h2>${day(cur)}</h2>`; }
    const pl = lg === 'Premier League'
      ? (havePl ? ptable(g.home_name, d.players[g.home_name]) + ptable(g.away_name, d.players[g.away_name]) : '<p class="note">Player fouls and shots are not included in the free version.</p>') : '';
    h += `<details><summary><span class="mt"><b>${g.home_name} v ${g.away_name}</b><small>${g.time || 'Time to be confirmed'}</small></span>
      <span class="st"><b>${v(g.proj && g.proj.total)}</b><small>corners</small></span><span class="st"><b>${v(g.proj && g.proj.cards)}</b><small>cards</small></span></summary>${mtable(g)}${pl}</details>`;
  }
  return h + '<p class="note">Projections blend each team\'s own average with what the opponent concedes, home or away as played.</p>';
}

const betRow = (t, s, lean, val, avg) => `<div class="bet"><span>${t}<small>${s}</small></span><span class="r"><span class="chip ${lean.toLowerCase()}">${lean} ${val}</span><small>average ${avg}</small></span></div>`;
function betsFootball(d) {
  if (!d) return empty('Football data has not loaded yet.');
  const B = d.bets;
  const sec = (t, rows) => rows && rows.length ? `<h2>${t}</h2>` + rows.map(r => betRow(r.match, `${r.league}, ${day(r.date)}`, r.lean, r.proj, r.avg)).join('') : '';
  const pp = (t, rows) => rows && rows.length ? `<h2>${t}</h2>` + rows.map(r => `<div class="bet"><span>${r.name}<small>${r.team}, ${r.match}</small></span><span class="r"><span class="big">${r.avg}</span><small>last 5: ${r.last5.join(' ')}</small></span></div>`).join('') : '';
  const out = sec('Total corners', B.corners) + sec('Total cards', B.cards) +
    pp('Premier League: most fouls committed', B.players.fouls) + pp('Premier League: most fouls won', B.players.won) + pp('Premier League: most shots', B.players.shots);
  return (out || empty('No best bets yet for this week.')) + '<p class="note">Over or Under compares each match projection with that league\'s typical match total, ranked by the size of the gap.</p>' + NOTE;
}

function ptab(title, rows) {
  if (!rows.length) return '';
  return `<h3>${title}</h3><table><tr><th>Player</th><th>Last 5</th><th>Avg</th><th>Likely</th></tr>` +
    rows.map(r => `<tr><td>${r.name}<br><small>${r.pos}</small></td><td><small>${r.last5.join(', ')}</small></td><td>${r.avg}</td><td class="lk">${r.likely}</td></tr>`).join('') + '</table>';
}
function games(d) {
  if (!d || !d.games.length) return empty('No NFL games found for this week.');
  const side = s => `<h2>${s.team}</h2><small>${s.opp} allow per game over their last 5: pass ${v(s.opp_allows.pass)}, rush ${v(s.opp_allows.rush)}, receiving ${v(s.opp_allows.rec)}. League average ${d.league_avg.pass}, ${d.league_avg.rush}, ${d.league_avg.rec}.</small>` +
    ptab('Passing yards', s.qb) + ptab('Rushing yards', s.rush) + ptab('Receiving yards', s.rec);
  return `<h2>Week ${d.week}</h2>` + d.games.map(g => `<details><summary><span class="mt"><b>${g.away.team} @ ${g.home.team}</b><small>${g.day} ${g.time}</small></span></summary>${side(g.away)}${side(g.home)}</details>`).join('') +
    '<p class="note">Likely is the player\'s last-5 average scaled by how the opponent\'s yards allowed compare with the league average.</p>';
}
function betsNfl(d) {
  if (!d) return empty('NFL data has not loaded yet.');
  const B = d.bets;
  const row = (r, lean) => `<div class="bet"><span>${r.name}<small>${r.team} vs ${r.opp}, last 5: ${r.last5.join(' ')}</small></span><span class="r"><span class="chip ${lean.toLowerCase()}">${lean} ${r.likely}</span><small>average ${r.avg}</small></span></div>`;
  const sec = (t, rows, lean) => rows.length ? `<h2>${t}</h2>` + rows.map(r => row(r, lean)).join('') : '';
  const out = ['pass', 'rush', 'rec'].map(k => sec(MK[k] + ': soft matchups', B[k], 'Over')).join('') +
    sec('Tough matchups', B.under.map(r => ({...r, name: `${r.name} (${MK[r.market].toLowerCase()})`})), 'Under');
  return (out || empty('No best bets for this week.')) + '<p class="note">Over leans are players whose opponent allows more yards than average, so their likely total beats their last-5 average. Under leans are the reverse.</p>' + NOTE;
}

function tabs() {
  const list = S.sport === 'football' ? [...LG, ['bets', 'Best bets']] : [['games', 'Games'], ['bets', 'Best bets']];
  $('#tabs').innerHTML = list.map(([k, l]) => `<button role="tab" data-k="${k}" aria-selected="${S.tab === k}">${l}</button>`).join('');
}
async function render() {
  tabs();
  for (const k of ['football', 'nfl']) $('#s-' + k).setAttribute('aria-pressed', S.sport === k);
  const key = S.sport === 'football' ? 'soccer' : 'nfl';
  if (!(key in D)) D[key] = await load(key);
  const d = D[key];
  $('#upd').textContent = d ? 'Data updated ' + d.updated : 'No data yet';
  $('#view').innerHTML = S.sport === 'football' ? (S.tab === 'bets' ? betsFootball(d) : fixtures(d, S.tab)) : (S.tab === 'bets' ? betsNfl(d) : games(d));
  window.scrollTo(0, 0);
}
$('#tabs').onclick = e => { const k = e.target.dataset.k; if (k) { S.tab = k; render(); } };
$('#s-football').onclick = () => { S = {sport: 'football', tab: 'Premier League'}; render(); };
$('#s-nfl').onclick = () => { S = {sport: 'nfl', tab: 'games'}; render(); };
render();
