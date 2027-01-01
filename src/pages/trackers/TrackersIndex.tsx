import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import trackerData from '@/data/datacenterTracker.json';
import gaugeData from '@/data/rxRiskGauge.json';

/**
 * /trackers — live alternative-data trackers. Each one measures a physical
 * fact (land cleared, ships through a strait, planes flying) that moves
 * before the credit numbers do. Each refreshes from a GitHub Action.
 */
const lastMonth = (() => {
  const rows = (trackerData as Record<string, { rows: { m: string }[] }>).monarch.rows;
  const m = rows[rows.length - 1].m;
  return new Date(+m.slice(0, 4), +m.slice(5) - 1, 15).toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
})();

const gauge = (() => {
  const g = gaugeData as { asOf: string; cuts: number[]; bandNames: string[]; rows: { p: number | null }[] };
  const p = g.rows[g.rows.length - 1].p ?? 0;
  const band = g.bandNames[g.cuts.filter(c => p >= c).length];
  const asOf = new Date(+g.asOf.slice(0, 4), +g.asOf.slice(5) - 1, 15).toLocaleDateString('en-US', { month: 'short', year: 'numeric' });
  return { p: Math.round(p * 100), band, asOf };
})();

const TRACKERS = [
  {
    kicker: 'SEC EDGAR · filings daily, ratios weekly',
    title: 'Distress Radar',
    summary: 'Every non-financial US filer with $250m+ of debt, scored each week on Altman Z\u2033, interest coverage and net leverage from its own filings. The top tenth is the watchlist. New distress filings are read and tagged daily, with a page for every company.',
    to: '/trackers/distress-radar',
    cta: 'Open the Radar →',
  },
  {
    kicker: `FRED + EDGAR · monthly · ${gauge.band} (${gauge.p}%) in ${gauge.asOf}`,
    title: 'Credit-cycle risk gauge',
    summary: 'Odds that corporate loan losses turn up within a year, tested month by month since 2000 and drawn over the credit spread. It turned red in late 2022 and stayed red while spreads tightened, and charge-offs then climbed.',
    to: '/trackers/credit-cycle',
    cta: 'Open the gauge →',
  },
  {
    kicker: `Sentinel-2 · weekly · through ${lastMonth}`,
    title: 'AI data-center build tracker',
    summary: 'Hectares cleared and roofed each month at Nscale Monarch, Meta Hyperion and Stargate Abilene, measured from free 10 m satellite imagery. Monarch\'s clearing slowed months before Nscale paused it for lack of financing.',
    to: '/trackers/data-centers',
    cta: 'Open the tracker →',
  },
  {
    kicker: 'IMF PortWatch · daily',
    title: 'Strait of Hormuz transits',
    summary: 'Ships through the strait per day from AIS data, against the 2025 baseline. The ground truth for whether Hormuz is open, independent of ceasefire headlines.',
    to: '/trackers/hormuz',
    cta: 'Open the tracker →',
  },
  {
    kicker: 'CBP + Coast Guard · monthly and twice daily',
    title: 'Cuba migration',
    summary: 'Cuban nationals met by U.S. border agents each month, and every Coast Guard repatriation release. The early warning for a boat exodus after the December 28 strike on Havana.',
    to: '/trackers/cuba-migration',
    cta: 'Open the tracker →',
  },
];

const TrackersIndex = () => (
  <PageLayout
    title="Trackers"
    description="Live alternative-data trackers for credit: satellite construction counts, shipping transits and fleet activity."
  >
    <PageHeader
      kicker="Trackers"
      title="Measure the asset, not the press release."
      dek="Each tracker counts something physical that moves before the credit numbers do. They refresh automatically from public data, and each one says how it is measured and where it can mislead."
    />
    <section className="grid md:grid-cols-2 gap-6">
      {TRACKERS.map(t => (
        <Link
          key={t.title}
          to={t.to}
          className="block p-7 h-full flex flex-col hover:opacity-90 transition-opacity"
          style={{ background: 'var(--paper-raised)', border: '1px solid var(--rule)', color: 'var(--ink)' }}
        >
          <div className="t-kicker mb-3" style={{ color: 'var(--red)' }}>{t.kicker}</div>
          <h2 className="t-h3 m-0 mb-4">{t.title}</h2>
          <p className="t-body mb-6 flex-1 m-0" style={{ color: 'var(--ink-muted)' }}>{t.summary}</p>
          <div className="t-kicker" style={{ color: 'var(--ink)' }}>{t.cta}</div>
        </Link>
      ))}
    </section>
  </PageLayout>
);

export default TrackersIndex;
