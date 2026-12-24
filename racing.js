let R = null, RH = null;
const jget = u => fetch(u + '?' + Date.now()).then(r => r.json()).catch(() => null);
Promise.all([jget('data/racing.json'), jget('data/racing_history.json')]).then(([a, b]) => { R = a; RH = b; if (S.sport === 'racing') render(); });

const _renderR = render, _tabsR = tabs;
tabs = function () {
  if (S.sport !== 'racing') return _tabsR();
  $('#tabs').innerHTML = [['today', 'Today'], ['history', 'History']].map(([k, l]) => `<button role="tab" data-k="${k}" aria-selected="${S.tab === k}">${l}</button>`).join('');
};
render = async function () {
  if (S.sport !== 'racing') { await _renderR(); $('#s-racing').setAttribute('aria-pressed', false); return; }
  tabs();
  for (const k of ['football', 'nfl', 'racing']) $('#s-' + k).setAttribute('aria-pressed', S.sport === k);
  $('#upd').textContent = R && R.updated ? 'Data updated ' + R.updated : 'No racing data yet';
  $('#view').innerHTML = S.tab === 'history' ? racingHistory() : racingToday();
  window.scrollTo(0, 0);
};
$('#s-racing').onclick = () => { S = {sport: 'racing', tab: 'today'}; render(); };

const hhmm = iso => new Date(iso).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', timeZone: 'Europe/London'});
function selCard(title, s, ew) {
  if (!s) return '';
  const fair = s.fair != null ? `The model's fair price is about ${s.fair}/1. Only back it if the bookmaker offers more.` : '';
  const terms = ew ? `<small>${s.runners} runners, ${s.places} places at ${s.fraction} odds (check your bookmaker's terms). Place chance about ${Math.round(s.p_place * 100)}%.</small>` : '';
  return `<h2>${title}</h2><div class="bet"><span><b class="big" style="color:var(--ink)">${s.horse}</b><small>${s.course} ${hhmm(s.off)}, ${s.race_name}</small><small>Jockey ${s.jockey || 'n/a'}, trainer ${s.trainer || 'n/a'}</small></span>` +
    `<span class="r"><span class="big">${Math.round(s.p_win * 100)}%</span><small>to win</small></span></div>` +
    `<p class="note" style="margin:8px 0 0">${s.why.join(', ')}.</p>${terms ? `<p class="note" style="margin:4px 0 0">${terms}</p>` : ''}<p class="note" style="margin:4px 0 0">${fair}</p>`;
}
function racingToday() {
  if (!R) return empty('Racing data has not loaded yet. It starts after the next racing run.');
  if (R.note && !R.nap) return empty(R.note);
  let h = selCard('Horse of the day', R.nap, false) + selCard('Each-way bet', R.ew, true);
  if (!R.nap) h += empty('No selections yet today. They are made at the first run before racing starts.');
  else h += `<p class="note">${R.locked ? 'Locked: racing has started, so these will not change.' : 'These can still change until the first of the two races starts.'}</p>`;
  if (R.races && R.races.length) {
    h += '<h2>Today\'s races: top three</h2>' + R.races.map(r => `<details><summary><span class="mt"><b>${hhmm(r.off)} ${r.course}</b><small>${r.name}, ${r.runners} runners, ${r.going || ''}</small></span></summary><table><tr><th>Horse</th><th>Form</th><th>Win chance</th></tr>` +
      r.top.map(x => `<tr><td>${x.horse}</td><td>${x.form || '-'}</td><td>${Math.round(x.p_win * 100)}%</td></tr>`).join('') + '</table></details>').join('');
  }
  return h + '<p class="note">Ratings use form figures, official rating, weight carried (handicaps) and days since last run. The free data has no going or course records and no odds, so the picks are rough leans, not tips. Most horses lose, so bet within your limits.</p>';
}
const pts = p => p == null ? '' : (p > 0 ? '+' : '') + p.toFixed(2);
function outcomeChip(o) {
  const m = {won: ['Won', 'over'], placed: ['Placed', 'over'], lost: ['Lost', 'under'], void: ['Void', 'pend'], unknown: ['No result', 'pend']};
  const [l, c] = m[o] || ['Pending', 'pend'];
  return `<span class="chip ${c}">${l}</span>`;
}
function selRow(label, s) {
  if (!s) return '';
  const r = s.result ? `finished ${s.result.position || 'unplaced'}${s.result.sp ? ' at ' + s.result.sp : ''}` : 'waiting for result';
  return `<div class="bet"><span>${label}: ${s.horse}<small>${s.course} ${hhmm(s.off)}, ${r}</small></span><span class="r">${outcomeChip(s.outcome)}<small>${pts(s.points)}</small></span></div>`;
}
function racingHistory() {
  if (!RH || !RH.days.length) return empty('No selections tracked yet. The first day is saved at the next 6am run.');
  const days = [...RH.days].reverse(), naps = days.map(d => d.nap).filter(Boolean), ews = days.map(d => d.ew).filter(Boolean);
  const sum = a => a.reduce((t, s) => t + (s.points || 0), 0);
  const cnt = (a, o) => a.filter(s => s.outcome === o).length;
  const nSet = naps.filter(s => s.outcome === 'won' || s.outcome === 'lost').length;
  let h = `<h2>Record</h2><div class="bet"><span>Horse of the day<small>${pts(sum(naps)) || '0.00'} points at SP, 1 point per bet</small></span><span class="r"><span class="big">${cnt(naps, 'won')} of ${nSet}</span><small>won</small></span></div>` +
    `<div class="bet"><span>Each-way bets<small>${pts(sum(ews)) || '0.00'} points at SP, 2 points per bet</small></span><span class="r"><span class="big">${cnt(ews, 'won')} won, ${cnt(ews, 'placed')} placed</span><small>${cnt(ews, 'lost')} lost</small></span></div>`;
  for (const d of days) {
    h += `<h2>${new Date(d.date + 'T12:00').toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'long'})}</h2>` + selRow('Horse of the day', d.nap) + selRow('Each-way', d.ew);
  }
  return h + '<p class="note">Points assume starting price and standard each-way terms. Check the real terms with your bookmaker.</p>';
}
