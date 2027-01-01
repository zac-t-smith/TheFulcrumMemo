/**
 * build-radar-data.mjs: turn the committed filing feed and ratio watchlist into
 * the JSON files the Distress Radar pages fetch.
 *
 * Runs before every `npm run dev` and `npm run build` (see package.json), so a
 * merged data PR reaches the site on the next deploy with no pipeline change.
 *
 * Reads only:
 *   quant/data/distress_{filings,scores,issuers}.csv, src/data/distressRadar.json,
 *   src/data/distressPhases.json
 * Writes public/radar/ (gitignored):
 *   meta.json, companies.json, filings.json, text-00..31.json
 *
 *   node scripts/build-radar-data.mjs [output dir]
 */
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = resolve(process.argv[2] ?? join(REPO, 'public/radar'));
const SHARDS = 32; // must match SHARDS in src/pages/trackers/radar/data.ts
const WINDOW_DAYS = 90;
const MAX_DEBT_USD = 1e12; // no company here owes $1tn, so a bigger figure is a mis-scaled XBRL tag

// Tactics that mean a restructuring is being negotiated or carried out.
const DEAL_TAGS = ['distressed_exchange', 'non_pro_rata_exchange', 'uptier_priming', 'drop_down', 'double_dip', 'pari_plus', 'rsa', 'forbearance'];
const REAL = 'real_distress', LME = 'lme_or_restructuring_move';
const BY_SEVERITY = [REAL, LME, 'watch', 'unclear', 'likely_false_alarm'];

// Broad industry groups: by SIC code for feed names, by SIC description for watchlist-only names.
const GROUPS = [
  ['Biotech and pharma', [[2833, 2836], [8731, 8731]], /pharma|biological|diagnostic subst/i],
  ['Medical devices and health services', [[3840, 3851], [8000, 8099]], /medical|dental|orthopedic|health serv|laboratory anal/i],
  ['Software and IT services', [[7370, 7379]], /computer (prog|integ|proc)|prepackaged/i],
  ['Tech hardware and semiconductors', [[3570, 3579], [3600, 3629], [3640, 3699], [3812, 3839], [3860, 3873]], /semicond|computer storage|calculating|electric(?! services)|photographic|broadcasting & comm|industrial instr/i],
  ['Media, cable and telecom', [[2700, 2799], [4800, 4899], [7810, 7849]], /radio(?! & tv)|television|cable|telephone|radiotele|motion pic|video tape/i],
  ['Energy', [[1200, 1399], [2900, 2999], [3533, 3533], [4600, 4699], [4922, 4925], [5171, 5172]], /petroleum|drilling|oil|natural gas/i],
  ['Utilities', [[4900, 4991]], /electric services|gas & other/i],
  ['Building products and construction', [[1500, 1799], [2400, 2499], [3200, 3299], [3430, 3449], [5030, 5039], [5200, 5211]], /construct|millwood|prefabricated|fabricated struct|glass/i],
  ['Autos and transport', [[3700, 3799], [4000, 4799], [5500, 5599], [7500, 7549]], /motor|aircraft|air trans|transport|automotive/i],
  ['Consumer products', [[2000, 2399], [2500, 2599], [2840, 2844], [3630, 3639], [3900, 3999], [100, 999], [3100, 3199]], /food|beverag|household|housewares|sporting|agric|canned|groceries & rel/i],
  ['Retail and restaurants', [[5000, 5029], [5040, 5170], [5180, 5199], [5300, 5499], [5600, 5999]], /retail|wholesale/i],
  ['Leisure and lodging', [[7000, 7299], [7900, 7999]], /amusement|hotel|personal serv/i],
  ['Chemicals, paper and materials', [[1000, 1199], [1400, 1499], [2600, 2699], [2800, 2832], [2850, 2899], [3000, 3099], [3300, 3399]], /chemical|plastic|paper/i],
  ['Industrials', [[3400, 3429], [3450, 3569], [3580, 3599]], /pumps|machinery/i],
  ['Business services', [[7300, 7369], [7380, 7399], [8100, 8730], [8732, 8999]], /services/i],
  ['Shells and blank checks', [[6770, 6770]], null],
  ['Financials and real estate', [[6000, 6999]], /real estate/i],
];
const groupFromSic = (sic) => (/^\d+$/.test(sic ?? '') ? GROUPS.find(([, ranges]) => ranges.some(([a, b]) => a <= +sic && +sic <= b))?.[0] : undefined);
const groupFromText = (desc) => GROUPS.find(([, , rx]) => rx?.test(desc))?.[0];

/** RFC 4180 CSV to objects. Handles quoted commas, quotes and newlines. */
function parseCsv(path) {
  const s = readFileSync(path, 'utf8').replace(/^\uFEFF/, '');
  const rows = [];
  let row = [], cell = '', quoted = false;
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (quoted) {
      if (ch !== '"') cell += ch;
      else if (s[i + 1] === '"') { cell += '"'; i++; }
      else quoted = false;
    } else if (ch === '"') quoted = true;
    else if (ch === ',') { row.push(cell); cell = ''; }
    else if (ch === '\n') { row.push(cell); rows.push(row); row = []; cell = ''; }
    else if (ch !== '\r') cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  const head = rows.shift();
  return rows.map((r, n) => {
    if (r.length !== head.length) throw new Error(`${path}: record ${n + 2} has ${r.length} fields, expected ${head.length}`);
    return Object.fromEntries(head.map((h, i) => [h, r[i]]));
  });
}

const KEEP_UPPER = new Set('US USA II III IV REIT PLC LP LLC FMC TTEC DSS BRC SPAR QVC CEO IT AI 3D DLH ESS FTC BX XBP PMGC NN ADC AIAI W&T KVH CBL SA NV'.split(' '));
const RENAME = { 'Americas Carmart': "America's Car-Mart", 'Childrens Place': "Children's Place", Irobot: 'iRobot' };

/** EDGAR names mix ALL CAPS, state suffixes and legal endings. For display only. */
function tidy(raw) {
  let name = raw.replace(/\s*[\\/]\s*([A-Z]{2,4}|delaware|cayman( islands)?)\s*[\\/]?\s*$/i, '').replace(/\s*\((DE|cayman islands)\)$/i, '').trim();
  const letters = name.replace(/[^A-Za-z]/g, '');
  if (letters && letters.replace(/[^A-Z]/g, '').length / letters.length > 0.8) {
    name = name.split(/\s+/)
      .map((w) => (KEEP_UPPER.has(w.replace(/^[.,]+|[.,]+$/g, '')) ? w : w[0].toUpperCase() + w.slice(1).toLowerCase())).join(' ')
      .replace(/-(\w)/g, (_, c) => `-${c.toUpperCase()}`)
      .replace(/(?<=\w )(Of|And|The|For)(?= )/g, (w) => w.toLowerCase());
  }
  name = name.replace(/(?<!&),?\s+(Inc\.?|Corp\.?|Corporation\.?|Ltd\.?|PLC|L\.P\.|Co\.?|LLC)$/i, '');
  return RENAME[name] ?? name;
}

/** First sentence of the scorer's reason, cut at a word if long. */
function headline(reason, cap = 230) {
  const first = reason.split(/(?<=[a-z0-9)%”"])\. (?=[A-Z])/)[0].replace(/\.+$/, '');
  return first.length <= cap ? `${first}.` : `${first.slice(0, cap).replace(/\s+\S*$/, '').replace(/[,;:]+$/, '')}…`;
}

/** Common stock first; other listed lines and warrants, units or rights apart. */
function splitTickers([common = null, ...rest]) {
  const isWarrant = (t) => t.includes('-WT') || (t.length > 4 && /(WT|W|U|R)$/.test(t));
  return { tk: common, tko: rest.filter((t) => !isWarrant(t)), tkw: rest.filter(isWarrant) };
}

const list = (s) => (s ? s.split(';').filter(Boolean) : []);
const tally = (values) => values.reduce((o, v) => ({ ...o, [v]: (o[v] ?? 0) + 1 }), {});
const uniq = (a) => [...new Set(a)].sort();
const bareCik = (c) => c.replace(/^0+/, '');
const daysBetween = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
const daysBefore = (iso, n) => new Date(Date.parse(iso) - n * 864e5).toISOString().slice(0, 10);

const rows = parseCsv(join(REPO, 'quant/data/distress_filings.csv'));
const scores = parseCsv(join(REPO, 'quant/data/distress_scores.csv'));
const issuers = new Map(parseCsv(join(REPO, 'quant/data/distress_issuers.csv')).map((r) => [r.cik, r]));
const radar = JSON.parse(readFileSync(join(REPO, 'src/data/distressRadar.json'), 'utf8'));
const watchlist = new Map(radar.watchlist.map((w) => [bareCik(w.cik), w]));
const phases = JSON.parse(readFileSync(join(REPO, 'src/data/distressPhases.json'), 'utf8'));
const phased = new Map(phases.companies.map((p) => [String(p.cik), p]));
const petitions = new Map(radar.recentFilings.map((r) => [bareCik(r.cik), r]));
if (!scores.length || !radar.watchlist.length) throw new Error('No scored filings or an empty watchlist: refusing to build an empty Radar');

const rowsByFiling = new Map();
for (const r of rows) rowsByFiling.set(r.accession_no, [...(rowsByFiling.get(r.accession_no) ?? []), r]);

// ---------------------------------------------------------------- filings
scores.sort((a, b) => (b.filed_date + b.accession_no > a.filed_date + a.accession_no ? 1 : -1));
const newest = scores[0].filed_date;
const oldest = scores.at(-1).filed_date;
const cutoff = daysBefore(newest, WINDOW_DAYS);
const text = Array.from({ length: SHARDS }, () => ({}));
const filingsOf = new Map();
const filings = scores.map((s) => {
  const mine = rowsByFiling.get(s.accession_no);
  if (!mine) throw new Error(`Scored filing ${s.accession_no} is missing from distress_filings.csv`);
  const f = {
    a: s.accession_no, c: s.cik, f: s.form, d: s.filed_date, s: list(s.signals), t: +s.severity_tier, v: s.verdict,
    h: s.verdict === REAL || s.verdict === LME ? headline(s.reason) : undefined,
    k: s.confidence, g: list(s.playbook_tags), r: uniq(mine.flatMap((r) => list(r.risk_flags))),
  };
  text[+s.cik % SHARDS][s.accession_no] = {
    reason: s.reason, quote: s.key_quote, src: s.key_quote_source, ok: s.quote_verified === 'yes', next: s.next_check,
    tactics: JSON.parse(s.playbook_review || '[]').filter((t) => t.applies).map((t) => t.why), url: mine[0].filing_url,
  };
  filingsOf.set(s.cik, [...(filingsOf.get(s.cik) ?? []), f]);
  return f;
});

// -------------------------------------------------------------- companies
/** The level ladder. First rule that fits wins; `why` is shown to the reader. */
function levelOf({ court, recent, watch, strength }) {
  if (court) return [5, `Item 1.03 bankruptcy 8-K dated ${court}. Read it to see whether the parent or only a subsidiary filed`];
  const deal = recent.find((f) => f.v === LME || (f.v === REAL && f.g.some((t) => DEAL_TAGS.includes(t))));
  if (deal) return [4, `Restructuring move in a filing dated ${deal.d}`];
  const real = recent.some((f) => f.v === REAL && f.k !== 'low');
  if (real && watch) return [3, 'Distress verdict, confirmed by the ratio watchlist'];
  if (real && strength >= 5) return [3, `Distress verdict, confirmed by a filing cluster of strength ${strength}`];
  if (real) return [2, 'Distress verdict on a filing, nothing else confirms it'];
  if (watch?.tier === 'Distressed') return [2, 'Coverage below 1× and under 12 months of cash'];
  if (strength >= 8) return [2, `Filing cluster of strength ${strength}, no distress verdict`];
  if (watch) return [1, recent.length ? 'On the ratio watchlist, no distress verdict' : 'On the ratio watchlist, no filing signal'];
  if (recent.some((f) => f.v !== 'likely_false_alarm')) return [1, 'A watch, unclear or low-confidence verdict only'];
  return [0, recent.length ? 'Every scored filing in 90 days read as a likely false alarm' : 'No scored filing in 90 days'];
}

// Filing counts worth showing. The rank also uses routine ones (new agreements, director changes).
const SHOWN = ['missed', 'default', 'forb', 'rsa', 'gc', 'covrel', 'i301', 'nt', 'i402', 'i401', 'cro', 'i205', 'i206'];
/** One company's phase, trimmed for the browser. `fifth` 1 is the riskiest fifth of its phase. */
function phaseOf(p) {
  if (!p) return null;
  const of = phases.counts[p.phase];
  return {
    ph: p.phase, rank: p.rank, of, fifth: p.rank ? Math.ceil((p.rank / of) * 5) : null, was: p.was, relief: p.reliefOnly || undefined,
    cov: p.cov, lev: p.lev, run: p.runway, z: p.z, px: p.chg12 ?? null, mk: p.marks ? { p: p.marks.mark, lo: p.marks.low, s: p.marks.spread, f: p.marks.funds, n: p.marks.holdings, d: p.marks.asOf, df: p.marks.defaulted || undefined } : undefined, rep: p.reported, sig: SHOWN.filter((k) => p.signals[k]).map((k) => [k, p.signals[k]]),
    why: p.why && { s: p.why.signal, d: p.why.filed, f: p.why.form, u: p.why.url, t: p.why.text.replace(/[\u200b\s]+/g, ' ').trim() },
  };
}

const companies = uniq([...issuers.keys(), ...watchlist.keys(), ...phased.keys()]).sort((a, b) => a - b).map((cik) => {
  const i = issuers.get(cik), w = watchlist.get(cik), p = phased.get(cik), mine = filingsOf.get(cik) ?? [];
  const recent = mine.filter((f) => f.d >= cutoff);
  const strength = i?.cluster === 'yes' ? +i.cluster_strength : 0;
  const court = i?.bankruptcy_8k_date || petitions.get(cik)?.date || null;
  const [lv, why] = levelOf({ court, recent, watch: w, strength });
  const badDebt = +(i?.funded_debt_usd || 0) > MAX_DEBT_USD;
  if (badDebt) console.warn(`Ignoring ${i.company}'s debt of $${i.funded_debt_usd}: mis-scaled in XBRL`);
  const feedDebt = i?.funded_debt_usd && !badDebt ? +i.funded_debt_usd / 1e6 : null, ratioDebt = w?.totalDebtM ?? null, phaseDebt = p?.debtM ?? null;
  return {
    c: cik, n: tidy(w?.name ?? i?.company ?? p.name), ...splitTickers(w?.tickers ?? p?.tickers ?? [i.ticker || null]),
    ind: groupFromSic(i?.sic || p?.sic) ?? (w && groupFromText(w.sector)) ?? 'Not classified', sic: w?.sector ?? p?.sicName ?? null,
    lv, why, st: strength, sig: i ? +i.total_signals : 0, types: list(i?.signal_types), ws: i?.window_start || null, we: i?.window_end || null,
    last: mine[0]?.d ?? null, lastv: mine[0]?.v ?? null, worst: BY_SEVERITY.find((v) => recent.some((f) => f.v === v)) ?? null,
    debt: feedDebt ?? ratioDebt ?? phaseDebt, debtSrc: feedDebt != null ? 'feed' : ratioDebt != null ? 'ratio' : phaseDebt != null ? 'phase' : null, debtR: ratioDebt,
    tags: uniq(recent.filter((f) => f.v === REAL || f.v === LME).flatMap((f) => f.g)),
    ratio: w ? { rank: radar.watchlist.indexOf(w) + 1, pctl: w.pctl, tier: w.tier, new: w.new, altman: w.altman, coverage: w.coverage, netLeverage: w.netLeverage,
      runwayMonths: w.runwayMonths, maturities24mM: w.maturities24mM, lastFiled: w.lastFiled } : null,
    p: phaseOf(p),
  };
});

// ------------------------------------------------------------------- meta
const petitioners = [...issuers.values()].filter((i) => i.new_petition_8k_date);
const leads = petitioners.map((i) => daysBetween(i.first_signal_date, i.new_petition_8k_date)).filter((d) => d > 0).sort((a, b) => a - b);
const meta = {
  newest, oldest, cutoff, nFilings: filings.length, nIssuers: issuers.size,
  verdicts: tally(filings.map((f) => f.v)), flags: tally(filings.flatMap((f) => f.r)), signals: tally(filings.flatMap((f) => f.s)),
  tags: tally(filings.flatMap((f) => f.g)), levels: tally(companies.map((c) => c.lv)), industries: tally(companies.map((c) => c.ind)),
  quotesMatched: scores.filter((s) => s.quote_verified === 'yes').length, noQuote: scores.filter((s) => !s.key_quote).length,
  secondReads: scores.filter((s) => s.passes_run === '2').length,
  lead: { petitions: petitioners.length, warned: leads.length, medianDays: leads[leads.length >> 1] ?? null },
  radar: Object.fromEntries(['asOf', 'universe', 'scored', 'flagged', 'newThisQuarter', 'prevQuarterEnd', 'backtest', 'liveRecord'].map((k) => [k, radar[k]])),
  phases: { ...Object.fromEntries(['asOf', 'eventsThrough', 'pricesThrough', 'priced', 'prevQuarterEnd', 'counts', 'tests'].map((k) => [k, phases[k] ?? null])),
    reliefOnly: phases.companies.filter((p) => p.reliefOnly).length,
    blind: phases.companies.filter((p) => p.phase === 0 && p.cov == null && p.lev == null).length,
    worse: [0, 1, 2, 3, 4].map((k) => phases.companies.filter((p) => p.phase === k && p.was != null && p.was < k).length) },
  record: radar.recentFilings.map((r) => ({ ...r, cik: bareCik(r.cik), name: tidy(r.name.replace(/\s+\([^)]*\)\s*$/, '')) })),
};

mkdirSync(OUT, { recursive: true });
const write = (name, obj) => writeFileSync(join(OUT, name), JSON.stringify(obj));
write('meta.json', meta);
write('companies.json', companies);
write('filings.json', filings);
text.forEach((t, k) => write(`text-${String(k).padStart(2, '0')}.json`, t));
console.log(`Radar data: ${filings.length} filings, ${companies.length} companies, ${oldest} to ${newest}`);
