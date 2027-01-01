/**
 * Types, labels, formatting and loading for the Distress Radar pages.
 * The JSON under /radar/ is written by scripts/build-radar-data.mjs.
 */
import { useEffect, useState } from 'react';

export type Verdict = 'real_distress' | 'lme_or_restructuring_move' | 'watch' | 'unclear' | 'likely_false_alarm';

export interface Filing {
  /** Accession number */ a: string; /** CIK */ c: string; /** Form */ f: string; /** Filed date */ d: string;
  /** Signals */ s: string[]; /** Severity tier */ t: number; /** Verdict */ v: Verdict; /** Headline, distress and restructuring only */ h?: string;
  /** Confidence */ k: string; /** Tactics */ g: string[]; /** Caution flags */ r: string[];
}
export interface FilingText { reason: string; quote: string; src: string; ok: boolean; next: string; tactics: string[]; url: string }
export interface Ratio {
  rank: number; pctl: number; tier: string | null; new: boolean; altman: number | null; coverage: number | null;
  netLeverage: number | null; runwayMonths: number | null; maturities24mM: number | null; lastFiled: string;
}
/** Where a company stands in the phase model, and its rank for the next move down (1 = most likely). */
export interface Phase {
  /** 0 Healthy to 4 Court */ ph: number; rank: number | null; /** Companies in the phase */ of: number; /** 1 = riskiest fifth */ fifth: number | null;
  /** Phase at the last quarter-end */ was: number | null; /** Distressed on covenant relief alone */ relief?: boolean;
  cov: number | null; lev: number | null; /** Runway, months; 999 = no burn */ run: number | null; z: number | null; /** Stock price change over 12 months, percent; null = no traded stock found */ px: number | null;
  /** What funds value its bonds and loans at: median and lowest price per 100 of face, median yield over Treasuries (points), fund reports, holdings, newest report date, holdings marked in default. Shown, not ranked on. */
  mk?: { p: number; lo: number; s: number | null; f: number; n: number; d: string; df?: number };
  /** Latest 10-K or 10-Q */ rep: string;
  /** Signal and count, last 12 months */ sig: [string, number][];
  /** The filing that set the phase */ why?: { s: string; d: string; f: string; u: string; t: string };
}
export interface Company {
  /** CIK */ c: string; /** Name */ n: string; /** Common ticker */ tk: string | null; /** Other lines */ tko: string[]; /** Warrants, units, rights */ tkw: string[];
  ind: string; sic: string | null; /** Level 0 to 5 */ lv: number; why: string; /** Cluster strength */ st: number;
  /** Signals counted */ sig: number; types: string[]; /** Cluster window */ ws: string | null; we: string | null;
  last: string | null; lastv: Verdict | null; /** Most serious verdict in 90 days */ worst: Verdict | null;
  /** Funded debt, $m */ debt: number | null; debtSrc: 'feed' | 'ratio' | 'phase' | null; debtR: number | null; tags: string[]; ratio: Ratio | null; p: Phase | null;
}
export interface RecordRow {
  date: string; name: string; cik: string; chapter: string; url: string; inUniverse: boolean;
  status?: 'flagged' | 'scored' | 'missing' | 'outside'; flaggedBefore: boolean; firstFlag: string | null; leadMonths: number | null;
}
type Tally = Record<string, number>;
export interface Meta {
  newest: string; oldest: string; cutoff: string; nFilings: number; nIssuers: number;
  verdicts: Tally; flags: Tally; signals: Tally; tags: Tally; levels: Tally; industries: Tally;
  quotesMatched: number; noQuote: number; secondReads: number; lead: { petitions: number; warned: number; medianDays: number | null };
  radar: {
    asOf: string; universe: number; scored: number; flagged: number; newThisQuarter: number; prevQuarterEnd: string | null;
    backtest: { auc_12m?: number; lift_12m?: number; top_decile_precision_12m_pct?: number; base_rate_12m_pct?: number };
    liveRecord: { filings12m: number; inUniverse: number; flaggedBefore: number };
  };
  phases: {
    asOf: string; eventsThrough: string; /** Last trading day in the price file; null = ranked on filings alone */ pricesThrough: string | null; /** Companies ranked with a price */ priced: number | null; prevQuarterEnd: string; counts: number[]; reliefOnly: number; /** Healthy with neither ratio tagged */ blind: number; /** Moved down into each phase since the quarter-end */ worse: number[];
    tests: { fifth_rate_pct: number[]; all_rate_pct: number; auc: number; /** Same test without stock prices */ auc_filings?: number; auc_ratio_score: number; companies: number }[];
  };
  record: RecordRow[];
}
export interface Radar { meta: Meta; companies: Company[]; filings: Filing[]; byCik: Map<string, Company>; filingsOf: Map<string, Filing[]> }

/* ---------------------------------------------------------------- labels */
export const BASE = '/trackers/distress-radar';
export const companyPath = (cik: string) => `${BASE}/company/${cik}`;
export const VERDICT: Record<Verdict, string> = {
  real_distress: 'Real distress', lme_or_restructuring_move: 'Restructuring move', watch: 'Watch', unclear: 'Unclear', likely_false_alarm: 'Likely false alarm',
};
export const TAG: Record<string, string> = {
  going_concern: 'Going concern', covenant_breach_or_waiver: 'Covenant breach or waiver', amend_and_extend: 'Amend and extend',
  sponsor_new_money: 'Sponsor new money', dip_or_chapter11: 'DIP or chapter 11', distressed_exchange: 'Distressed exchange', forbearance: 'Forbearance',
  rsa: 'RSA', asset_sale_for_liquidity: 'Asset sale for cash', missed_coupon: 'Missed coupon', non_pro_rata_exchange: 'Non-pro-rata exchange',
  uptier_priming: 'Uptier or priming', cro_appointment: 'CRO appointed', pari_plus: 'Pari plus', drop_down: 'Drop-down', double_dip: 'Double dip',
};
export const SIGNAL: Record<string, string> = {
  going_concern: 'Going concern language', '8k_credit_amendment': 'Credit amendment', '8k_3.01': 'Listing notice (3.01)', '8k_forbearance': 'Forbearance',
  nt_10q: 'Late 10-Q', nt_10k: 'Late 10-K', '8k_consent_solicitation': 'Consent solicitation', '8k_4.02': 'Restatement (4.02)',
  '8k_2.04': 'Default or acceleration (2.04)', '8k_1.03': 'Bankruptcy (1.03)', '8k_supplemental_indenture': 'Supplemental indenture',
  '8k_2.06': 'Impairment (2.06)', '8k_rsa': 'RSA', '8k_missed_payment': 'Missed payment', '8k_cro': 'CRO mention',
  '8k_restructuring_advisor': 'Restructuring adviser', t3: 'T-3 indenture', '8k_unrestricted_sub': 'Unrestricted subsidiary',
};
export const FLAG: Record<string, string> = {
  early_stage_going_concern: 'Going concern, little debt', spac_or_shell: 'SPAC or shell', exhibit_only_mention: 'Phrase only in an exhibit',
  routine_amendment: 'Routine amendment', going_concern_negated: 'Doubt was alleviated', fund_or_bdc: 'Fund or BDC', bid_price_only: 'Bid price only',
  acquired_delisting: 'Delisted after a merger', abs_vehicle: 'ABS vehicle', voluntary_listing_transfer: 'Chose to move exchange',
  regained_compliance: 'Regained compliance', impairment_only: 'Impairment only', existing_case_update: 'Update to an existing case', etf: 'ETF',
  holder_count_only: 'Holder count only', disputed_default: 'Default is disputed',
};
/** Index is the level. The rules live in levelOf() in scripts/build-radar-data.mjs; keep the two in step. */
export const LEVELS = [
  { name: 'No live signal', rule: 'Every scored filing in 90 days read as a likely false alarm, or there was none.', color: '#C9C2B4' },
  { name: 'Watch', rule: 'On the ratio watchlist, or a watch, unclear or low-confidence verdict in the last 90 days.', color: '#E3BDB3' },
  { name: 'Elevated', rule: 'One strong source: a distress verdict, a “Distressed” ratio flag, or a cluster of 8 or more.', color: '#D98484' },
  { name: 'Acute', rule: 'A distress verdict confirmed by the ratio watchlist or a cluster of 5 or more.', color: '#C8102E' },
  { name: 'Restructuring', rule: 'An exchange, forbearance, RSA or other restructuring move in the last 90 days.', color: '#8A1818' },
  { name: 'In court', rule: 'An Item 1.03 bankruptcy 8-K in the last 12 months. It can cover a subsidiary only.', color: '#141414' },
];

/** Index is the phase. The rules live in quant/scripts/build_radar_phases.py; keep the two in step. */
export const PHASES = [
  { name: 'Healthy', rule: 'None of the other rules fits.', next: 'became strained or worse', color: '#C9C2B4' },
  { name: 'Strained', rule: 'EBIT under 1× interest, or net debt over 6× EBITDA.', next: 'became distressed or worse', color: '#E3BDB3' },
  { name: 'Distressed', rule: 'A going-concern doubt or covenant relief in the last 15 months.', next: 'moved to restructuring or court', color: '#D98484' },
  { name: 'Restructuring', rule: 'Forbearance, a support agreement, missed interest or a default in the last 15 months.', next: 'filed for bankruptcy', color: '#8A1818' },
  { name: 'Court', rule: 'Filed for bankruptcy in the last 24 months, including companies that have since come out.', next: '', color: '#141414' },
];
export const phaseName = (p: Phase) => (p.relief ? 'Covenant relief' : PHASES[p.ph].name);
export const EVENT: Record<string, string> = {
  missed: 'Missed or deferred interest', default: 'Default or acceleration', forb: 'Forbearance', rsa: 'Support agreement', t3: 'T-3 indenture', gc: 'Going-concern doubt',
  covrel: 'Covenant relief', i301: 'Listing notice', nt: 'Late filing', i402: 'Restatement', i401: 'Auditor change', cro: 'CRO named', i205: 'Exit costs', i206: 'Impairment', court: 'Bankruptcy 8-K',
};
/** What put a company in its phase, in a few words. */
export const phaseWhy = (p: Phase) =>
  p.why ? `${EVENT[p.why.s]}, ${fmtDate(p.why.d, true)}`
    : [p.cov != null && p.cov < 1 && `EBIT ${fmtCoverage(p.cov)} interest`, p.lev != null && p.lev > 6 && (p.lev >= 999 ? 'EBITDA at or below zero' : `Net debt ${fmtLeverage(p.lev)} EBITDA`)].filter(Boolean).join(', ');

/** For tables that already show the ratios: the filing behind the phase, or recent warning filings. */
export const phaseSignals = (p: Phase) => (p.why ? phaseWhy(p) : p.sig.map(([k]) => EVENT[k]).slice(0, 3).join(', ') || 'None in 12 months');
/** Sentences are cut from the filing at a fixed length, so mark the cuts. */
export const excerpt = (t: string) => `${/^[a-z,;)]/.test(t) ? '…' : ''}${t}${/[.!?]$/.test(t) ? '' : '…'}`;

/* ------------------------------------------------------------ formatting */
const minus = (s: string) => s.replace('-', '−');
export const daysBefore = (iso: string, n: number) => new Date(Date.parse(iso) - n * 864e5).toISOString().slice(0, 10);
/** 'Dec 23', with the year when asked or when it isn't the feed's current year. */
export const fmtDate = (iso: string | null, year = false) =>
  iso ? new Date(`${iso.slice(0, 10)}T00:00:00Z`).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', ...(year ? { year: 'numeric' } : {}) }) : '';
export const fmtMoney = (m: number | null) =>
  m == null ? 'Not found' : m >= 1000 ? `$${(m / 1000).toFixed(1)}bn` : m >= 1 ? `$${Math.round(m)}m` : '<$1m';
/** Past 20× negative the figure only says EBIT is deeply negative against a small interest bill. */
export const fmtCoverage = (v: number | null) => (v == null ? 'n/a' : v < -20 ? 'below −20×' : v > 50 ? 'above 50×' : `${minus(v.toFixed(1))}×`);
export const fmtZ = (v: number | null) => (v == null ? 'n/a' : v < -20 ? 'below −20' : minus(v.toFixed(2)));
export const fmtLeverage = (v: number | null) => (v == null ? 'n/a' : v >= 999 ? 'EBITDA ≤ 0' : `${minus(v.toFixed(1))}×`);
export const fmtRunway = (v: number | null) => (v == null ? 'No cash burn' : v > 60 ? '60+ months' : v < 1 ? 'Under 1 month' : `${Math.round(v)} month${Math.round(v) === 1 ? '' : 's'}`);
export const fmtCount = (n: number) => n.toLocaleString('en-US');
export const fmtChange = (v: number) => (v > 0 ? `+${fmtCount(v)}%` : v <= -100 ? 'Down more than 99%' : `${minus(String(v))}%`);
export const edgarUrl = (cik: string) => `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&type=&dateb=&owner=include&count=40`;

/* --------------------------------------------------------------- loading */
const SHARDS = 32; // must match SHARDS in scripts/build-radar-data.mjs
const cache = new Map<string, Promise<unknown>>();
function load<T>(file: string): Promise<T> {
  let p = cache.get(file) as Promise<T> | undefined;
  if (!p) {
    p = fetch(`${import.meta.env.BASE_URL}radar/${file}`).then((r) => {
      if (!r.ok) throw new Error(`${file}: HTTP ${r.status}`);
      return r.json() as Promise<T>;
    });
    p.catch(() => cache.delete(file)); // let a later visit retry
    cache.set(file, p);
  }
  return p;
}

let ready: Radar | null = null;
async function loadRadar(): Promise<Radar> {
  if (ready) return ready;
  const [meta, companies, filings] = await Promise.all([load<Meta>('meta.json'), load<Company[]>('companies.json'), load<Filing[]>('filings.json')]);
  const filingsOf = new Map<string, Filing[]>();
  for (const f of filings) {
    const mine = filingsOf.get(f.c);
    if (mine) mine.push(f); else filingsOf.set(f.c, [f]);
  }
  ready = { meta, companies, filings, byCik: new Map(companies.map((c) => [c.c, c])), filingsOf };
  return ready;
}

export function useRadar(): { radar: Radar | null; failed: boolean } {
  const [radar, setRadar] = useState(ready);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    loadRadar().then((r) => live && setRadar(r), () => live && setFailed(true));
    return () => { live = false; };
  }, []);
  return { radar, failed };
}

/** Reasons, quotes and next checks for one company's filings, keyed by accession number. */
export function useFilingText(cik: string): { text: Record<string, FilingText> | null; failed: boolean } {
  const [state, setState] = useState<{ cik: string; text: Record<string, FilingText> | null; failed: boolean }>({ cik, text: null, failed: false });
  useEffect(() => {
    let live = true;
    load<Record<string, FilingText>>(`text-${String(Number(cik) % SHARDS).padStart(2, '0')}.json`).then(
      (text) => live && setState({ cik, text, failed: false }), () => live && setState({ cik, text: null, failed: true }));
    return () => { live = false; };
  }, [cik]);
  return state.cik === cik ? state : { text: null, failed: false };
}

/* ----------------------------------------------------------------- query */
export const LIST_KEYS = ['v', 't', 'tag', 'sig', 'ind', 'lv', 'xf', 'ph'] as const;
export type ListKey = (typeof LIST_KEYS)[number];
export type Query = Partial<Record<ListKey, string[]>> & {
  /** 'c' lists companies; the default lists filings */ g?: string; sort?: string; q?: string; /** Minimum debt, $m */ dmin?: string;
  /** Keep unknown debt */ unk?: string; /** Filed within N days */ days?: string; /** Minimum cluster */ smin?: string;
  /** Coverage below */ cov?: string; /** Z″ below */ z?: string; /** Runway below, months */ run?: string;
  /** Worst verdict in 90 days */ wv?: string; /** On the watchlist */ wl?: string; /** New to the watchlist */ nw?: string;
};
const SCALARS = ['g', 'sort', 'q', 'dmin', 'unk', 'days', 'smin', 'cov', 'z', 'run', 'wv', 'wl', 'nw'] as const;
export const isListKey = (k: string): k is ListKey => (LIST_KEYS as readonly string[]).includes(k);

export function readQuery(params: URLSearchParams): Query {
  const q: Query = {};
  for (const k of LIST_KEYS) { const v = params.get(k); if (v) q[k] = v.split('|'); }
  for (const k of SCALARS) { const v = params.get(k); if (v) q[k] = v; }
  return q;
}
export function writeQuery(q: Query): URLSearchParams {
  const p = new URLSearchParams();
  for (const k of LIST_KEYS) if (q[k]?.length) p.set(k, q[k].join('|'));
  for (const k of SCALARS) if (q[k]) p.set(k, q[k]);
  return p;
}
export const exploreLink = (q: Query) => { const s = writeQuery(q).toString(); return `${BASE}/explore${s ? `?${s}` : ''}`; };

export const PRESETS: { label: string; q: Query }[] = [
  { label: 'Strained, next to fall', q: { g: 'c', ph: ['1'], sort: 'phase' } },
  { label: 'Distressed, next to fall', q: { g: 'c', ph: ['2'], sort: 'phase' } },
  { label: 'In restructuring', q: { g: 'c', ph: ['3'], sort: 'phase' } },
  { label: 'Ratio watchlist', q: { g: 'c', wl: '1', sort: 'rank' } },
  { label: 'Missed coupons, last 30 days', q: { tag: ['missed_coupon'], days: '30' } },
  { label: 'Uptiers and drop-downs', q: { tag: ['uptier_priming', 'drop_down', 'double_dip', 'pari_plus'] } },
  { label: 'Going concern, debt over $100m', q: { tag: ['going_concern'], v: ['real_distress'], dmin: '100' } },
  { label: 'Pre-filing clusters', q: { g: 'c', smin: '8', lv: ['0', '1', '2', '3', '4'], sort: 'cluster' } },
  { label: 'Weak ratios and a distress verdict', q: { g: 'c', wv: 'real_distress', cov: '1' } },
];

const byDebt = (a: Company, b: Company) => (b.debt ?? -1) - (a.debt ?? -1);
export type Results = { kind: 'c'; rows: Company[]; hidden: number } | { kind: 'f'; rows: Filing[]; hidden: number };

export function runQuery({ meta, companies, filings, byCik, filingsOf }: Radar, q: Query): Results {
  const word = (q.q ?? '').trim().toLowerCase();
  const since = q.days ? daysBefore(meta.newest, +q.days) : '';
  const picks = (want: string[] | undefined, has: string[]) => !want?.length || want.some((x) => has.includes(x));
  const rowOk = (c: Company) => picks(q.ind, [c.ind]) && picks(q.lv, [String(c.lv)]) && picks(q.ph, c.p ? [String(c.p.ph)] : [])
    && (!q.smin || c.st >= +q.smin) && (!q.wl || !!c.ratio) && (!q.nw || !!c.ratio?.new)
    && (!q.cov || (c.ratio?.coverage != null && c.ratio.coverage < +q.cov)) && (!q.z || (c.ratio?.altman != null && c.ratio.altman < +q.z))
    && (!q.run || (c.ratio?.runwayMonths != null && c.ratio.runwayMonths < +q.run))
    && (!word || `${c.n} ${c.tk ?? ''} ${c.ind} ${c.sic ?? ''}`.toLowerCase().includes(word));
  const debtOk = (c: Company) => !q.dmin || (c.debt == null ? q.unk === '1' : c.debt >= +q.dmin);
  const filingOk = (f: Filing) => picks(q.v, [f.v]) && picks(q.t, [String(f.t)]) && picks(q.tag, f.g) && picks(q.sig, f.s)
    && !q.xf?.some((x) => f.r.includes(x)) && f.d >= since;

  if (q.g === 'c') {
    const byFiling = !!(q.v?.length || q.t?.length || q.tag?.length || q.sig?.length || q.xf?.length || q.days);
    const all = companies.filter((c) => rowOk(c) && (!q.wv || c.worst === q.wv) && (!byFiling || filingsOf.get(c.c)?.some(filingOk)));
    const rows = all.filter(debtOk);
    rows.sort(q.sort === 'debt' ? byDebt : q.sort === 'cluster' ? (a, b) => b.st - a.st || byDebt(a, b) : q.sort === 'name' ? (a, b) => a.n.localeCompare(b.n)
      : q.sort === 'phase' ? (a, b) => (b.p?.ph ?? -1) - (a.p?.ph ?? -1) || (a.p?.rank ?? 0) - (b.p?.rank ?? 0) || a.n.localeCompare(b.n)
      : q.sort === 'rank' ? (a, b) => (a.ratio?.rank ?? 1e9) - (b.ratio?.rank ?? 1e9) || byDebt(a, b) : (a, b) => b.lv - a.lv || byDebt(a, b));
    return { kind: 'c', rows, hidden: q.dmin && q.unk !== '1' ? all.filter((c) => c.debt == null).length : 0 };
  }
  const co = (f: Filing) => byCik.get(f.c)!;
  const all = filings.filter((f) => filingOk(f) && rowOk(co(f)));
  const rows = all.filter((f) => debtOk(co(f)));
  if (q.sort === 'debt') rows.sort((a, b) => byDebt(co(a), co(b)));
  else if (q.sort === 'cluster') rows.sort((a, b) => co(b).st - co(a).st || byDebt(co(a), co(b)));
  else if (q.sort === 'name') rows.sort((a, b) => co(a).n.localeCompare(co(b).n));
  return { kind: 'f', rows, hidden: q.dmin && q.unk !== '1' ? all.filter((f) => co(f).debt == null).length : 0 };
}
