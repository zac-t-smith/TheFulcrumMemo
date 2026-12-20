/**
 * /trackers/distress-radar — the EDGAR Distress Radar, live.
 *
 * Data: src/data/distressRadar.json, written weekly by
 * quant/scripts/build_distress_watchlist.py (.github/workflows/
 * distress-radar-live.yml). Every number on the page comes from that file,
 * including the backtest stats, which the script parses from
 * quant/research/distress_backtest.md.
 */

import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import radar from '@/data/distressRadar.json';

interface WatchRow {
  cik: string; name: string; tickers: string[]; sector: string; score: number; pctl: number;
  tier: string | null; new: boolean; altman: number | null; coverage: number | null;
  netLeverage: number | null; runwayMonths: number | null; totalDebtM: number | null;
  maturities24mM: number | null; lastFiled: string;
  clock?: number | null; clockFlags?: string[]; clockMeasured?: number | null;
}
interface Filing {
  date: string; name: string; cik: string; chapter: string; url: string;
  inUniverse: boolean; status?: 'flagged' | 'scored' | 'missing' | 'outside'; flaggedBefore: boolean; firstFlag: string | null; leadMonths: number | null;
}
interface Radar {
  asOf: string | null; generatedAt: string | null; universe: number; scored: number; flagged: number;
  newThisQuarter: number; prevQuarterEnd: string | null;
  backtest: { auc_12m?: number; lift_12m?: number; auc_6m?: number; lift_6m?: number; top_decile_precision_12m_pct?: number; base_rate_12m_pct?: number };
  liveRecord: { filings12m: number; inUniverse: number; flaggedBefore: number };
  clock?: {
    flags?: string[]; lateThreshold?: number; rate12LatePct?: number; rate12OtherPct?: number;
    rate24LatePct?: number | null; rate24OtherPct?: number; nLate?: number; nOther?: number; aucWatchlist?: number | null;
  };
  lateStage?: number;
  watchlist: WatchRow[]; recentFilings: Filing[];
}
const R = radar as unknown as Radar;

const fmtDate = (d: string | null) => {
  if (!d) return '';
  const [y, m, day] = d.slice(0, 10).split('-').map(Number);
  return new Date(y, m - 1, day).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
};
const x = (v: number | null, digits = 1, suffix = '×') => (v == null ? '—' : `${v.toFixed(digits)}${suffix}`);
const money = (m: number | null) => (m == null ? '—' : m >= 1000 ? `$${(m / 1000).toFixed(1)}bn` : `$${Math.round(m)}m`);
const CHAPTER: Record<string, string> = { chapter_11: 'Ch. 11', chapter_15: 'Ch. 15', chapter_7: 'Ch. 7' };

const CK = R.clock ?? {};
const LATE = CK.lateThreshold ?? 3;
const N_FLAGS = CK.flags?.length ?? 5;
const hasClock = R.watchlist.some(w => w.clock != null);

/** Five pips, one per clock flag; filled = on. Red once the count reaches the late-stage threshold. */
const ClockPips = ({ n, flags, measured }: { n: number; flags: string[]; measured?: number | null }) => {
  const late = n >= LATE;
  const miss = measured != null && measured < N_FLAGS ? ` (${N_FLAGS - measured} could not be measured from its filings)` : '';
  const label = (n === 0 ? 'No clock flags on' : `${n} of ${N_FLAGS} clock flags on: ${flags.join('; ')}`) + miss;
  return (
    <span role="img" aria-label={label} title={label} style={{ display: 'inline-flex', gap: 3, alignItems: 'center', whiteSpace: 'nowrap' }}>
      {Array.from({ length: N_FLAGS }, (_, i) => (
        <span key={i} aria-hidden="true" style={{
          width: 8, height: 8, borderRadius: 8, display: 'inline-block',
          background: i < n ? (late ? 'var(--red)' : 'var(--ink)') : 'transparent',
          border: `1px solid ${i < n ? (late ? 'var(--red)' : 'var(--ink)') : 'var(--ink-muted)'}`,
        }} />
      ))}
      <span className="ml-1" style={{ color: late ? 'var(--red)' : 'var(--ink-muted)', fontWeight: late ? 700 : 400 }}>{n}/{N_FLAGS}</span>
    </span>
  );
};

const card = { background: 'var(--paper-raised)', border: '1px solid var(--rule)' } as const;
const th = 't-caption text-left py-2 pr-3 font-semibold';
const td = 'py-2 pr-3 align-top';

const DistressRadar = () => {
  const [q, setQ] = useState('');
  const [showAll, setShowAll] = useState(false);
  const [onlyNew, setOnlyNew] = useState(false);
  const [onlyLate, setOnlyLate] = useState(false);
  const live = R.watchlist.length > 0;
  const bt = R.backtest;

  const rows = useMemo(() => {
    const s = q.trim().toLowerCase();
    let out = R.watchlist.filter(w => (!onlyNew || w.new) && (!onlyLate || (w.clock ?? 0) >= LATE));
    if (s) out = out.filter(w => w.name.toLowerCase().includes(s) || w.tickers.some(t => t.toLowerCase().includes(s)) || w.sector.toLowerCase().includes(s));
    return showAll || s || onlyLate ? out : out.slice(0, 25);
  }, [q, showAll, onlyNew, onlyLate]);

  const rec = R.liveRecord;
  const recPct = rec.inUniverse ? Math.round((100 * rec.flaggedBefore) / rec.inUniverse) : null;

  return (
    <PageLayout
      title="Distress Radar"
      description="A weekly screen of US public companies with $250m+ of debt, ranked by a backtested distress score built from SEC filings."
    >
      <div className="t-caption mb-4">
        <Link to="/trackers" style={{ color: 'var(--ink-muted)' }}>Trackers</Link> / Distress Radar
      </div>
      <PageHeader
        kicker={`Tracker · SEC EDGAR, updated weekly${R.asOf ? ` · as of ${fmtDate(R.asOf)}` : ''}`}
        title="The Distress Radar: who the filings say is running out of room."
        dek={
          <>
            Every week the Radar scores each non-financial US filer with $250m or more of debt on three numbers from
            its own SEC filings: Altman Z″, interest coverage and net leverage. The top tenth makes the watchlist.
            {bt.lift_12m != null && (
              <> In the 2017–2026 backtest, a company on the list was <b>{bt.lift_12m.toFixed(1)}×</b> as likely
              as the average to file for bankruptcy within 12 months.</>
            )}
          </>
        }
      />

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 mb-8" style={{ borderTop: '2px solid var(--ink)' }}>
        {[
          [live ? R.flagged : '—', `companies on the watchlist, out of ${R.scored.toLocaleString()} scored`],
          [live ? R.newThisQuarter : '—', `new since ${R.prevQuarterEnd ? fmtDate(R.prevQuarterEnd) : 'last quarter-end'}`],
          [bt.auc_12m != null ? bt.auc_12m.toFixed(2) : '—', 'backtest AUC, 12 months ahead (0.5 = coin flip)'],
          [recPct != null ? `${rec.flaggedBefore}/${rec.inUniverse}` : '—', 'scored companies that filed in the last 12 months and were on the list beforehand'],
        ].map(([v, l], i) => (
          <div key={i} className="py-3 pr-4" style={{ borderBottom: '1px solid var(--rule)' }}>
            <div className="t-h1" style={{ color: i === 3 ? 'var(--red)' : 'var(--ink)', fontVariantNumeric: 'tabular-nums' }}>{v}</div>
            <div className="t-caption">{l}</div>
          </div>
        ))}
      </div>

      {!live && (
        <div className="p-5 mb-10" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
          <div className="t-h4 mb-1">The first live run hasn't finished yet</div>
          <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>
            The weekly job downloads SEC's full XBRL archive, scores every eligible filer and publishes the list here.
          </p>
        </div>
      )}

      {/* Watchlist */}
      {live && (
        <section className="mb-12">
          <h2 className="t-h2 mb-2">The watchlist</h2>
          <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
            Ranked by the combined score. <b style={{ color: 'var(--red)' }}>Distressed</b> means interest coverage below 1×
            and less than 12 months of cash runway. <b>Stressed</b> means Altman Z″ in the worst 5% of the universe.
            Search by name, ticker or industry.
          </p>
          {hasClock && (
            <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
              The score says who is stressed. The <b style={{ color: 'var(--ink)' }}>clock</b> says how late it looks:
              it counts {N_FLAGS} balance-sheet warnings that become more common as a filing approaches
              ({(CK.flags ?? []).map(f => f.charAt(0).toLowerCase() + f.slice(1)).join('; ')}).
              {CK.rate12LatePct != null && CK.rate12OtherPct != null && (
                <> In the backtest, watchlist companies with {LATE} or more on filed within 12 months{' '}
                <b style={{ color: 'var(--red)' }}>{CK.rate12LatePct.toFixed(1)}%</b> of the time, against{' '}
                {CK.rate12OtherPct.toFixed(1)}% for the rest of the list. Below {LATE}, the count did not separate filers
                from survivors, so read it as a late-stage marker and not a ranking.</>
              )}
              {R.lateStage != null && <> <b style={{ color: 'var(--ink)' }}>{R.lateStage}</b> of today's {R.flagged} are at {LATE} or more.</>}
            </p>
          )}
          <div className="flex flex-wrap gap-3 items-center mb-3">
            <input
              value={q} onChange={e => setQ(e.target.value)} placeholder="Search name, ticker, industry"
              aria-label="Search the watchlist"
              className="t-small px-3" style={{ minHeight: 40, border: '1px solid var(--ink)', background: 'var(--paper-raised)', minWidth: 260 }}
            />
            <label className="t-small flex items-center gap-2" style={{ cursor: 'pointer' }}>
              <input type="checkbox" checked={onlyNew} onChange={e => setOnlyNew(e.target.checked)} style={{ width: 18, height: 18, accentColor: '#c8102e' }} />
              New this quarter only
            </label>
            {hasClock && (
              <label className="t-small flex items-center gap-2" style={{ cursor: 'pointer' }}>
                <input type="checkbox" checked={onlyLate} onChange={e => setOnlyLate(e.target.checked)} style={{ width: 18, height: 18, accentColor: '#c8102e' }} />
                Late-stage only ({LATE}+ clock flags)
              </label>
            )}
          </div>
          <div className="overflow-x-auto" style={card}>
            <table className="w-full t-small" style={{ borderCollapse: 'collapse', minWidth: 900 }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--ink)' }}>
                  <th className={`${th} pl-3`}>#</th>
                  <th className={th}>Company</th>
                  <th className={th}>Flag</th>
                  {hasClock && <th className={th}>Clock</th>}
                  <th className={`${th} text-right`}>Score</th>
                  <th className={`${th} text-right`}>Altman Z″</th>
                  <th className={`${th} text-right`}>EBIT / interest</th>
                  <th className={`${th} text-right`}>Net debt / EBITDA</th>
                  <th className={`${th} text-right`}>Runway</th>
                  <th className={`${th} text-right`}>Debt</th>
                  <th className={`${th} text-right`}>Due in 24m</th>
                </tr>
              </thead>
              <tbody style={{ fontVariantNumeric: 'tabular-nums' }}>
                {rows.map((w) => (
                  <tr key={w.cik} style={{ borderBottom: '1px solid var(--rule)' }}>
                    <td className={`${td} pl-3`} style={{ color: 'var(--ink-muted)' }}>{R.watchlist.indexOf(w) + 1}</td>
                    <td className={td}>
                      <a href={`https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${w.cik}&type=10-&dateb=&owner=include&count=40`}
                        target="_blank" rel="noopener noreferrer" style={{ color: 'var(--ink)', fontWeight: 600 }}>
                        {w.name}
                      </a>
                      {w.tickers.length > 0 && <span style={{ color: 'var(--ink-muted)' }}> · {w.tickers.join(', ')}</span>}
                      {w.new && <span className="t-caption ml-2" style={{ color: 'var(--red)', fontWeight: 700 }}>NEW</span>}
                      <div className="t-caption">{w.sector} · last filed {fmtDate(w.lastFiled)}</div>
                      {(w.clock ?? 0) >= LATE && (w.clockFlags?.length ?? 0) > 0 && (
                        <div className="t-caption" style={{ color: 'var(--red)' }}>{w.clockFlags!.join(' · ')}</div>
                      )}
                    </td>
                    <td className={td} style={{ color: w.tier === 'Distressed' ? 'var(--red)' : 'var(--ink)', fontWeight: 600 }}>{w.tier ?? ''}</td>
                    {hasClock && <td className={td}>{w.clock == null ? '—' : <ClockPips n={w.clock} flags={w.clockFlags ?? []} measured={w.clockMeasured} />}</td>}
                    <td className={`${td} text-right`}>{(w.score * 100).toFixed(0)}</td>
                    <td className={`${td} text-right`}>{x(w.altman, 2, '')}</td>
                    <td className={`${td} text-right`}>{x(w.coverage)}</td>
                    <td className={`${td} text-right`}>{w.netLeverage != null && w.netLeverage >= 999 ? 'EBITDA ≤ 0' : x(w.netLeverage)}</td>
                    <td className={`${td} text-right`}>{w.runwayMonths == null ? '—' : w.runwayMonths > 60 ? '60m+' : `${Math.round(w.runwayMonths)}m`}</td>
                    <td className={`${td} text-right`}>{money(w.totalDebtM)}</td>
                    <td className={`${td} text-right`}>{money(w.maturities24mM)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!q && !showAll && R.watchlist.length > 25 && (
            <button onClick={() => setShowAll(true)} className="t-small mt-3 px-4" style={{ minHeight: 40, border: '1px solid var(--ink)', fontWeight: 600 }}>
              Show all {R.watchlist.length}
            </button>
          )}
        </section>
      )}

      {/* Live record */}
      {R.recentFilings.length > 0 && (
        <section className="mb-12">
          <h2 className="t-h2 mb-2">The live record: was it on the list before it filed?</h2>
          <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
            Every company that filed a bankruptcy 8-K (Item 1.03) in the last 12 months, checked against the Radar's
            quarter-end lists from the 13 months before its first filing. Companies the Radar never scored are in grey:
            under $250m of debt or liabilities, banks and REITs, or a missing EBIT, interest or D&amp;A figure in XBRL.
          </p>
          <div className="overflow-x-auto" style={card}>
            <table className="w-full t-small" style={{ borderCollapse: 'collapse', minWidth: 640 }}>
              <thead>
                <tr style={{ borderBottom: '1px solid var(--ink)' }}>
                  <th className={`${th} pl-3`}>Filed</th><th className={th}>Company</th><th className={th}>Type</th><th className={th}>On the list before?</th>
                </tr>
              </thead>
              <tbody>
                {R.recentFilings.map(f => (
                  <tr key={f.cik + f.date} style={{ borderBottom: '1px solid var(--rule)', color: f.inUniverse ? 'var(--ink)' : 'var(--ink-muted)' }}>
                    <td className={`${td} pl-3`} style={{ whiteSpace: 'nowrap' }}>{fmtDate(f.date)}</td>
                    <td className={td}><a href={f.url} target="_blank" rel="noopener noreferrer" style={{ color: 'inherit' }}>{f.name}</a></td>
                    <td className={td}>{CHAPTER[f.chapter] ?? f.chapter}</td>
                    <td className={td} style={{ fontWeight: f.flaggedBefore ? 700 : 400, color: f.flaggedBefore ? 'var(--red)' : undefined }}>
                      {f.flaggedBefore ? `Yes, from ${fmtDate(f.firstFlag)} (${f.leadMonths} months ahead)`
                        : f.inUniverse ? 'No, scored but not in the top tenth'
                        : f.status === 'missing' ? 'Not scored: a needed figure is missing from its XBRL'
                        : 'Outside the universe'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Method */}
      <section className="mb-12">
        <h2 className="t-h2 mb-4">How it works, and what to be careful of</h2>
        <div className="grid gap-3">
          {[
            ['Universe', 'US SEC filers outside banks, insurers, lenders and REITs (SIC 6000–6499 and 6798) with at least $250m of debt or liabilities, and an XBRL filing in the last 7 months. Companies already in a bankruptcy case are removed for 24 months.'],
            ['Score', 'The average of three percentile ranks within the universe: Altman Z″ (lower is worse), EBIT ÷ interest expense (lower is worse) and net debt ÷ EBITDA (higher is worse; negative EBITDA with net debt counts as the worst). It is not fitted to past defaults, so there is nothing to overfit.'],
            ['Point in time', 'Only facts filed on or before the as-of date are used, the same rule as the backtest, so the live list sees exactly what an analyst could have seen that day.'],
            ['Backtest', bt.auc_12m != null
              ? `Quarterly, 2017–2026, against EDGAR Item 1.03 filings. AUC ${bt.auc_12m.toFixed(3)} at 12 months and ${bt.auc_6m?.toFixed(3)} at 6 months. The top decile filed at ${bt.top_decile_precision_12m_pct?.toFixed(2)}% a year against a ${bt.base_rate_12m_pct?.toFixed(2)}% base rate (${bt.lift_12m?.toFixed(1)}× lift).`
              : 'See quant/research/distress_backtest.md.'],
            ...(CK.rate12LatePct != null ? [['Filing clock',
              `A count of ${N_FLAGS} flags from the same filings: ${(CK.flags ?? []).join('; ')}. They were chosen because, across 199 past filers, each became more common in the three years before the petition, while interest coverage below 1× was already present three years out and does not help with timing. Tested on watchlist company-quarters from 2017: ${CK.rate12LatePct.toFixed(1)}% of those with ${LATE} or more flags filed within 12 months (${CK.nLate?.toLocaleString()} quarters) against ${CK.rate12OtherPct?.toFixed(1)}% for the rest (${CK.nOther?.toLocaleString()})${CK.rate24LatePct != null ? `, and ${CK.rate24LatePct.toFixed(1)}% against ${CK.rate24OtherPct?.toFixed(1)}% within 24 months` : ''}. The flags were picked on the same history they are tested on, the edge was weaker in 2017–2020 than since 2021, and as a ranking inside the watchlist the count is barely better than chance (AUC ${CK.aucWatchlist?.toFixed(2)}). Use ${LATE}+ as a marker, nothing finer. Not every company tags every input, so a flag that cannot be measured counts as off; hover the dots to see how many were measurable.`]] : []),
            ['Caveats', 'This is a screen, not a forecast or investment advice. Most companies on the list will not file: even a 6× lift on a base rate under 1% means the large majority survive. Annual flow figures can be up to a year stale, holding-company structures and recent refinancings are invisible to it, and XBRL tagging errors happen. Read the filings before drawing a conclusion about any name.'],
          ].map(([h, b]) => (
            <div key={h} className="p-4" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
              <div className="t-h4 mb-1">{h}</div>
              <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>{b}</p>
            </div>
          ))}
        </div>
        <p className="t-caption mt-4">
          Source: SEC EDGAR XBRL company facts and 8-K full-text search. Scored by The Fulcrum Memo
          {R.generatedAt ? `; generated ${fmtDate(R.generatedAt)}` : ''}.
        </p>
      </section>
    </PageLayout>
  );
};

export default DistressRadar;
