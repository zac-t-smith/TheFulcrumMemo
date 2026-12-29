/**
 * /trackers/cuba-migration — Cubans reaching, or trying to reach, the
 * United States. Two public sources: CBP's monthly encounters file and the
 * Coast Guard's repatriation releases. Data: src/data/cubaMigration.json,
 * written by quant/scripts/fetch_cuba_migration.py via
 * .github/workflows/fetch-cuba-migration.yml.
 */
import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import data from '@/data/cubaMigration.json';

type Row = { m: string; total: number; sw: number; north: number; other: number; miamiSector: number; miamiPorts: number };
type Release = { date: string; title: string; url: string; repatriated: number | null; fyStart: number | null; fyToDate: number | null };
const d = data as {
  cbp: { source: string; page: string; rows: Row[] };
  uscg: { feed: string; watchingSince: string; releases: Release[]; fyHistory: { fy: number; cubans: number }[]; fyHistorySource: string };
};

const STRIKE_MONTH = '2026-12';
const card = { background: 'var(--paper-raised)', border: '1px solid var(--rule)' } as const;
const num = (n: number) => n.toLocaleString('en-US');
const monthLabel = (m: string, long = false) =>
  new Date(Date.UTC(+m.slice(0, 4), +m.slice(5) - 1, 15)).toLocaleDateString('en-US', {
    month: long ? 'long' : 'short', year: long ? 'numeric' : '2-digit', timeZone: 'UTC',
  });
const dayLabel = (iso: string) =>
  new Date(`${iso}T12:00:00Z`).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
const fiscalYear = (m: string) => +m.slice(0, 4) + (+m.slice(5) >= 10 ? 1 : 0);

/** Monthly bars since February 2025: land border in ink, everything else (Florida, airports, sea) in red. */
const Bars = ({ rows }: { rows: Row[] }) => {
  const W = 960, H = 300, L = 44, R = 8, T = 14, B = 34;
  const max = Math.max(...rows.map(r => r.total), 1);
  const top = Math.ceil(max / 50) * 50;
  const bw = (W - L - R) / rows.length;
  const y = (v: number) => T + (H - T - B) * (1 - v / top);
  const ticks = [0, top / 2, top];
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" style={{ width: '100%', height: 'auto', display: 'block' }}
      aria-label={`Cuban nationals encountered by CBP per month, ${monthLabel(rows[0].m, true)} to ${monthLabel(rows[rows.length - 1].m, true)}`}>
      {ticks.map(t => (
        <g key={t}>
          <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="#1a1a1a" strokeOpacity={t === 0 ? 0.6 : 0.12} />
          <text x={L - 6} y={y(t) + 4} textAnchor="end" fontSize="12" fill="#4a4a4a">{t}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const x = L + i * bw + bw * 0.14, w = bw * 0.72;
        const rest = r.total - r.sw;
        return (
          <g key={r.m}>
            <title>{`${monthLabel(r.m, true)}: ${num(r.total)} total, ${num(r.sw)} at the Mexico border, ${num(rest)} elsewhere`}</title>
            <rect x={x} y={y(r.sw)} width={w} height={y(0) - y(r.sw)} fill="#1a1a1a" />
            <rect x={x} y={y(r.total)} width={w} height={y(r.sw) - y(r.total)} fill="#c8102e" />
            {(i % 3 === 0 || i === rows.length - 1) && (
              <text x={x + w / 2} y={H - 12} textAnchor="middle" fontSize="12" fill="#4a4a4a">{monthLabel(r.m)}</text>
            )}
          </g>
        );
      })}
    </svg>
  );
};

const CubaMigrationTracker = () => {
  const k = useMemo(() => {
    const rows = d.cbp.rows;
    const last = rows[rows.length - 1];
    const peak = rows.reduce((a, b) => (b.total > a.total ? b : a));
    // Start after the January 2025 collapse so the bars are readable; the table below carries the earlier scale.
    const recent = rows.filter(r => r.m >= '2025-02').slice(-36);
    const prior12 = rows.slice(-13, -1);
    const avg12 = prior12.reduce((s, r) => s + r.total, 0) / Math.max(prior12.length, 1);
    const byFy = new Map<number, { total: number; months: number }>();
    rows.forEach(r => {
      const fy = fiscalYear(r.m);
      const e = byFy.get(fy) ?? { total: 0, months: 0 };
      e.total += r.total; e.months += 1; byFy.set(fy, e);
    });
    const releases = [...d.uscg.releases].reverse();
    const fyToDate = releases.find(r => r.fyToDate != null);
    return { rows, last, peak, recent, avg12, byFy: [...byFy.entries()], releases, fyToDate, coversStrike: last.m >= STRIKE_MONTH };
  }, []);

  return (
    <PageLayout
      title="Cuba migration tracker"
      description="Cuban nationals met by U.S. border agents each month and Coast Guard repatriations at sea, from CBP and Coast Guard public data."
    >
      <div className="t-caption mb-4">
        <Link to="/trackers" style={{ color: 'var(--ink-muted)' }}>Trackers</Link> / Cuba migration
      </div>
      <PageHeader
        kicker={`Tracker · CBP monthly, Coast Guard twice daily · CBP data to ${monthLabel(k.last.m, true)}`}
        title={k.coversStrike ? 'The first numbers since the strike are in.' : 'No wave yet in the data, and the data is slow.'}
        dek={
          <>
            U.S. border agents met {num(k.last.total)} Cuban nationals in {monthLabel(k.last.m, true)}, against{' '}
            {num(k.peak.total)} in {monthLabel(k.peak.m, true)}.{' '}
            {k.coversStrike
              ? 'That figure covers the weeks after the December 28 strike on Havana.'
              : 'That is the last full month before the December 28 strike on Havana. CBP publishes about a month behind, so the first reading that covers the strike arrives in mid-January. Coast Guard releases are the faster signal and are checked twice a day.'}
          </>
        }
      />

      <div className="grid grid-cols-2 md:grid-cols-4 mb-8" style={{ borderTop: '2px solid var(--ink)' }}>
        {[
          [num(k.last.total), `Cubans met by CBP, ${monthLabel(k.last.m, true)}`],
          [num(Math.round(k.avg12)), 'a month, average of the 12 months before'],
          [num(k.last.miamiSector), `caught by Border Patrol in Florida, ${monthLabel(k.last.m, true)}`],
          [k.fyToDate ? num(k.fyToDate.fyToDate as number) : String(k.releases.length),
            k.fyToDate ? `Cubans stopped at sea since Oct 1, ${k.fyToDate.fyStart} (Coast Guard)` : `Coast Guard releases on Cuba since ${dayLabel(d.uscg.watchingSince)}`],
        ].map(([v, l], i) => (
          <div key={i} className="py-3 pr-4" style={{ borderBottom: '1px solid var(--rule)' }}>
            <div className="t-h1" style={{ color: i % 2 === 0 ? 'var(--red)' : 'var(--ink)', fontVariantNumeric: 'tabular-nums' }}>{v}</div>
            <div className="t-caption">{l}</div>
          </div>
        ))}
      </div>

      <section className="mb-12">
        <h2 className="t-h2 mb-2">Cubans met by U.S. border agents, by month since February 2025</h2>
        <p className="t-small mb-4" style={{ color: 'var(--ink-muted)' }}>
          <span style={{ display: 'inline-block', width: 10, height: 10, background: '#1a1a1a', marginRight: 6 }} />
          at the Mexico border
          <span style={{ display: 'inline-block', width: 10, height: 10, background: '#c8102e', margin: '0 6px 0 16px' }} />
          everywhere else (Florida coast, airports, the Canadian border)
        </p>
        <div className="p-4" style={card}><Bars rows={k.recent} /></div>
        <p className="t-caption mt-3">
          Source: U.S. Customs and Border Protection, Nationwide Encounters. The red part is where a boat exodus would show first.
        </p>
      </section>

      <section className="mb-12">
        <h2 className="t-h2 mb-4">How far the flow has already fallen</h2>
        <div style={{ overflowX: 'auto' }}>
          <table className="t-small" style={{ width: '100%', borderCollapse: 'collapse', fontVariantNumeric: 'tabular-nums' }}>
            <thead>
              <tr style={{ borderBottom: '2px solid var(--ink)', textAlign: 'left' }}>
                <th className="py-2 pr-4">Fiscal year (Oct to Sep)</th>
                <th className="py-2 pr-4" style={{ textAlign: 'right' }}>Cubans met by CBP</th>
                <th className="py-2" style={{ textAlign: 'right' }}>Months counted</th>
              </tr>
            </thead>
            <tbody>
              {k.byFy.map(([fy, e]) => (
                <tr key={fy} style={{ borderBottom: '1px solid var(--rule)' }}>
                  <td className="py-2 pr-4">{fy}{e.months < 12 ? ' (so far)' : ''}</td>
                  <td className="py-2 pr-4" style={{ textAlign: 'right' }}>{num(e.total)}</td>
                  <td className="py-2" style={{ textAlign: 'right' }}>{e.months}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="t-small mt-4" style={{ color: 'var(--ink-muted)' }}>
          The drop came in February 2025, after the parole program and the border appointment system ended. Any wave now
          starts from almost nothing, so a few thousand people in a month would be a twenty-fold jump and easy to see here.
        </p>
      </section>

      <section className="mb-12">
        <h2 className="t-h2 mb-4">Coast Guard releases on Cuba</h2>
        {k.releases.length === 0 ? (
          <div className="p-4" style={{ ...card, borderLeft: '3px solid var(--ink)' }}>
            <p className="t-small m-0">
              None since this tracker began watching on {dayLabel(d.uscg.watchingSince)}. The Coast Guard announces each
              repatriation to Cuba in a release, usually with a running count for the fiscal year. New ones will list here
              within half a day.
            </p>
          </div>
        ) : (
          <div className="grid gap-2">
            {k.releases.slice(0, 20).map(r => (
              <a key={r.url} href={r.url} target="_blank" rel="noreferrer" className="block p-4" style={{ ...card, color: 'var(--ink)' }}>
                <div className="t-caption">{dayLabel(r.date)}
                  {r.repatriated != null && ` · ${num(r.repatriated)} sent back`}
                  {r.fyToDate != null && ` · ${num(r.fyToDate)} stopped since Oct 1, ${r.fyStart}`}
                </div>
                <div className="t-small">{r.title}</div>
              </a>
            ))}
          </div>
        )}
        <p className="t-small mt-4" style={{ color: 'var(--ink-muted)' }}>
          For scale, the Coast Guard{' '}
          <a href={d.uscg.fyHistorySource} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>reported</a>{' '}
          stopping {d.uscg.fyHistory.map(h => `${num(h.cubans)} Cubans in fiscal ${h.fy}`).join(', ')}.
        </p>
      </section>

      <section className="mb-12" id="method">
        <h2 className="t-h2 mb-4">How it is measured, and what it cannot see</h2>
        <div className="grid gap-3">
          {[
            ['CBP encounters', 'Every Cuban national whom Border Patrol caught between crossings or whom officers turned back at a port of entry, counted by month. CBP posts the file around the middle of the next month and revises earlier months, so this page re-reads the whole file each time.'],
            ['Coast Guard releases', 'There is no dataset for boats stopped at sea. The Coast Guard announces each repatriation in a news release. A script reads its public feed twice a day, keeps every release that mentions Cuba, and pulls out the numbers when the release gives them.'],
            ['Why it matters for credit', 'A migration wave is the main way the Cuba crisis reaches U.S. soil. It moves detention and charter-flight demand, Florida politics, and what Havana can bargain with. Havana opened the door on purpose in 1980 and 1994.'],
            ['What it cannot see', 'Cubans who go back on their own, deportation flights, people who leave for Mexico, Spain or anywhere else, and boats that land without being caught. No public source counts those. An encounter is also an event, not a person, so someone caught twice counts twice.'],
          ].map(([h, b]) => (
            <div key={h} className="p-4" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
              <div className="t-h4 mb-1">{h}</div>
              <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>{b}</p>
            </div>
          ))}
        </div>
        <p className="t-caption mt-4">
          Sources:{' '}
          <a href={d.cbp.page} target="_blank" rel="noreferrer" style={{ color: 'var(--red)' }}>CBP Nationwide Encounters</a>;{' '}
          U.S. Coast Guard news releases.
        </p>
      </section>
    </PageLayout>
  );
};

export default CubaMigrationTracker;
