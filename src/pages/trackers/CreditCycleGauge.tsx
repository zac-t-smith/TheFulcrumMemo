/**
 * /trackers/credit-cycle — the RX risk gauge.
 *
 * One reading, one chart: the out-of-sample Cycle Probability (odds that
 * business-loan charge-offs turn up within 12 months) colors the BAA spread
 * line, the way risk-colored price charts work. Every number on the page is
 * computed from src/data/rxRiskGauge.json (quant/scripts/build_rx_risk_gauge.py);
 * the research behind the choice of signal is quant/research/rx_risk_gauge_test.md.
 */
import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import { FONT_SANS, stressColor } from '@/components/fulcrum/chartUtils';
import gaugeData from '@/data/rxRiskGauge.json';
import { RiskGaugeChart, BAND_COLORS, bandOf, monthLabel, type GaugeRow } from '@/components/trackers/RiskGaugeChart';

interface LadderRow { band: string; months: number; onsetRate: number | null; onsetN: number; corbChg: number | null; corbN: number; ch11Fwd: number | null; ch11N: number }
interface GaugeData {
  asOf: string; baseRate: number; cuts: number[]; bandNames: string[]; auc: number; baaAuc: number; nLabeled: number;
  ladder: LadderRow[]; ebpLadder: { band: string; ch11Fwd: number | null; n: number }[];
  ch11Through: string; corbThrough: string;
  nowcast: { date: string; p: number; band: number; lo: number; hi: number; ebpMonth: string };
  trust: { eras: { era: string; months: number; upturns: number; auc: number | null }[]; aucLo: number; aucHi: number; upturnStarts: number; brierSkill: number }; latestBaa: { date: string; bps: number }; rows: GaugeRow[];
}
const D = gaugeData as unknown as GaugeData;

const card = { background: 'var(--paper-raised)', border: '1px solid var(--rule)' } as const;
const pct = (v: number) => `${Math.round(v * 100)}%`;
const ord = (n: number) => {
  const s = ['th', 'st', 'nd', 'rd'], v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
};

const MEANING = [
  'Charge-offs usually fell over the following year.',
  'Close to the long-run odds of a turn.',
  'The band most often followed by the start of an upturn.',
  'Charge-offs rose on average, but many of these months sit inside an upturn already under way.',
];

const CreditCycleGauge = () => {
  const [lower, setLower] = useState<'corb' | 'ch11'>('corb');
  const rows = D.rows;
  const last = rows[rows.length - 1];
  const band = bandOf(last.p ?? 0, D.cuts);

  const k = useMemo(() => {
    const ch = rows.slice(-12).map(r => r.ch11).filter((v): v is number => v != null);
    const chPrev = rows.slice(-24, -12).map(r => r.ch11).filter((v): v is number => v != null);
    // Longest stretch since 2021 where the gauge read Elevated or High.
    let run = 0, best = 0, bestEnd = '', runStart = '', bestStart = '';
    rows.forEach(r => {
      if (r.m < '2021-01' || r.p == null) return;
      if (bandOf(r.p, D.cuts) >= 2) {
        if (run === 0) runStart = r.m;
        run += 1;
        if (run > best) { best = run; bestEnd = r.m; bestStart = runStart; }
      } else run = 0;
    });
    const corbAt = (m: string) => rows.find(r => r.m === m)?.corb ?? null;
    const minBaa = Math.min(...rows.filter(r => r.m >= '2021-01' && r.baa != null).map(r => r.baa as number));
    return {
      ch12: ch.reduce((a, b) => a + b, 0), chPrev: chPrev.reduce((a, b) => a + b, 0),
      redRun: best, redRunEnd: bestEnd, redRunStart: bestStart, minBaa,
      corbStart: corbAt(bestStart), corbNow: last.corb,
    };
  }, [rows, last]);

  return (
    <PageLayout
      title="Credit-cycle risk gauge"
      description="A tested, out-of-sample gauge of whether corporate defaults are about to turn up, drawn as a risk-colored chart of credit spreads since 2000."
    >
      <div className="t-caption mb-4">
        <Link to="/trackers" style={{ color: 'var(--ink-muted)' }}>Trackers</Link> / Credit cycle
      </div>
      <PageHeader
        kicker={`Tracker · FRED and EDGAR, updated monthly · through ${monthLabel(D.asOf)}`}
        title="Is the default cycle about to turn?"
        dek={
          <>
            The gauge reads <b style={{ color: BAND_COLORS[band] }}>{D.bandNames[band]}</b>: a {pct(last.p ?? 0)} chance
            that business-loan charge-offs turn up within a year, against {pct(D.baseRate)} in an average month. It is built from
            the bond-market risk premium and the yield curve, not from spreads, because spreads move with defaults rather than ahead of them.
            {' '}That is the month-end reading for {monthLabel(D.asOf)}. With every input published by {D.nowcast.date}, the same model
            reads <b style={{ color: BAND_COLORS[D.nowcast.band] }}>{pct(D.nowcast.p)}</b> ({D.bandNames[D.nowcast.band]}), with a 5 to 95 percent
            range of {pct(D.nowcast.lo)} to {pct(D.nowcast.hi)}.
          </>
        }
      />

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 mb-8" style={{ borderTop: '2px solid var(--ink)' }}>
        {[
          [pct(last.p ?? 0), `odds charge-offs turn up within 12 months (${D.bandNames[band]})`, BAND_COLORS[band]],
          [pct(D.baseRate), 'the same odds in an average month since 2000', 'var(--ink)'],
          [last.ebp != null ? ord(Math.round(last.ebp * 100)) : '–', 'percentile of the bond risk premium against its history', 'var(--ink)'],
          [String(k.ch12), `public Chapter 11 filings in the 12 months to ${monthLabel(last.m)} (${k.chPrev} the year before)`, 'var(--ink)'],
        ].map(([v, l, c], i) => (
          <div key={i} className="py-3 pr-4" style={{ borderBottom: '1px solid var(--rule)' }}>
            <div className="t-h1" style={{ color: c, fontVariantNumeric: 'tabular-nums' }}>{v}</div>
            <div className="t-caption">{l}</div>
          </div>
        ))}
      </div>

      {/* Chart */}
      <section className="mb-12">
        <h2 className="t-h2 mb-2">Red came before the defaults, even when spreads looked calm</h2>
        <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
          Each month of the spread line takes the gauge's color for that month. Since 2021 the gauge spent {k.redRun} straight
          months in Elevated or High ({monthLabel(k.redRunStart)} to {monthLabel(k.redRunEnd)}) while the spread sat as low
          as {k.minBaa} bps.{k.corbStart != null && k.corbNow != null && (
            <> Charge-offs went from {k.corbStart.toFixed(2)}% to {k.corbNow.toFixed(2)}% over that time and since.</>
          )} Hover or tap for any month.
        </p>
        <div className="p-4" style={card}>
          <div className="flex flex-wrap gap-2 mb-3" role="tablist" aria-label="Lower panel">
            {([['corb', 'Charge-off rate'], ['ch11', 'Public Chapter 11 filings']] as const).map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={lower === key}
                onClick={() => setLower(key)}
                className="t-small px-3"
                style={{
                  minHeight: 36, border: '1px solid var(--ink)', fontWeight: 600,
                  background: lower === key ? 'var(--ink)' : 'transparent',
                  color: lower === key ? 'var(--paper)' : 'var(--ink)',
                }}
              >
                {label}
              </button>
            ))}
          </div>
          <RiskGaugeChart rows={rows} cuts={D.cuts} bandNames={D.bandNames} lower={lower} />
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-3 t-caption sm:hidden">
            {D.bandNames.map((n, i) => (
              <span key={n}><span style={{ display: 'inline-block', width: 10, height: 10, background: BAND_COLORS[i], marginRight: 6 }} />{n}</span>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2 mt-3 t-caption">
            <span>Bond premium strip:</span>
            {[5, 30, 50, 70, 85, 95].map(p => (
              <span key={p} style={{ display: 'inline-block', width: 22, height: 10, background: stressColor(p, 1) }} />
            ))}
            <span>low to high percentile</span>
          </div>
        </div>
      </section>

      {/* Ladder */}
      <section className="mb-12">
        <h2 className="t-h2 mb-2">What happened next, by band</h2>
        <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
          Every month since 2000, scored by a model that only saw data published by then. The gauge ranks the next year's
          charge-off upturns with an AUC of {D.auc.toFixed(2)} (0.5 is a coin flip) across {D.nLabeled} scored months.
        </p>
        <div className="overflow-x-auto" style={card}>
          <table className="w-full t-small" style={{ borderCollapse: 'collapse', fontVariantNumeric: 'tabular-nums' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid var(--ink)', textAlign: 'left' }}>
                <th className="p-3">Band</th>
                <th className="p-3">Odds</th>
                <th className="p-3">Months</th>
                <th className="p-3">Change in charge-off rate, next 12m</th>
                <th className="p-3">Share that saw an upturn start</th>
                <th className="p-3">What it has meant</th>
              </tr>
            </thead>
            <tbody>
              {D.ladder.map((l, i) => {
                const lo = i === 0 ? 0 : D.cuts[i - 1];
                const hi = D.cuts[i];
                return (
                  <tr key={l.band} style={{ borderBottom: '1px solid var(--rule)', background: i === band ? 'rgba(200,16,46,0.05)' : undefined }}>
                    <td className="p-3" style={{ fontWeight: 600 }}>
                      <span style={{ display: 'inline-block', width: 10, height: 10, background: BAND_COLORS[i], marginRight: 8 }} />
                      {l.band}{i === band ? ' (now)' : ''}
                    </td>
                    <td className="p-3">{hi != null ? `${pct(lo)}–${pct(hi)}` : `${pct(lo)}+`}</td>
                    <td className="p-3">{l.months}</td>
                    <td className="p-3">{l.corbChg == null ? '–' : `${l.corbChg > 0 ? '+' : ''}${l.corbChg.toFixed(2)} pp`}</td>
                    <td className="p-3">{l.onsetRate == null ? '–' : `${pct(l.onsetRate)} of ${l.onsetN}`}</td>
                    <td className="p-3" style={{ color: 'var(--ink-muted)' }}>{MEANING[i]}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="t-caption mt-3">
          "Upturn" means the charge-off rate rises at least 0.25 points over the next 12 months. Months already inside a rising run
          are left out of that column, which is why High shows fewer scored months: long High stretches tend to sit inside the upturn they called.
        </p>
      </section>

      {/* Bankruptcies */}
      <section className="mb-12">
        <h2 className="t-h2 mb-2">For bankruptcies, watch the bond premium</h2>
        <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
          The gauge is tuned to bank-loan losses. Public Chapter 11 filings track the bond risk premium more closely: the
          higher its percentile, the more filings in the following year. Average public Chapter 11 filings in the next 12 months, by bond premium quartile, 2012 onward:
        </p>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          {D.ebpLadder.map((e, i) => (
            <div key={e.band} className="p-4" style={{ ...card, borderTop: `3px solid ${stressColor([10, 45, 70, 95][i], 1)}` }}>
              <div className="t-h2" style={{ fontVariantNumeric: 'tabular-nums' }}>{e.ch11Fwd == null ? '–' : Math.round(e.ch11Fwd)}</div>
              <div className="t-caption">{e.band}{last.ebp != null && Math.min(3, Math.floor(last.ebp * 4)) === i ? ' (now)' : ''} · {e.n} months</div>
            </div>
          ))}
        </div>
      </section>

      {/* Method */}
      <section className="mb-12" id="method">
        <h2 className="t-h2 mb-4">How it is built, and what to be careful of</h2>
        <div className="grid gap-3">
          {[
            ['The reading', `A logistic model of two inputs: the Excess Bond Premium (the part of corporate bond spreads not explained by expected defaults, from the Federal Reserve) and the lowest 10-year minus 3-month Treasury spread of the past 18 months. Each month it is refit only on outcomes that were already known, with publication lags applied, so every point on the chart is out of sample.`],
            ['The bands', `Cut at multiples of the ${pct(D.baseRate)} base rate: Low under half of it, Moderate up to 1.5 times, Elevated up to 3 times, High above 3 times (${D.cuts.map(c => pct(c)).join(', ')}).`],
            ['Why not spreads', `We tested the BAA spread percentile, the core of the old Fulcrum Index, on the same months. It scored an AUC of ${D.baaAuc.toFixed(2)} on charge-off upturns: spreads widen when defaults are already arriving. They stay on the chart as the line, so you can see the gauge turn red while they are still calm.`],
            ['How far to trust it', `Treat the number as a ranking, not a calibrated probability. The whole test rests on ${D.trust.upturnStarts} separate upturns since 2000. Resampling by year puts the AUC anywhere from ${D.trust.aucLo.toFixed(2)} to ${D.trust.aucHi.toFixed(2)}. By period it scored ${D.trust.eras.map(e => `${e.auc == null ? 'n/a' : e.auc.toFixed(2)} in ${e.era} (${e.upturns} upturn months of ${e.months})`).join(', ')}. The post-2020 score is the weak point and it cannot be read cleanly: only two months since 2020 count as the start of an upturn, because charge-offs rose slowly through the long red stretch and the 12-month test mostly did not fire. That makes the gauge early by years, not obviously wrong, but the test cannot tell the two apart. Its squared error is also worse than quoting the base rate every month (skill ${D.trust.brierSkill.toFixed(2)}), because it reads very high for as long as the curve has recently been inverted. Use the band and the direction of travel, not the decimal.`],
            ['Month-end and nowcast', `The chart and the headline use month-end values and wait 31 days for each Excess Bond Premium print, so they trail by one to two months. The nowcast uses the ${monthLabel(D.nowcast.ebpMonth)} premium and the curve to ${D.nowcast.date}, with the model fit on all outcomes known today.`],
            ['Caveats', `Charge-offs on bank business loans (FRED) through ${monthLabel(D.corbThrough)} stand in for corporate defaults; they are not a bond default rate. The Chapter 11 count is our own EDGAR record of 8-K bankruptcy filings since 2012, one case per company per year, so it covers only three default waves. Twelve-month windows overlap, so the real sample is far smaller than the month count. The gauge missed the 2016 energy wave, which ran through bonds more than bank loans.`],
          ].map(([h, b]) => (
            <div key={h} className="p-4" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
              <div className="t-h4 mb-1">{h}</div>
              <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>{b}</p>
            </div>
          ))}
        </div>
        <p className="t-caption mt-4" style={{ fontFamily: FONT_SANS }}>
          Sources: Federal Reserve Board (Excess Bond Premium), FRED (BAA10Y, T10Y3M, CORBLACBS), SEC EDGAR 8-K Item 1.03.
          Spread last {D.latestBaa.bps} bps on {D.latestBaa.date}. Model and backtest by The Fulcrum Memo; code in quant/scripts.
          The full credit dashboard, with the sector heat map and capital-structure panels, is still on the{' '}
          <Link to="/fulcrum-index" style={{ color: 'var(--red)' }}>Fulcrum Index page</Link>.
        </p>
      </section>
    </PageLayout>
  );
};

export default CreditCycleGauge;
