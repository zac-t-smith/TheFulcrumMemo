'use strict';
/* Distress Radar v2 mockup: plain JS, no build step. Data files come from build_data.py. */

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const V = { real_distress: 'Real distress', lme_or_restructuring_move: 'Restructuring move', watch: 'Watch', unclear: 'Unclear', likely_false_alarm: 'Likely false alarm' };
const TAG = { going_concern: 'Going concern', covenant_breach_or_waiver: 'Covenant breach or waiver', amend_and_extend: 'Amend and extend', sponsor_new_money: 'Sponsor new money', dip_or_chapter11: 'DIP or chapter 11', distressed_exchange: 'Distressed exchange', forbearance: 'Forbearance', rsa: 'RSA', asset_sale_for_liquidity: 'Asset sale for cash', missed_coupon: 'Missed coupon', non_pro_rata_exchange: 'Non-pro-rata exchange', uptier_priming: 'Uptier or priming', cro_appointment: 'CRO appointed', pari_plus: 'Pari plus', drop_down: 'Drop-down', double_dip: 'Double dip' };
const SIG = { going_concern: 'Going concern language', '8k_credit_amendment': 'Credit amendment', '8k_3.01': 'Listing notice (3.01)', '8k_forbearance': 'Forbearance', nt_10q: 'Late 10-Q', nt_10k: 'Late 10-K', '8k_consent_solicitation': 'Consent solicitation', '8k_4.02': 'Restatement (4.02)', '8k_2.04': 'Default or acceleration (2.04)', '8k_1.03': 'Bankruptcy (1.03)', '8k_supplemental_indenture': 'Supplemental indenture', '8k_2.06': 'Impairment (2.06)', '8k_rsa': 'RSA', '8k_missed_payment': 'Missed payment', '8k_cro': 'CRO mention', '8k_restructuring_advisor': 'Restructuring adviser', t3: 'T-3 indenture', '8k_unrestricted_sub': 'Unrestricted subsidiary' };
const FLAG = { early_stage_going_concern: 'Going concern, little debt', spac_or_shell: 'SPAC or shell', exhibit_only_mention: 'Phrase only in an exhibit', routine_amendment: 'Routine amendment', going_concern_negated: 'Doubt was alleviated', fund_or_bdc: 'Fund or BDC', bid_price_only: 'Bid price only', acquired_delisting: 'Delisted after a merger', abs_vehicle: 'ABS vehicle', voluntary_listing_transfer: 'Chose to move exchange', regained_compliance: 'Regained compliance', impairment_only: 'Impairment only', existing_case_update: 'Update to an existing case', etf: 'ETF', holder_count_only: 'Holder count only', disputed_default: 'Default is disputed' };
const LV = [
  ['No live signal', 'Every scored filing in 90 days read as a likely false alarm, or there was none.', '#C9C2B4'],
  ['Watch', 'On the ratio watchlist, or a watch or unclear verdict in the last 90 days.', '#E3BDB3'],
  ['Elevated', 'One strong source: a distress verdict, a “Distressed” ratio flag, or a cluster of 8 or more.', '#D98484'],
  ['Acute', 'A distress verdict confirmed by the ratio watchlist or a cluster of 5 or more.', '#C8102E'],
  ['Restructuring', 'An exchange, forbearance, RSA or other restructuring move in the last 90 days.', '#8A1818'],
  ['In court', 'An Item 1.03 bankruptcy 8-K in the last 12 months. It can cover a subsidiary only.', '#141414']];
const day = d => { const [y, m, n] = d.split('-').map(Number); return new Date(y, m - 1, n); };
const fd = (d, yr) => d ? day(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', ...(yr ? { year: 'numeric' } : {}) }) : '';
const back = (d, n) => { const x = day(d); x.setDate(x.getDate() - n); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}`; };
const usd = m => esc(money(m));
const money = m => m == null ? 'Not found' : m >= 1000 ? `$${(m / 1000).toFixed(1)}bn` : m >= 1 ? `$${Math.round(m)}m` : '<$1m';
// Coverage past 20x negative says one thing: EBIT is deeply negative against a small interest bill.
const cov = v => v == null ? 'n/a' : v < -20 ? 'below −20×' : v > 50 ? 'above 50×' : `${v.toFixed(1).replace('-', '−')}×`;
const zed = v => v == null ? 'n/a' : v < -20 ? 'below −20' : v.toFixed(2).replace('-', '−');
const lev = v => v == null ? 'n/a' : v >= 999 ? 'EBITDA ≤ 0' : `${v.toFixed(1)}×`;
const run = v => v == null ? 'No cash burn' : v > 60 ? '60+ months' : `${Math.round(v)} months`;
const verdict = v => `<span class="v ${v}">${V[v]}</span>`;
const pips = (n, big) => `<span class="pips p${n}${big ? ' big' : ''}" aria-hidden="true">${[1, 2, 3, 4, 5].map(i => `<i class="${i <= n ? 'on' : ''}"></i>`).join('')}</span>`;
const level = n => `<span class="lv">${pips(n)}${LV[n][0]}</span>`;
const tags = (a, max = 9) => a.length ? `<span class="tags">${a.slice(0, max).map(t => `<span class="tag">${esc(TAG[t] || t)}</span>`).join('')}</span>` : '';
const co = c => `<a href="#company-${c.c}">${esc(c.n)}</a>${c.tk ? ` <span class="muted small">${esc(c.tk)}</span>` : ''}`;
const known = (c, min) => c.debt != null && c.debt >= min;

let M, C, F, byC, own;
const shards = {};
const text = async cik => (shards[cik % 32] ??= fetch(`data/text-${String(cik % 32).padStart(2, '0')}.json`).then(r => r.json()));
const main = $('#main');

/* ------------------------------------------------------------------ today */
const today = { span: 'day', min: 25, all: false };
function pageToday() {
  const since = today.span === 'day' ? M.newest : back(M.newest, 6);
  const hot = F.filter(f => f.d >= since && f.h).map(f => ({ f, c: byC[f.c] }));
  const show = hot.filter(x => today.all || known(x.c, today.min)).sort((a, b) => b.f.d.localeCompare(a.f.d) || (b.c.debt || 0) - (a.c.debt || 0));
  const rest = hot.length - show.length, read = F.filter(f => f.d >= since).length;
  const pre = C.filter(c => c.lv < 5 && c.st > 0 && known(c, today.min)).sort((a, b) => b.st - a.st || b.debt - a.debt).slice(0, 12);
  const n = l => C.filter(c => c.lv === l).length, b = M.radar.backtest, r = M.radar.liveRecord;
  const warned = M.lead.filter(l => l.lead > 0), leads = warned.map(l => l.lead).sort((x, y) => x - y);
  main.innerHTML = `
  <h1>Distress Radar</h1>
  <p class="serif" style="margin-top:8px">What US companies told the SEC about running out of room. Filings through ${fd(M.newest, 1)}; ratios as of ${fd(M.radar.asOf, 1)}.</p>
  <section style="margin-top:28px"><div class="head"><div><h2>${today.span === 'day' ? `New on ${fd(M.newest)}` : 'New in the last five business days'}</h2>
    <p>${hot.length} of ${read} filings read as real distress or a restructuring move.</p></div>
    <div class="tools" style="margin:0"><div class="seg" role="group" aria-label="Period"><button data-span="day" aria-pressed="${today.span === 'day'}">Latest day</button><button data-span="week" aria-pressed="${today.span !== 'day'}">Five days</button></div>
    <div class="seg" role="group" aria-label="Minimum debt">${[[25, '$25m+'], [250, '$250m+']].map(([m, l]) => `<button data-min="${m}" aria-pressed="${today.min === m}">${l}</button>`).join('')}</div></div></div>
  <div class="new">${show.map(({ f, c }) => `<article class="item"><div><h3><a href="#company-${c.c}">${esc(c.n)}</a></h3><div style="margin-top:6px">${level(c.lv)}</div></div>
    <div class="m"><p>${esc(f.h)}</p><div class="tags" style="align-items:center;gap:6px 12px">${verdict(f.v)}${tags(f.g)}</div></div>
    <div class="r"><b>${usd(c.debt)}</b><small class="muted">debt, ${f.f}, ${fd(f.d)}</small></div></article>`).join('') || '<p style="padding:20px 0">No filing meets this debt cut. Lower it, or widen the period.</p>'}</div>
  ${rest > 0 ? `<button class="link" id="rest">Show ${rest} more: under $${today.min}m of debt, or no debt figure found</button>` : today.all ? `<button class="link" id="rest">Show only $${today.min}m+</button>` : ''}</section>

  <section><div class="head"><div><h2>Where ${C.length.toLocaleString()} companies stand</h2><p>Every company with a scored filing since ${fd(M.oldest)} or a place on the ratio watchlist. Pick a level to see the names.</p></div></div>
  <div class="ladder">${LV.map((l, i) => `<a href="#explore?g=c&lv=${i}" style="--k:${l[2]}"><b class="num">${n(i).toLocaleString()}</b><span>${l[0]}</span><small>${l[1]}</small></a>`).reverse().join('')}</div></section>

  <section><div class="head"><div><h2>Pre-filing radar</h2><p>Strongest filing clusters among companies with $${today.min}m+ of debt and no bankruptcy 8-K. Colour is the most serious verdict in 90 days, because a cluster can also be an accounting problem.</p></div><a class="small" href="#explore?p=cluster">See all clusters</a></div>
  <table class="cards short"><thead><tr><th>Company</th><th style="width:210px">Cluster strength</th><th>Signals</th><th>Level</th><th class="n">Debt</th></tr></thead><tbody>${pre.map(c => `<tr><td>${co(c)}<div class="muted small">${esc(c.ind)}</div></td>
    <td class="w"><div class="meter ${c.worst || ''}"><i style="width:${c.st / 15 * 70}%"></i><b class="num">${c.st.toFixed(1)}</b></div><span class="small muted">${c.worst ? V[c.worst] : 'No filing in 90 days'}</span></td>
    <td class="w small">${c.types.map(t => SIG[t] || t).join(', ')}</td><td>${level(c.lv)}</td><td class="n">${usd(c.debt)}</td></tr>`).join('')}</tbody></table></section>

  <section><div class="head"><div><h2>Does it work?</h2><p>The ratio score is backtested. The filing verdicts are not yet, and can’t be scored on past filings without hindsight. <a href="#method">How we test it</a></p></div></div>
  <div class="proof"><div><b>${b.lift_12m.toFixed(1)}×</b><p>as likely as average to file within 12 months, for companies in the top tenth (2017–2026)</p></div>
  <div><b>${b.auc_12m.toFixed(2)}</b><p>AUC at 12 months, where 0.50 is a coin flip</p></div>
  <div><b>${r.flaggedBefore} of ${r.inUniverse}</b><p>scored companies that filed in the last year were on the list first. ${r.filings12m - r.inUniverse} other filers were never scored.</p></div>
  <div><b>${warned.length} of ${M.lead.length}</b><p>new petitions since ${fd(M.oldest)} had an earlier filing signal, a median of ${leads[leads.length >> 1]} days before</p></div></div></section>`;
  main.onclick = e => {
    const t = e.target.closest('button'); if (!t) return;
    if (t.dataset.span) today.span = t.dataset.span; else if (t.dataset.min) today.min = +t.dataset.min; else if (t.id === 'rest') today.all = !today.all; else return;
    pageToday();
  };
}

/* ---------------------------------------------------------------- company */
async function pageCompany(cik) {
  const c = byC[cik];
  if (!c) { main.innerHTML = '<h1>No such company</h1><p class="serif">Nothing we have scored matches this address. Search for a name or ticker above.</p>'; return; }
  const T = await text(cik), fs = own[cik] || [], x = c.ratio, jeld = cik === '1674335' ? await fetch('data/jeld_ratios.json').then(r => r.json()) : null;
  if (location.hash !== `#company-${cik}`) return;
  const recent = fs.filter(f => f.d >= M.cutoff), live = recent.filter(f => f.v !== 'likely_false_alarm');
  const stale = x && x.lastFiled < back(M.radar.asOf, 100);
  const peers = C.filter(p => p.ind === c.ind && p.c !== cik && p.lv > 0).sort((a, b) => (b.ratio ? 1 : 0) - (a.ratio ? 1 : 0) || b.lv - a.lv || (b.debt || 0) - (a.debt || 0)).slice(0, 7);
  const next = live.slice(0, 3), clash = c.debtSrc === 'feed' && c.debtR && (c.debtR / c.debt > 2 || c.debtR / c.debt < .5);
  main.innerHTML = `
  <div class="crumb"><a href="#today">Distress Radar</a> / <a href="#explore?g=c&ind=${encodeURIComponent(c.ind)}">${esc(c.ind)}</a></div>
  <h1>${esc(c.n)}</h1>
  <p class="muted" style="margin-top:8px">${[c.tk && `<b style="color:var(--ink)">${esc(c.tk)}</b>`, c.tko.length && `also ${esc(c.tko.join(', '))}`, c.tkw.length && `warrants ${esc(c.tkw.join(', '))}`, x && esc(c.sic), `<a href="https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&type=&dateb=&owner=include&count=40" target="_blank" rel="noopener">CIK ${cik} on EDGAR</a>`].filter(Boolean).join(', ')}</p>
  ${stale ? `<div class="note"><b>Old numbers.</b> The latest XBRL filing behind these ratios is dated ${fd(x.lastFiled, 1)}. A newer 10-Q is late or not yet tagged.</div>` : ''}
  <div class="card"><div>${pips(c.lv, 1)}<div class="lvname">${LV[c.lv][0]}</div><p>${esc(c.why.replace(/\d{4}-\d\d-\d\d/, d => fd(d, 1)).replace(/1x/, '1×'))}.</p>
    <details style="margin-top:10px"><summary>How the level is set</summary><p class="small muted">The first rule that fits, from the top. The levels say how far along a company is. They are not default odds and not a credit rating.</p>
    <ol class="steps">${LV.map((l, i) => `<li class="${i === c.lv ? 'on' : ''}">${pips(i)}<b>${l[0]}</b><p class="small">${l[1]}</p></li>`).reverse().join('')}</ol></details></div>
  <dl style="margin:0">
    <div class="inp"><dt>Ratio rank</dt><dd>${x ? `<div class="track"><u></u><i style="left:calc(${x.pctl * 100}% - 2px)"></i></div>Riskier than ${Math.floor(x.pctl * 100)}% of ${M.radar.scored.toLocaleString()} scored companies${x.tier ? `. Flag: <b>${x.tier}</b>` : ''}${x.new ? '. New to the list this quarter' : ''}` : '<span class="muted">Not on the published watchlist. Either it isn’t scored (under $250m of debt, a bank or REIT, a missing figure) or it is outside the top tenth. The data file doesn’t say which.</span>'}</dd></div>
    <div class="inp"><dt>Filing cluster</dt><dd>${c.st ? `<b>${c.st.toFixed(1)}</b>, from ${c.sig} signals between ${fd(c.ws)} and ${fd(c.we)}` : 'No cluster: fewer than two signals in 90 days'}</dd></div>
    <div class="inp"><dt>Latest verdict</dt><dd>${c.lastv ? `${verdict(c.lastv)} on ${fd(c.last)}${c.worst && c.worst !== c.lastv ? `<br><span class="muted">Most serious in 90 days:</span> ${verdict(c.worst)}` : ''}` : 'No scored filing'}</dd></div>
    <div class="inp"><dt>Active tactics</dt><dd>${tags(c.tags) || 'None in the last 90 days'}</dd></div>
    <div class="inp"><dt>Funded debt</dt><dd><b>${usd(c.debt)}</b>${clash ? `. <span style="color:var(--deep)">Sources disagree: the ratio file has ${usd(c.debtR)}</span>` : jeld ? '. <span style="color:var(--deep)">Sources disagree: the 10-Q for Sep 26 shows $1.3bn</span>' : ''}</dd></div>
    <div class="inp"><dt>Second review</dt><dd class="muted">Not run yet. Phase E adds a second model’s verdict here, whether the two agreed, and who settled it.</dd></div>
  </dl></div>

  ${next.length ? `<section><div class="head"><h2>What to check next</h2></div><ol class="next">${next.map(f => `<li><p>${esc(T[f.a].next)}</p><span class="small muted">From the ${f.f} of ${fd(f.d)}</span></li>`).join('')}</ol></section>` : ''}

  <section id="ratios"><div class="head"><div><h2>Ratios by quarter</h2>${jeld ? '<p>The Radar scores the last full fiscal year. Trailing four quarters moves sooner, both down and back up.</p>' : ''}</div></div>
  ${jeld ? `<div class="key"><span><i></i>Trailing four quarters</span><span class="g"><i></i>As the Radar scores it</span></div><div class="grid4" id="charts"></div>
    <div class="note"><b>The live score is reading old earnings.</b> The Radar shows JELD-WEN’s EBIT / interest at −6.2×. That is fiscal 2025, which took large losses in the first and third quarters. The four quarters to September 2026 come to −0.9×.</div>
    <p class="small muted" style="margin-top:12px">Rebuilt for this mockup from JELD-WEN’s SEC XBRL facts. Our copy lacked four of the Q3 2026 figures, so the last two charts stop at Q2.</p><details><summary>See the numbers</summary><div class="scroll"><table class="num"><thead><tr><th>Quarter</th><th class="n">Z″ scored</th><th class="n">Z″ trailing</th><th class="n">Coverage scored</th><th class="n">Coverage trailing</th><th class="n">Leverage trailing</th><th class="n">Runway trailing</th></tr></thead><tbody>${jeld.map(q => `<tr><td>${qn(q.q)}</td><td class="n">${zed(q.radar.z)}</td><td class="n">${zed(q.ltm.z)}</td><td class="n">${cov(q.radar.cov)}</td><td class="n">${cov(q.ltm.cov)}</td><td class="n">${lev(q.ltm.lev)}</td><td class="n">${q.ltm.run == null ? 'n/a' : run(q.ltm.run === 99 ? null : q.ltm.run)}</td></tr>`).join('')}</tbody></table></div></details>`
    : x ? `<div class="scroll"><table><thead><tr><th>Altman Z″</th><th>EBIT / interest</th><th>Net debt / EBITDA</th><th>Cash runway</th></tr></thead><tbody class="num"><tr><td>${zed(x.altman)}</td><td>${cov(x.coverage)}</td><td>${lev(x.netLeverage)}</td><td>${run(x.runwayMonths)}</td></tr></tbody></table></div><p class="stub" style="margin-top:14px">Only today’s reading is published. The pipeline already computes past quarters, but doesn’t save them for the site. <a href="#company-1674335">JELD-WEN shows the finished charts</a>.</p>`
    : '<p class="stub">No published ratios for this company.</p>'}</section>

  <section><div class="head"><h2>Filing timeline</h2>${fs.length ? `<span class="muted small">${fs.length} scored filing${fs.length > 1 ? 's' : ''} since ${fd(M.oldest)}</span>` : ''}</div>
  ${fs.length ? fs.slice(0, 3).map(f => event(f, T[f.a])).join('') + (fs.length > 3 ? `<details class="older"><summary>Show ${fs.length - 3} older filing${fs.length > 4 ? 's' : ''}</summary>${fs.slice(3).map(f => event(f, T[f.a])).join('')}</details>` : '') : `<p class="stub">No distress signal in any filing since ${fd(M.oldest, 1)}. This company is here for its ratios alone.</p>`}</section>

  <section><div class="head"><h2>Debt and maturities</h2></div>${jeld ? `<div class="two"><div><p class="muted" style="margin-bottom:14px">Principal due by year, $m, from the 10-K for Dec 31, 2025</p><div class="mat">${[['2026', 24.1], ['2027', 417.2], ['2028', 376.9], ['2029', 6.1], ['2030', 3.7]].map(([y, v]) => `<span class="num">${y}</span><div class="meter" style="--c:var(--navy)"><i style="width:${Math.max(.5, v / 417.2 * 82)}%"></i><b class="num">${Math.round(v)}</b></div>`).join('')}<span>Later</span><span class="muted small">Not tagged in XBRL</span></div></div>
    <div><div class="note" style="margin-top:0"><b>This schedule is out of date.</b> The Nov 23 exchange moved most of the 2027 notes and part of the 2028 term loans to 2031. The next 10-K will show the new wall.</div>
    <p class="stub" style="margin-top:14px">Not available from XBRL here: coupons, liens and seniority, covenant levels, bond prices.</p></div></div>`
    : `<p>${c.debt != null ? `Funded debt of <b>${usd(c.debt)}</b> from ${c.debtSrc === 'feed' ? 'the latest quarter-end balance sheets' : 'the ratio file'}.` : 'No debt figure found in XBRL. That is a gap in the tags, not proof of no debt.'} ${x ? x.maturities24mM != null ? `<b>${usd(x.maturities24mM)}</b> falls due within 24 months.` : 'Maturities aren’t tagged.' : ''}</p>${clash ? `<div class="note">Two of our own files disagree by more than double: ${usd(c.debt)} against ${usd(c.debtR)}. Check the balance sheet before using either.</div>` : ''}<p class="stub" style="margin-top:14px">Not available from XBRL here: year-by-year maturities, coupons, liens and seniority, covenant levels.</p>`}</section>

  <section><div class="head"><div><h2>Peers in ${esc(c.ind.toLowerCase())}</h2><p>Names with a live signal. Ratios are published only for the riskiest tenth, so a blank is not a clean bill of health.</p></div><a class="small" href="#explore?g=c&ind=${encodeURIComponent(c.ind)}">All in this industry</a></div>
  <table class="cards"><thead><tr><th>Company</th><th>Level</th><th class="n">Altman Z″</th><th class="n">EBIT / interest</th><th class="n">Runway</th><th class="n">Cluster</th><th class="n">Debt</th></tr></thead><tbody>${[c, ...peers].map((p, i) => `<tr${i ? '' : ' style="background:#FBEDEA"'}><td>${i ? co(p) : `<b>${esc(p.n)}</b>`}</td><td>${level(p.lv)}</td>${p.ratio ? `<td class="n" data-l="Z″">${zed(p.ratio.altman)}</td><td class="n" data-l="EBIT / interest">${cov(p.ratio.coverage)}</td><td class="n" data-l="Runway">${run(p.ratio.runwayMonths)}</td>` : '<td class="n"></td><td class="n"></td><td class="n"></td>'}<td class="n" data-l="Cluster">${p.st ? p.st.toFixed(1) : '0'}</td><td class="n" data-l="Debt">${usd(p.debt)}</td></tr>`).join('')}</tbody></table></section>`;
  main.onclick = null;
  if (jeld) drawCharts(jeld);
}
const qn = q => `Q${q[5]} ${q.slice(0, 4)}`;
function event(f, t) {
  return `<article class="ev ${f.v}"><time>${fd(f.d)}</time><span class="dot"></span><div class="body"><div class="top">${verdict(f.v)}<span class="small muted">${f.f}, ${f.k} confidence</span></div>${tags(f.g)}
  <div class="pair"><p>${esc(t.reason)}</p><blockquote>“${esc(t.quote)}”<cite>${esc(t.src)}${t.ok ? ', quote matched to the filing' : ', quote not matched to the filing'}</cite></blockquote></div>
  ${f.r.length ? `<p class="small muted">Caution flags: ${f.r.map(r => FLAG[r] || r).join(', ')}</p>` : ''}<details><summary>What to check, and why these tags</summary><p>${esc(t.next)}</p>${t.tactics.length ? `<ul style="margin:8px 0;padding-left:18px">${t.tactics.map(k => `<li class="small">${esc(k.w)}</li>`).join('')}</ul>` : ''}</details>
  <p class="small"><a href="${esc(t.url)}" target="_blank" rel="noopener">Open on EDGAR</a><span class="muted" style="margin-left:16px">Second review: not run yet</span></p></div></article>`;
}
function drawCharts(rows) {
  const box = $('#charts'), last = rows.length - 1;
  const defs = [
    { k: 'z', t: 'Altman Z″', lo: -2, hi: 3, ticks: [-2, 0, 2], ref: [1.1, 'Distress below 1.1'], f: zed },
    { k: 'cov', t: 'EBIT / interest', lo: -8, hi: 4, ticks: [-8, -4, 0, 4], ref: [1, 'Interest covered at 1×'], f: cov },
    { k: 'lev', t: 'Net debt / EBITDA, to Q2 2026', lo: 0, hi: 20, ticks: [0, 5, 10, 15], cap: 'EBITDA ≤ 0', f: lev },
    { k: 'run', t: 'Cash runway in months, to Q2 2026', lo: 0, hi: 40, ticks: [0, 12, 24, 36], cap: 'No burn', ref: [12, '12 months'], f: v => v === 99 ? 'No cash burn' : run(v) }];
  box.innerHTML = defs.map((d, i) => `<div class="chart"><h3>${d.t}</h3><svg data-i="${i}" role="img" aria-label="${d.t} by quarter. Values are in the table below."></svg></div>`).join('');
  const draw = () => box.querySelectorAll('svg').forEach(svg => {
    if (!svg.clientWidth) return;
    const d = defs[svg.dataset.i], w = svg.clientWidth, h = 190, L = 34, R = 74, top = 24, bot = 24, x = i => L + (w - L - R) * i / last;
    const y = v => v >= 99 && d.cap ? top : top + (h - top - bot) * (1 - (Math.max(d.lo, Math.min(d.hi, v)) - d.lo) / (d.hi - d.lo));
    const path = (s, step) => { let p = '', pen = 0, py; rows.forEach((r, i) => { const v = r[s][d.k]; if (v == null) { pen = 0; return; } p += pen ? (step ? `L${x(i)} ${py}` : '') + `L${x(i)} ${y(v)}` : `M${x(i)} ${y(v)}`; pen = 1; py = y(v); }); return p; };
    const end = s => { for (let i = last; i >= 0; i--) if (rows[i][s][d.k] != null) return i; };
    const a = end('ltm'), b = end('radar'), ya = y(rows[a].ltm[d.k]); let yb = y(rows[b].radar[d.k]); const same = Math.abs(ya - yb) < 14;
    svg.innerHTML = `${d.ticks.map(t => `<line x1="${L}" x2="${w - R}" y1="${y(t)}" y2="${y(t)}" stroke="#DDD6C8"/><text x="${L - 7}" y="${y(t) + 4}" text-anchor="end" font-size="13" fill="#5A5650">${String(t).replace('-', '−')}</text>`).join('')}
    ${d.cap ? `<text x="${w - R}" y="${top - 7}" text-anchor="end" font-size="13" fill="#5A5650">${d.cap}</text>` : ''}
    ${d.ref ? `<line x1="${L}" x2="${w - R}" y1="${y(d.ref[0])}" y2="${y(d.ref[0])}" stroke="#5A5650" stroke-width="1.5" stroke-dasharray="6 4"/><text x="${d.k === 'cov' || d.k === 'z' ? w - R : L + 4}" y="${y(d.ref[0]) - 6}" text-anchor="${d.k === 'cov' || d.k === 'z' ? 'end' : 'start'}" font-size="13" fill="#5A5650">${d.ref[1]}</text>` : ''}
    <path d="${path('radar', 1)}" fill="none" stroke="#A39D92" stroke-width="2.5"/><path d="${path('ltm')}" fill="none" stroke="#1F3A5F" stroke-width="2.5" stroke-linejoin="round"/>
    ${rows.map((r, i) => r.ltm[d.k] == null ? '' : `<circle cx="${x(i)}" cy="${y(r.ltm[d.k])}" r="${i === a ? 5 : 3}" fill="#1F3A5F" stroke="#F7F4EE" stroke-width="${i === a ? 2 : 1}"/>`).join('')}
    <text x="${x(a) + 9}" y="${ya + 5}" font-size="13" font-weight="600" fill="#141414">${esc(short(d, rows[a].ltm[d.k]))}</text>${same ? '' : `<text x="${x(b) + 9}" y="${yb + 5}" font-size="13" fill="#5A5650">${esc(short(d, rows[b].radar[d.k]))}</text>`}
    <text x="${L}" y="${h - 4}" font-size="13" fill="#5A5650">${qn(rows[0].q)}</text><text x="${x(last)}" y="${h - 4}" text-anchor="middle" font-size="13" fill="#5A5650">${qn(rows[last].q)}</text>
    <rect x="${L}" y="0" width="${w - L - R}" height="${h}" fill="transparent"/>`;
    svg.onpointermove = e => { const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(last, Math.round((e.clientX - r.left - L) / (w - L - R) * last))), q = rows[i]; tip(e, `<b>${qn(q.q)}</b><br>Trailing: ${d.f(q.ltm[d.k])}<br>As scored: ${d.f(q.radar[d.k])}`); };
    svg.onpointerleave = () => $('#tip').hidden = true;
  });
  const ro = new ResizeObserver(draw); ro.observe(box); draw();
}
const short = (d, v) => d.k === 'run' ? (v === 99 ? 'No burn' : `${Math.round(v)} mo`) : d.k === 'lev' && v >= 999 ? '' : d.f(v);
function tip(e, html) { const t = $('#tip'); t.innerHTML = html; t.hidden = false; t.style.left = Math.min(e.clientX + 14, innerWidth - 220) + 'px'; t.style.top = e.clientY + 14 + 'px'; }

/* ---------------------------------------------------------------- explore */
const LIST = ['v', 't', 'tag', 'sig', 'ind', 'lv', 'xf'];
const PRE = {
  coupon: ['Missed coupons, last 30 days', { g: 'f', tag: ['missed_coupon'], days: '30' }],
  uptier: ['Uptiers and drop-downs', { g: 'f', tag: ['uptier_priming', 'drop_down', 'double_dip', 'pari_plus'] }],
  gc: ['Going concern, debt over $100m', { g: 'f', tag: ['going_concern'], v: ['real_distress'], dmin: '100' }],
  cluster: ['Pre-filing clusters', { g: 'c', smin: '8', lv: ['0', '1', '2', '3', '4'], sort: 'st' }],
  both: ['Weak ratios and a distress verdict', { g: 'c', wv: 'real_distress', cov: '1' }] };
let S, page;
function readState(qs) {
  const p = new URLSearchParams(qs), s = { g: 'f', sort: 'd' };
  if (p.get('p') && PRE[p.get('p')]) return { ...s, ...structuredClone(PRE[p.get('p')][1]) };
  for (const [k, v] of p) s[k] = LIST.includes(k) ? v.split('|') : v;
  return s;
}
const writeState = () => { const p = new URLSearchParams(); for (const [k, v] of Object.entries(S)) if (v && v.length && !(k === 'g' && v === 'f') && !(k === 'sort' && v === 'd')) p.set(k, Array.isArray(v) ? v.join('|') : v); return p.toString(); };
function query() {
  const s = S, q = (s.q || '').toLowerCase(), since = s.days ? back(M.newest, +s.days) : '', any = (a, b) => !a?.length || a.some(z => b.includes(z));
  const okC = c => (!s.ind?.length || s.ind.includes(c.ind)) && (!s.lv?.length || s.lv.includes(String(c.lv))) && (!s.dmin || (c.debt == null ? s.unk === '1' : c.debt >= +s.dmin)) && (!s.smin || c.st >= +s.smin)
    && (!s.cov || (c.ratio && c.ratio.coverage < +s.cov)) && (!s.z || (c.ratio && c.ratio.altman < +s.z)) && (!s.run || (c.ratio?.runwayMonths != null && c.ratio.runwayMonths < +s.run)) && (!q || `${c.n} ${c.tk || ''} ${c.ind}`.toLowerCase().includes(q));
  const okF = f => (!s.v?.length || s.v.includes(f.v)) && (!s.t?.length || s.t.includes(String(f.t))) && any(s.tag, f.g) && any(s.sig, f.s) && !(s.xf || []).some(r => f.r.includes(r)) && f.d >= since;
  const cs = C.filter(okC), hid = s.dmin && s.unk !== '1' ? C.filter(c => c.debt == null).length : 0;
  let rows;
  if (s.g === 'c') {
    const need = s.v?.length || s.t?.length || s.tag?.length || s.sig?.length || s.xf?.length || s.days;
    rows = cs.filter(c => (!s.wv || c.worst === s.wv) && (!need || (own[c.c] || []).some(okF)));
    rows.sort({ debt: (a, b) => (b.debt ?? -1) - (a.debt ?? -1), st: (a, b) => b.st - a.st, n: (a, b) => a.n.localeCompare(b.n), d: (a, b) => b.lv - a.lv || (b.debt ?? -1) - (a.debt ?? -1) }[s.sort]);
  } else {
    const ok = new Set(cs.map(c => c.c)); rows = F.filter(f => ok.has(f.c) && okF(f));
    rows.sort({ debt: (a, b) => (byC[b.c].debt ?? -1) - (byC[a.c].debt ?? -1), st: (a, b) => byC[b.c].st - byC[a.c].st, n: (a, b) => byC[a.c].n.localeCompare(byC[b.c].n), d: (a, b) => b.d.localeCompare(a.d) }[s.sort]);
  }
  return { rows, hid };
}
function pageExplore(qs) {
  S = readState(qs); page = 1;
  const ck = (k, opts, cnt) => opts.map(([v, l]) => `<label class="ck"><input type="checkbox" data-k="${k}" value="${esc(v)}" ${S[k]?.includes(String(v)) ? 'checked' : ''}>${esc(l)}${cnt ? `<span class="num">${(cnt[v] || 0).toLocaleString()}</span>` : ''}</label>`).join('');
  const sel = (k, l, opts) => `<label class="fld">${l}<select data-k="${k}"><option value="">Any</option>${opts.map(([v, t]) => `<option value="${v}" ${S[k] === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>`;
  const more = (l, k, inner) => `<fieldset><details ${S[k]?.length ? 'open' : ''}><summary>${l}</summary>${inner}</details></fieldset>`;
  const cnt = a => Object.fromEntries(a), inds = [...new Set(C.map(c => c.ind))].sort(), indN = {}; C.forEach(c => indN[c.ind] = (indN[c.ind] || 0) + 1);
  main.innerHTML = `<h1>Explore</h1><p class="serif" style="margin-top:8px">Every filing and company we have scored: ${M.nFilings.toLocaleString()} filings, ${C.length.toLocaleString()} companies.</p>
  <div class="pre" role="group" aria-label="Saved queries">${Object.entries(PRE).map(([k, p]) => `<button data-p="${k}">${p[0]}</button>`).join('')}</div>
  <div class="exp"><form class="rail" id="rail">
    <label class="fld">Name, ticker or industry<input data-k="q" value="${esc(S.q || '')}" type="search"></label>
    <fieldset><legend>Verdict</legend>${ck('v', Object.entries(V), M.verdicts)}</fieldset>
    <fieldset><legend>Debt</legend>${sel('dmin', 'At least', [['25', '$25m'], ['100', '$100m'], ['250', '$250m'], ['1000', '$1bn']])}<label class="ck"><input type="checkbox" data-k="unk" value="1" ${S.unk === '1' ? 'checked' : ''}>Keep companies with no debt figure</label></fieldset>
    <fieldset><legend>Filed</legend>${sel('days', 'Within', [['7', '7 days'], ['30', '30 days'], ['60', '60 days']])}</fieldset>
    <fieldset><legend>Second review</legend><label class="ck muted"><input type="checkbox" disabled>Reviewers disagree<span>Phase E</span></label></fieldset>
    ${more('Tactics and events', 'tag', ck('tag', Object.entries(TAG), cnt(M.tags)))}
    ${more('Level', 'lv', ck('lv', LV.map((l, i) => [String(i), l[0]]).reverse(), M.levels))}
    ${more('Industry', 'ind', ck('ind', inds.map(i => [i, i]), indN))}
    ${more('Filing signal', 'sig', ck('sig', Object.entries(SIG), cnt(M.signals)))}
    ${more('Severity tier', 't', ck('t', [['1', 'Tier 1, critical'], ['2', 'Tier 2, elevated'], ['3', 'Tier 3, watch']]))}
    ${more('Leave out caution flags', 'xf', ck('xf', Object.entries(FLAG), cnt(M.flags)))}
    <fieldset><details ${S.cov || S.z || S.run || S.smin ? 'open' : ''}><summary>Ratios and cluster</summary>${sel('smin', 'Cluster strength at least', [['5', '5'], ['8', '8'], ['12', '12']])}${sel('cov', 'EBIT / interest below', [['1', '1×'], ['0', '0×'], ['-5', '−5×']])}${sel('z', 'Altman Z″ below', [['1.1', '1.1'], ['0', '0'], ['-5', '−5']])}${sel('run', 'Runway below', [['12', '12 months'], ['6', '6 months']])}<p class="small muted">Ratio filters cover only the ${M.radar.flagged} watchlist names.</p></details></fieldset>
  </form><div id="res"></div></div>`;
  const rail = $('#rail');
  rail.onsubmit = e => e.preventDefault();
  rail.oninput = e => { const t = e.target, k = t.dataset.k; if (LIST.includes(k)) S[k] = [...rail.querySelectorAll(`[data-k="${k}"]:checked`)].map(i => i.value); else S[k] = t.type === 'checkbox' ? (t.checked ? '1' : '') : t.value; delete S.p; page = 1; results(); };
  main.onclick = e => {
    const t = e.target.closest('button'); if (!t) return;
    if (t.dataset.p) { location.hash = `explore?p=${t.dataset.p}`; return; }
    if (t.dataset.g) { S.g = t.dataset.g; if (S.g === 'f') delete S.wv; page = 1; results(); }
    if (t.id === 'more') { page++; results(); }
    if (t.id === 'filt') { rail.classList.toggle('open'); t.textContent = rail.classList.contains('open') ? 'Hide filters' : 'Filters'; }
    if (t.dataset.x) { const [k, v] = t.dataset.x.split('~'); if (LIST.includes(k)) S[k] = S[k].filter(z => z !== v); else delete S[k]; const o = rail.classList.contains('open'); pageExplore(writeState()); if (o) $('#rail').classList.add('open'); }
    if (t.id === 'copy') navigator.clipboard?.writeText(shareUrl()).then(() => t.textContent = 'Copied', () => t.textContent = 'Select the link below');
    if (t.id === 'clear') location.hash = 'explore';
  };
  results();
}
const shareUrl = () => `https://thefulcrummemo.com/#/trackers/distress-radar/explore${writeState() ? '?' + writeState() : ''}`;
function results() {
  const { rows, hid } = query(), n = page * 40, qs = writeState();
  history.replaceState(null, '', `#explore${qs ? '?' + qs : ''}`);
  document.querySelectorAll('.pre button').forEach(b => { const p = { g: 'f', sort: 'd', ...PRE[b.dataset.p][1] }; b.setAttribute('aria-pressed', new URLSearchParams(qs).toString() === (() => { const o = S; S = structuredClone(p); const r = writeState(); S = o; return r; })()); });
  const name = { v: V, tag: TAG, sig: SIG, xf: FLAG, lv: Object.fromEntries(LV.map((l, i) => [i, l[0]])), t: { 1: 'Tier 1', 2: 'Tier 2', 3: 'Tier 3' } };
  const lab = { q: v => `“${v}”`, dmin: v => `Debt $${(+v).toLocaleString()}m+`, unk: () => 'Keep unknown debt', days: v => `Last ${v} days`, smin: v => `Cluster ${v}+`, cov: v => `EBIT / interest below ${v}×`, z: v => `Z″ below ${v}`, run: v => `Runway below ${v} months`, wv: v => `Worst verdict: ${V[v]}` };
  const chips = Object.entries(S).flatMap(([k, v]) => k === 'g' || k === 'sort' || !v?.length ? [] : Array.isArray(v) ? v.map(z => [`${k}~${z}`, (k === 'xf' ? 'Not: ' : '') + (name[k]?.[z] || z)]) : [[`${k}~`, lab[k] ? lab[k](v) : v]]);
  $('#res').innerHTML = `<div class="tools"><strong>${rows.length.toLocaleString()} ${S.g === 'c' ? (rows.length === 1 ? 'company' : 'companies') : (rows.length === 1 ? 'filing' : 'filings')}</strong><button class="btn mob" id="filt">${$('#rail').classList.contains('open') ? 'Hide filters' : 'Filters'}</button>
    <div class="seg" role="group" aria-label="Show"><button data-g="f" aria-pressed="${S.g !== 'c'}">Filings</button><button data-g="c" aria-pressed="${S.g === 'c'}">Companies</button></div>
    <label class="fld" style="margin:0"><select id="sort" aria-label="Sort by" style="margin:0">${[['d', S.g === 'c' ? 'Highest level' : 'Newest'], ['debt', 'Most debt'], ['st', 'Strongest cluster'], ['n', 'Name']].map(([v, l]) => `<option value="${v}" ${S.sort === v ? 'selected' : ''}>${l}</option>`).join('')}</select></label></div>
  ${chips.length ? `<div class="on-f">${chips.map(([k, l]) => `<button data-x="${esc(k)}" aria-label="Remove ${esc(l)}">${esc(l)} ×</button>`).join('')}<button id="clear" style="background:none;color:var(--ink);text-decoration:underline">Clear all</button></div>` : ''}
  ${hid ? `<p class="small muted" style="margin-bottom:8px">${hid} companies have no debt figure in XBRL and are left out by the debt filter. Tick “Keep companies with no debt figure” to bring them back.</p>` : ''}
  ${rows.length ? S.g === 'c' ? `<table class="cards"><thead><tr><th>Company</th><th>Level</th><th>Worst verdict, 90 days</th><th class="n">Cluster</th><th class="n">EBIT / interest</th><th class="n">Debt</th></tr></thead><tbody>${rows.slice(0, n).map(c => `<tr><td>${co(c)}<div class="small muted">${esc(c.ind)}</div></td><td>${level(c.lv)}</td><td>${c.worst ? verdict(c.worst) : ''}</td><td class="n" data-l="Cluster">${c.st ? c.st.toFixed(1) : '0'}</td><td class="n" ${c.ratio ? 'data-l="EBIT / interest"' : ''}>${c.ratio ? cov(c.ratio.coverage) : ''}</td><td class="n" data-l="Debt">${usd(c.debt)}</td></tr>`).join('')}</tbody></table>`
    : `<table class="cards"><thead><tr><th style="width:74px">Filed</th><th>Company</th><th>Verdict</th><th>Tactics, or the signal that fired</th><th class="n">Debt</th></tr></thead><tbody>${rows.slice(0, n).map(f => { const c = byC[f.c]; return `<tr><td class="num nowrap">${fd(f.d)} <span class="small muted">${f.f}</span></td><td>${co(c)}</td><td>${verdict(f.v)}</td><td class="w">${tags(f.g, 4) || `<span class="small muted">${f.s.map(s => SIG[s] || s).join(', ')}</span>`}</td><td class="n" data-l="Debt">${usd(c.debt)}</td></tr>`; }).join('')}</tbody></table>`
    : '<p class="stub">Nothing matches all of these. Remove a filter above to widen the search.</p>'}
  ${rows.length > n ? `<button class="btn more" id="more">Show 40 more</button>` : ''}
  <div class="url"><button class="link" id="copy">Copy link to this view</button><br>${esc(shareUrl())}</div>`;
  $('#sort').onchange = e => { S.sort = e.target.value; results(); };
}

/* ------------------------------------------------------------------ deals */
const dl = { kind: 'exchange', all: false };
function pageDeals() {
  const t0 = day(M.oldest), t1 = day(M.newest), x = d => (day(d) - t0) / (t1 - t0) * 97 + 1, inKind = M.deals.filter(d => d.kind === dl.kind), ds = inKind.filter(d => dl.all || (d.debt ?? 0) >= 25), A = Object.fromEntries(F.map(f => [f.a, f]));
  const n = k => M.deals.filter(d => d.kind === k).length;
  main.innerHTML = `<h1>Restructuring deals</h1><p class="serif" style="margin-top:8px">Exchanges, extensions and rescue financings found in filings since ${fd(M.oldest, 1)}, one row per company. Each dot is a filing.</p>
  <div class="tools" style="margin:20px 0 14px"><div class="seg" role="group" aria-label="Deal type"><button data-k="exchange" aria-pressed="${dl.kind === 'exchange'}">Exchanges and priming (${n('exchange')})</button><button data-k="amend" aria-pressed="${dl.kind === 'amend'}">Extensions and waivers (${n('amend')})</button></div></div>
  <div class="axis"><span>Company and tactics</span><div class="months">${['2026-10-01', '2026-11-01', '2026-12-01'].map(m => `<span style="left:${x(m)}%">${day(m).toLocaleDateString('en-US', { month: 'short' })}</span>`).join('')}</div><span style="text-align:right">Debt and stage</span></div>
  ${ds.map(d => { const c = byC[d.c], fs = d.filings.map(a => A[a]); return `<article class="deal"><div><h3><a href="#company-${c.c}">${esc(c.n)}</a></h3></div>
    <div class="lane"><u style="left:${x(d.first)}%;width:${x(d.last) - x(d.first)}%"></u>${fs.map(f => `<button class="${f.v}" style="left:${x(f.d)}%" data-a="${f.a}" aria-label="${fd(f.d)}: ${esc(f.h || '')}"></button>`).join('')}</div>
    <div class="st"><b>${usd(d.debt)}</b><div class="muted small">${c.lv === 5 ? 'In court' : d.stage}</div></div><details><summary>${tags(d.tags)}<span class="rd">${fs.length === 1 ? 'Read the filing' : `Read ${fs.length} filings`}</span></summary>${fs.map(f => `<div class="dl"><b class="num">${fd(f.d)}</b><div>${esc(f.h)}</div></div>`).join('')}</details></article>`; }).join('')}
  <button class="link" id="all">${dl.all ? 'Show only $25m+ of debt' : `Show ${inKind.length - ds.length} more: under $25m, or no debt figure`}</button>
  <div class="note"><b>Stage is a rough reading.</b> It comes from keywords in the latest filing’s summary. For the real tracker, the scorer should record stage, amount and participation as fields.</div>`;
  main.onclick = e => { const t = e.target.closest('button'); if (!t) return; if (t.dataset.k) { dl.kind = t.dataset.k; dl.all = false; } else if (t.id === 'all') dl.all = !dl.all; else if (t.dataset.a) { t.closest('.deal').querySelector('details').open = true; return; } else return; pageDeals(); };
  main.querySelectorAll('.lane button').forEach(b => { b.onpointerenter = e => tip(e, esc(b.getAttribute('aria-label'))); b.onpointerleave = () => $('#tip').hidden = true; });
}

/* ----------------------------------------------------------------- method */
function pageMethod() {
  const v = M.verdicts, b = M.radar.backtest, f = Object.fromEntries(M.flags), warned = M.lead.filter(l => l.lead > 0);
  const s = (h, body) => `<div class="meth"><h3>${h}</h3><div>${body}</div></div>`;
  main.innerHTML = `<h1>Method</h1><p class="serif" style="margin:8px 0 26px">Two systems feed the Radar. One ranks balance sheets. The other reads filings. They cover different companies and have been tested to different standards.</p>
  ${s('Who is covered', `<p>The ratio score covers ${M.radar.universe.toLocaleString()} US filers outside banks, insurers, lenders and REITs with at least $250m of debt or liabilities. ${M.radar.scored.toLocaleString()} had every figure it needs, and the riskiest tenth, ${M.radar.flagged}, make the watchlist.</p><p>The filing feed has no size floor. It holds ${M.nFilings.toLocaleString()} filings from ${M.nIssuers.toLocaleString()} companies since ${fd(M.oldest, 1)}, most of them small.</p>`)}
  ${s('Ratio score', `<div class="formula">Score = average percentile rank of Altman Z″, EBIT ÷ interest, and net debt ÷ EBITDA</div><p>Nothing is fitted to past bankruptcies. From 2017 to 2026 the top tenth filed within 12 months ${b.top_decile_precision_12m_pct.toFixed(2)}% of the time, against ${b.base_rate_12m_pct.toFixed(2)}% for all: ${b.lift_12m.toFixed(1)} times as often. Most companies on the list still do not file.</p><p>EBIT, interest and EBITDA come from the last full fiscal year, so they can be up to a year old. <a href="#company-1674335">JELD-WEN shows what that hides</a>.</p>`)}
  ${s('Filing signals', `<p>Rules pick out bankruptcy, default, delisting and restatement 8-Ks, late 10-Qs and 10-Ks, going-concern language, forbearance, amendments, exchanges and T-3 indentures. No model is involved at this step. Two or more signals inside 90 days make a cluster, weighted by severity.</p>`)}
  ${s('Verdicts', `<p>Claude reads the relevant text of each filing and gives one verdict, a confidence, tags, a short reason, a key quote and what to check next. ${M.passes2} harder filings got a second read by the same model.</p><div class="scroll"><table><tbody>${Object.entries(V).map(([k, l]) => `<tr><td>${verdict(k)}</td><td style="width:60%"><div class="meter ${k}"><i style="width:${v[k] / 1300 * 80}%"></i><b class="num">${v[k].toLocaleString()}</b></div></td></tr>`).join('')}</tbody></table></div>`)}
  ${s('Quote check', `<p>Code looks for each key quote word for word in the stored filing text. A miss triggers one retry, then the verdict drops to unclear. ${(M.nFilings - M.quoteFail).toLocaleString()} of ${M.nFilings.toLocaleString()} quotes match. The ${M.quoteFail} that don’t are filings with no stored passage to match.</p><p>A matching quote proves the words are in the filing. It doesn’t prove the verdict is right.</p>`)}
  ${s('Caution flags', `<p>Rules mark filings that often turn out to be false alarms, such as ${f.early_stage_going_concern.toLocaleString()} going-concern filings from companies with little debt, or ${f.exhibit_only_mention} where the phrase sits only in an exhibit. A flag never removes a filing. You can leave flags out in Explore, and the default debt cut always says what it hides.</p>`)}
  ${s('Levels', `<p>The level takes the first rule that fits, from the top. It says how far along a company is, not how likely it is to default.</p><ol class="steps">${LV.map((l, i) => `<li>${pips(i)}<b>${l[0]}</b><p class="small">${l[1]}</p></li>`).reverse().join('')}</ol><p style="margin-top:14px">We don’t use letter grades. A letter implies a tested default rate for each grade and reads like an agency rating. These rules are proposed and untested.</p>`)}
  ${s('The leakage rule', `<p>The model may already know how a past company ended up. So verdicts are never used in a backtest. Only the ratios and the rule-based signals, each as it stood on the day, can be tested on history. Verdicts can only be judged on filings scored as they arrive.</p><p>Since ${fd(M.oldest)}, ${warned.length} of ${M.lead.length} companies with a new petition had an earlier rule-based signal. The feed is about 14 weeks old, so these lead times are floors.</p>`)}
  ${s('Two-model review', `<div class="stub">Planned, not running. A second model will read the same text without seeing the first verdict: every distress, restructuring and unclear filing, plus a random 10% of the rest. This section will show how often they agree, Cohen’s kappa, and who won the disagreements. Open disagreements will carry a “Reviewers split” mark across the site.</div>`)}`;
  main.onclick = null;
}

/* ------------------------------------------------------------ shell */
let lastPage;
async function route() {
  const [name, qs = ''] = decodeURI(location.hash.slice(1) || 'today').split('?'), cm = name.match(/^company-(\d+)$/);
  $('#tip').hidden = true; $('#hits').hidden = true;
  document.querySelectorAll('.bar a[data-r]').forEach(a => a.dataset.r === name ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
  if (cm) await pageCompany(cm[1]); else if (name === 'explore') pageExplore(location.hash.split('?')[1] || ''); else if (name === 'deals') pageDeals(); else if (name === 'method') pageMethod(); else pageToday();
  if (lastPage !== name) scrollTo({ top: 0, behavior: 'instant' });
  lastPage = name; document.body.dataset.ready = name;
}
const find = $('#find'), hits = $('#hits');
find.oninput = () => {
  const q = find.value.trim().toLowerCase(); if (!q) { hits.hidden = true; return; }
  const m = C.filter(c => c.n.toLowerCase().includes(q) || c.tk?.toLowerCase().startsWith(q)).sort((a, b) => (b.tk?.toLowerCase() === q) - (a.tk?.toLowerCase() === q) || b.n.toLowerCase().startsWith(q) - a.n.toLowerCase().startsWith(q) || b.lv - a.lv).slice(0, 7);
  hits.innerHTML = m.map((c, i) => `<a href="#company-${c.c}" class="${i ? '' : 'on'}"><span>${esc(c.n)} <span class="muted small">${esc(c.tk || '')}</span></span>${pips(c.lv)}</a>`).join('') || '<p style="padding:12px">No scored company matches. It may be private, foreign, or have no distress signal.</p>';
  hits.hidden = false;
};
find.onkeydown = e => { if (e.key === 'Enter') { const a = hits.querySelector('a'); if (a) { location.hash = a.getAttribute('href'); find.value = ''; } } if (e.key === 'Escape') hits.hidden = true; };
addEventListener('click', e => { if (e.target.closest('#hits a')) find.value = ''; if (!e.target.closest('.find')) hits.hidden = true; });
addEventListener('hashchange', route);
(async () => {
  [M, C, F] = await Promise.all(['meta', 'companies', 'filings'].map(n => fetch(`data/${n}.json`).then(r => r.json())));
  byC = Object.fromEntries(C.map(c => [c.c, c])); own = {}; F.forEach(f => (own[f.c] ??= []).push(f));
  await route();
})().catch(e => { main.innerHTML = `<h1>The data didn’t load</h1><p class="serif">Run build_data.py, then serve this folder over HTTP. ${esc(e.message)}</p>`; });
