/**
 * /trackers/hormuz — Strait of Hormuz transits (IMF PortWatch), the one
 * Iran-series data feed that still updates. Lives under Trackers so readers
 * don't land on the archived Field Notes page to find it. Numbers are
 * computed from src/data/hormuzTransitsHistory.ts.
 */
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import { FONT_SANS } from '@/components/fulcrum/chartUtils';
import { HormuzTransitsChart } from '@/components/maps/HormuzTransitsChart';
import { hormuzTransitsHistory } from '@/data/hormuzTransitsHistory';

const card = { background: 'var(--paper-raised)', border: '1px solid var(--rule)' } as const;
const mean = (a: number[]) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : 0);
const fmtDate = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });

const HormuzTracker = () => {
  const k = useMemo(() => {
    const h = hormuzTransitsHistory;
    const base = h.filter(p => p.date.startsWith('2025'));
    const last7 = h.slice(-7);
    const baseTotal = mean(base.map(p => p.total));
    const baseTanker = mean(base.map(p => p.tanker ?? 0));
    const nowTotal = mean(last7.map(p => p.total));
    const nowTanker = mean(last7.map(p => p.tanker ?? 0));
    return {
      baseTotal, baseTanker, nowTotal, nowTanker,
      pct: (nowTotal / baseTotal - 1) * 100,
      last: h[h.length - 1].date,
    };
  }, []);

  return (
    <PageLayout
      title="Strait of Hormuz transits"
      description="Ships through the Strait of Hormuz per day from IMF PortWatch AIS data, against the 2025 baseline. Updated daily."
    >
      <div className="t-caption mb-4">
        <Link to="/trackers" style={{ color: 'var(--ink-muted)' }}>Trackers</Link> / Hormuz
      </div>
      <PageHeader
        kicker={`Tracker · IMF PortWatch, updated daily · data to ${fmtDate(k.last)}`}
        title="The strait is still shut to most shipping."
        dek={
          <>
            Over the latest week, an average of {k.nowTotal.toFixed(1)} ships a day crossed the Strait of Hormuz, against{' '}
            {Math.round(k.baseTotal)} a day in 2025 ({k.pct.toFixed(0)}%). Ship counts from AIS transponders are the ground truth
            for whether the strait is open, whatever the ceasefire headlines say.
          </>
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-4 mb-8" style={{ borderTop: '2px solid var(--ink)' }}>
        {[
          [k.nowTotal.toFixed(1), 'ships a day, latest 7 days'],
          [String(Math.round(k.baseTotal)), 'ships a day, 2025 average'],
          [k.nowTanker.toFixed(1), 'tankers a day, latest 7 days'],
          [String(Math.round(k.baseTanker)), 'tankers a day, 2025 average'],
        ].map(([v, l], i) => (
          <div key={i} className="py-3 pr-4" style={{ borderBottom: '1px solid var(--rule)' }}>
            <div className="t-h1" style={{ color: i % 2 === 0 ? 'var(--red)' : 'var(--ink)', fontVariantNumeric: 'tabular-nums' }}>{v}</div>
            <div className="t-caption">{l}</div>
          </div>
        ))}
      </div>

      <section className="mb-12">
        <HormuzTransitsChart />
      </section>

      <section className="mb-12" id="method">
        <h2 className="t-h2 mb-4">How it is measured, and what to be careful of</h2>
        <div className="grid gap-3">
          {[
            ['Data', 'IMF PortWatch Daily Chokepoints Data: vessel transits counted from AIS positions, by ship type. A GitHub Action pulls it every day; PortWatch itself publishes with about a one-week lag.'],
            ['Why it matters for credit', 'About a fifth of world oil supply moved through the strait before the war. Transit counts move tanker rates, war-risk insurance and Gulf exporters\' cash flows before any of those show up in reported numbers.'],
            ['Caveats', 'Ships can switch off their transponders ("go dark"), so AIS undercounts sanctioned or escorted traffic. Low counts measure open commercial transit, not every vessel in the strait.'],
          ].map(([h, b]) => (
            <div key={h} className="p-4" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
              <div className="t-h4 mb-1">{h}</div>
              <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>{b}</p>
            </div>
          ))}
        </div>
        <p className="t-caption mt-4" style={{ fontFamily: FONT_SANS }}>
          Source: IMF PortWatch (portwatch.imf.org). The day-by-day war analysis that this chart started in is archived in{' '}
          <Link to="/field-notes" style={{ color: 'var(--red)' }}>Field Notes</Link> (Feb 28 to Apr 26, 2026).
        </p>
      </section>
    </PageLayout>
  );
};

export default HormuzTracker;
