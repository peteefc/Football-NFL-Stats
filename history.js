let H = null;
fetch('data/history.json?' + Date.now()).then(r => r.json()).then(j => { H = j; render(); }).catch(() => {});

tabs = function () {
  const list = S.sport === 'football' ? [...LG, ['bets', 'Best bets'], ['history', 'History']] : [['games', 'Games'], ['bets', 'Best bets'], ['history', 'History']];
  $('#tabs').innerHTML = list.map(([k, l]) => `<button role="tab" data-k="${k}" aria-selected="${S.tab === k}">${l}</button>`).join('');
};

const _fixturesH = fixtures, _gamesH = games;
fixtures = function (d, lg) { return lg === 'history' ? histHtml('football') : _fixturesH(d, lg); };
games = function (d) { return S.tab === 'history' ? histHtml('nfl') : _gamesH(d); };

const STAT = {
  won: ['Won', 'chip over'], lost: ['Lost', 'chip under'],
  open: ['Pending', 'chip pend'], void: ['Void', 'chip pend']
};
function legLine(l, kind) {
  const title = kind === 'football' ? l.match : l.name;
  const sub = kind === 'football' ? `${l.league}, ${day(l.date)}` : `${l.team} vs ${l.opp}, week ${l.week}`;
  const what = kind === 'football' ? l.market.replace('Total ', '') : l.market;
  const out = l.outcome ? (l.result != null ? `got ${l.result}, ${l.outcome}` : l.outcome) : 'waiting for result';
  const cls = l.outcome === 'won' ? 'lk' : l.outcome === 'lost' ? 'lost' : '';
  return `<div class="bet"><span>${title}<small>${sub}</small></span><span class="r"><b>Over ${l.line} ${what}</b><small class="${cls}">${out}</small></span></div>`;
}
function histHtml(kind) {
  if (!H) return empty('History has not loaded yet. It starts after the next data refresh.');
  const list = [...(H[kind] || [])].reverse();
  if (!list.length) return empty('No trebles tracked yet. The first one is saved at the next data refresh.');
  const settled = list.filter(e => e.status === 'won' || e.status === 'lost');
  const won = settled.filter(e => e.status === 'won').length;
  let h = `<h2>Treble record</h2><div class="bet"><span>Settled trebles<small>won out of settled</small></span><span class="r"><span class="big">${won} of ${settled.length}</span></span></div>`;
  for (const e of list) {
    const [label, cls] = STAT[e.status] || STAT.open;
    const d = new Date(e.created).toLocaleDateString('en-GB', {day: 'numeric', month: 'long'});
    h += `<h2 class="hh">Picked ${d}<span class="${cls}">${label}</span></h2>` + e.legs.map(l => legLine(l, kind)).join('') +
      `<p class="note">Past hit rates combined to about ${Math.round(e.combined * 100)}% when picked.${e.locked ? '' : ' Still open until the first game kicks off.'}</p>`;
  }
  return h + '<p class="note">A treble loses as soon as one leg loses. A leg is void if the game is called off or the player does not play, and the treble then runs on the rest.</p>';
}
const st = document.createElement('style');
st.textContent = '.hh{display:flex;justify-content:space-between;align-items:center}.chip.pend{border:1.5px solid var(--mute);color:var(--mute)}.lost{color:var(--red)}';
document.head.appendChild(st);
