import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import trackerData from '@/data/datacenterTracker.json';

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

const TRACKERS = [
  {
    kicker: 'SEC EDGAR · weekly',
    title: 'Distress Radar',
    summary: 'Every non-financial US filer with $250m+ of debt, scored each week on Altman Z\u2033, interest coverage and net leverage from its own filings. The top tenth is the watchlist, and every new bankruptcy is checked against it.',
    to: '/trackers/distress-radar',
    cta: 'Open the watchlist →',
  },
  {
    kicker: `Sentinel-2 · weekly · through ${lastMonth}`,
    title: 'AI data-center build tracker',
    summary: 'Hectares cleared and roofed each month at Nscale Monarch, Meta Hyperion and Stargate Abilene, measured from free 10 m satellite imagery. Monarch\'s clearing slowed months before Nscale paused it for lack of financing.',
    to: '/trackers/data-centers',
    cta: 'Open the tracker →',
  },
  {
    kicker: 'IMF PortWatch · weekly',
    title: 'Strait of Hormuz transits',
    summary: 'Ships through the strait per day from AIS data, against the 2025 baseline. The ground truth for whether Hormuz is open, independent of ceasefire headlines.',
    to: '/field-notes',
    cta: 'See it on Field Notes →',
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
