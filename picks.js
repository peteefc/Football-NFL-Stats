let P = null;
fetch('data/picks.json?' + Date.now()).then(r => r.json()).then(j => { P = j; render(); }).catch(() => {});
const pct = r => Math.round(r * 100) + '%';
const _fixtures = fixtures, _betsFootball = betsFootball, _betsNfl = betsNfl;
const PNOTE = '<p class="note">Hit rates come from past games, not from bookmaker odds, and are no guarantee. Check your bookmaker\'s line and price before betting.</p>';

fixtures = function (d, lg) {
  if (d && P && P.football && !d._merged) {
    d.games = d.games.concat(P.football.extra_games || []).sort((a, b) => (a.date + (a.time || '99')).localeCompare(b.date + (b.time || '99')));
    d._merged = true;
  }
  return _fixtures(d, lg);
};

const legFb = s => `<div class="bet"><span>${s.match}<small>${s.league}, ${day(s.date)} ${s.time || ''}</small></span><span class="r"><span class="chip ${s.dir.toLowerCase()}">${s.dir} ${s.line} ${s.market.replace('Total ', '')}</span><small>hit in ${pct(s.rate)} of recent games</small></span></div>`;
const legNfl = r => `<div class="bet"><span>${r.name}<small>${r.team} vs ${r.opp}, last 5: ${r.last5.join(' ')}</small></span><span class="r"><span class="chip over">Over ${r.line} ${r.market}</span><small>beat it in ${r.hits} of ${r.n}, likely ${r.likely}</small></span></div>`;
const accaHtml = (a, leg) => !a ? '' : `<h2>Bet of the week: ${a.legs.length === 3 ? 'treble' : 'double'}</h2>` + a.legs.map(leg).join('') +
  `<p class="note">The most consistent picks, one per game. Their past hit rates combine to roughly ${pct(a.combined)}, a rough guide only.</p>`;

betsFootball = function (d) {
  if (!d || !P || !P.football) return _betsFootball(d);
  const F = P.football;
  const h = accaHtml(F.acca, legFb) + (F.singles.length ? '<h2>Best single bets</h2>' + F.singles.map(legFb).join('') +
    '<p class="note">Each pick is a line that both teams have beaten (or stayed under) in at least 70% of their recent home or away games.</p>' : '');
  return (h || empty('No strong picks this week.')) + PNOTE + NOTE;
};

betsNfl = function (d) {
  if (!d || !P || !P.nfl) return _betsNfl(d);
  const N = P.nfl;
  const h = accaHtml(N.acca, legNfl) + (N.singles.length ? `<h2>Week ${N.week}: best single bets</h2>` + N.singles.map(legNfl).join('') +
    '<p class="note">Each pick is a yardage line the player beat in at least 4 of his last 5 games and that sits below his likely total against this opponent.</p>' : '');
  return (h || empty('No strong picks this week.')) + PNOTE + NOTE;
};
