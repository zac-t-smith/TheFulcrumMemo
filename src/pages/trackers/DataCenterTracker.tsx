/**
 * /trackers/data-centers — AI data-center construction seen from space.
 *
 * Data: src/data/datacenterTracker.json, written weekly by
 * quant/scripts/datacenter/datacenter_tracker.py (Sentinel-2 L2A, 10 m).
 * Images: public/trackers/datacenters/. Every number in the prose is
 * computed from the data file so it moves with each weekly refresh.
 */

import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';
import { FONT_SANS } from '@/components/fulcrum/chartUtils';
import trackerData from '@/data/datacenterTracker.json';
import {
  BuildProgressChart, DC_NAVY, DC_RED, monthName, type DcEvent, type DcRow,
} from '@/components/trackers/BuildProgressChart';
import { SatelliteViewer, OVERLAY_BUILT, OVERLAY_CLEARED } from '@/components/trackers/SatelliteViewer';

type SiteKey = 'monarch' | 'hyperion' | 'abilene';
const DATA = trackerData as Record<SiteKey, { px: number; km: number; rows: DcRow[] }>;

const MONARCH_SITE_HA = 910; // 2,250 acres

const SITES: Record<SiteKey, { name: string; where: string; facts: [string, string][]; events: DcEvent[] }> = {
  monarch: {
    name: 'Nscale Monarch',
    where: 'Mason County, West Virginia',
    facts: [
      ['Developer', 'Nscale, on the former Mason County Airport. It bought the 2,250-acre, up to 8 GW site in March 2026.'],
      ['Tenants', 'Microsoft letter of intent for 1.35 GW. Anthropic contract worth up to $44.6bn, signed in August 2026, with termination rights if financing or delivery slips.'],
      ['Status', 'Construction paused on 10 December 2026. Nscale says the financing is not secured yet and expects it to close in Q1 2027.'],
    ],
    events: [
      { m: '2026-03', label: 'Nscale buys site' },
      { m: '2026-08', label: 'Anthropic deal' },
      { m: '2026-12', label: 'Work paused 10 Dec', red: true },
    ],
  },
  hyperion: {
    name: 'Meta Hyperion',
    where: 'Richland Parish, Louisiana',
    facts: [
      ['Owner', 'Joint venture: Blue Owl funds 80%, Meta 20%. Development cost about $27bn (October 2025).'],
      ['Debt', 'Bonds placed with PIMCO and other investors. Meta leases every building and gives a 16-year residual value guarantee.'],
      ['Status', 'Under construction. Meta added $40bn more to the project in July 2026.'],
    ],
    events: [
      { m: '2024-12', label: 'Site announced' },
      { m: '2025-10', label: 'Blue Owl JV' },
      { m: '2026-07', label: '$40bn expansion' },
    ],
  },
  abilene: {
    name: 'Stargate Abilene',
    where: 'Abilene, Texas',
    facts: [
      ['Developer', 'Crusoe, leasing to Oracle for OpenAI. 1.2 GW campus with 8 buildings.'],
      ['Status', 'The first two buildings went live in autumn 2025 and the final building is topped out. In March 2026 OpenAI dropped a further expansion and Microsoft took two more buildings.'],
      ['Use here', 'The control case: a financed build with signed tenants, seen from space.'],
    ],
    events: [
      { m: '2025-10', label: 'First buildings live' },
      { m: '2026-03', label: 'Microsoft deal' },
    ],
  },
};

const mDiff = (a: string, b: string) => (+b.slice(0, 4) - +a.slice(0, 4)) * 12 + (+b.slice(5) - +a.slice(5));

/** Average hectares cleared per month between the first row ≥ a and the last row ≤ b. */
function pace(rows: DcRow[], a: string, b: string): number {
  const s = rows.find(r => r.m >= a);
  const e = [...rows].reverse().find(r => r.m <= b);
  if (!s || !e || s === e) return 0;
  return (e.cleared - s.cleared) / mDiff(s.m, e.m);
}

const dLong = (d: string) => {
  const [y, m, day] = d.split('-').map(Number);
  return new Date(y, m - 1, day).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
};

const card = { background: 'var(--paper-raised)', border: '1px solid var(--rule)' } as const;

const monarchLast = DATA.monarch.rows[DATA.monarch.rows.length - 1].m;
const monarchGap = SITES.monarch.events.find(e => e.m > monarchLast);

const DataCenterTracker = () => {
  const [site, setSite] = useState<SiteKey>('monarch');
  const rows = DATA[site].rows;
  const [idx, setIdx] = useState(rows.length - 1);
  const [overlay, setOverlay] = useState(true);
  const [playing, setPlaying] = useState(false);

  const pick = (k: SiteKey, i?: number) => {
    setSite(k);
    setIdx(i ?? DATA[k].rows.length - 1);
  };

  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => {
      setIdx(i => {
        if (i >= rows.length - 1) { setPlaying(false); return i; }
        return i + 1;
      });
    }, 650);
    return () => clearInterval(t);
  }, [playing, rows.length]);

  const k = useMemo(() => {
    const M = DATA.monarch.rows;
    const last = M[M.length - 1];
    const before = pace(M, '2026-04', '2026-07');
    const after = pace(M, '2026-07', last.m);
    const H = DATA.hyperion.rows;
    const hJul = H.find(r => r.m >= '2026-07');
    const hAdd = hJul ? H[H.length - 1].built - hJul.built : 0;
    return { last, before, after, hAdd, hLast: H[H.length - 1] };
  }, []);

  const r = rows[idx];
  const S = SITES[site];

  return (
    <PageLayout
      title="AI data-center build tracker"
      description="Construction at three large AI data-center campuses, measured monthly from free Sentinel-2 satellite imagery."
    >
      <div className="t-caption mb-4">
        <Link to="/trackers" style={{ color: 'var(--ink-muted)' }}>Trackers</Link> / Data centers
      </div>
      <PageHeader
        kicker="Tracker · Sentinel-2, updated weekly"
        title="From space, Nscale's West Virginia campus was slowing months before it stopped."
        dek={
          <>
            Nscale paused work at Monarch on 10 December because it has not secured the financing. Satellite images show
            new land clearing there fell from about {Math.round(k.before)} hectares a month (April to July 2026) to
            about {Math.round(k.after)} (July to {monthName(k.last.m)}). Meta's Hyperion and Stargate in Abilene kept building.
          </>
        }
      />

      {/* KPIs */}
      <div className="grid grid-cols-2 md:grid-cols-4 mb-8" style={{ borderTop: '2px solid var(--ink)' }}>
        {[
          [Math.round(k.before), 'ha a month cleared at Monarch, Apr to Jul 2026'],
          [Math.round(k.after), `ha a month cleared at Monarch, Jul to ${monthName(k.last.m)}`],
          [Math.round(k.last.cleared), `ha cleared at Monarch by ${monthName(k.last.m)}, of a ${MONARCH_SITE_HA} ha site`],
          [`+${Math.round(k.hAdd)}`, `ha of roofs and pads added at Hyperion since July 2026`],
        ].map(([v, l], i) => (
          <div key={i} className="py-3 pr-4" style={{ borderBottom: '1px solid var(--rule)' }}>
            <div className="t-h1" style={{ color: i === 1 ? 'var(--red)' : 'var(--ink)', fontVariantNumeric: 'tabular-nums' }}>{v}</div>
            <div className="t-caption">{l}</div>
          </div>
        ))}
      </div>

      {/* Viewer */}
      <section className="grid md:grid-cols-[1.25fr_1fr] mb-12" style={card}>
        <SatelliteViewer site={site} rows={rows} idx={idx} px={DATA[site].px} km={DATA[site].km} overlay={overlay} />
        <div className="p-5 flex flex-col gap-4">
          <div className="flex flex-wrap gap-2" role="tablist">
            {(Object.keys(SITES) as SiteKey[]).map(key => (
              <button
                key={key}
                role="tab"
                aria-selected={key === site}
                onClick={() => { setPlaying(false); pick(key); }}
                className="t-small px-3"
                style={{
                  minHeight: 40, border: '1px solid var(--ink)', fontWeight: 600,
                  background: key === site ? 'var(--ink)' : 'transparent',
                  color: key === site ? 'var(--paper)' : 'var(--ink)',
                }}
              >
                {SITES[key].name}
              </button>
            ))}
          </div>
          <div>
            <div className="t-caption">{S.name} · {S.where} · {DATA[site].km} km across</div>
            <div className="t-h1" style={{ fontVariantNumeric: 'tabular-nums' }}>{monthName(r.m)}</div>
            <div className="t-caption">Image of {dLong(r.date)} · {r.scene.split('_')[0]}</div>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => { if (!playing && idx >= rows.length - 1) setIdx(0); setPlaying(p => !p); }}
              aria-pressed={playing}
              className="t-small px-4"
              style={{ minHeight: 40, border: '1px solid var(--ink)', fontWeight: 600, background: playing ? 'var(--ink)' : 'transparent', color: playing ? 'var(--paper)' : 'var(--ink)' }}
            >
              {playing ? 'Pause' : 'Play'}
            </button>
            <span className="t-caption">or drag through the months</span>
          </div>
          <input
            type="range" min={0} max={rows.length - 1} value={idx}
            onChange={e => { setPlaying(false); setIdx(+e.target.value); }}
            aria-label="Month" style={{ width: '100%', accentColor: '#c8102e' }}
          />
          <label className="flex flex-wrap items-center gap-2 t-small" style={{ cursor: 'pointer' }}>
            <input type="checkbox" checked={overlay} onChange={e => setOverlay(e.target.checked)} style={{ width: 18, height: 18, accentColor: '#c8102e' }} />
            Highlight change
            <span className="ml-2" style={{ display: 'inline-block', width: 12, height: 12, background: `rgb(${OVERLAY_CLEARED})` }} /> cleared
            <span className="ml-2" style={{ display: 'inline-block', width: 12, height: 12, background: `rgb(${OVERLAY_BUILT})` }} /> roofs and pads
          </label>
          <div className="grid grid-cols-2 gap-2">
            <div className="p-2" style={{ background: 'var(--paper)' }}>
              <div className="t-h3" style={{ color: DC_RED }}>{Math.round(r.cleared)}</div>
              <div className="t-caption">hectares cleared</div>
            </div>
            <div className="p-2" style={{ background: 'var(--paper)' }}>
              <div className="t-h3" style={{ color: DC_NAVY }}>{Math.round(r.built)}</div>
              <div className="t-caption">hectares of roofs and pads</div>
            </div>
          </div>
          <div className="flex flex-col gap-2">
            {S.facts.map(([h, v]) => (
              <div key={h} className="t-small pt-2" style={{ borderTop: '1px solid var(--rule)', color: 'var(--ink-muted)' }}>
                <b style={{ color: 'var(--ink)' }}>{h}.</b> {v}
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Charts */}
      <section className="mb-12">
        <h2 className="t-h2 mb-2">
          Monarch: the clearing pace fell from about {Math.round(k.before)} hectares a month to {Math.round(k.after)}
        </h2>
        <p className="t-body mb-4" style={{ color: 'var(--ink-muted)' }}>
          Hectares <span style={{ color: DC_RED }}>cleared</span> and of <span style={{ color: DC_NAVY }}>roofs, concrete and gravel pads</span> at
          Monarch, with new land cleared each month below. Click the chart to see that month's image.
          {monarchGap && (
            <> The latest cloud-free image is from {monthName(monarchLast)}, so the grey band after it
              holds the {monthName(monarchGap.m)} pause date with no image behind it yet.</>
          )}
        </p>
        <div className="p-4" style={card}>
          <BuildProgressChart
            rows={DATA.monarch.rows} events={SITES.monarch.events} bars redFrom="2026-08"
            activeIdx={site === 'monarch' ? idx : null}
            onPick={i => { setPlaying(false); pick('monarch', i); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
          />
        </div>
        <div className="grid md:grid-cols-2 gap-5 mt-5">
          {(['hyperion', 'abilene'] as SiteKey[]).map(key => (
            <div key={key} className="p-4" style={card}>
              <h3 className="t-h4 mb-1">{SITES[key].name}, {SITES[key].where.split(', ')[1]}</h3>
              <p className="t-caption mb-2">
                {Math.round(DATA[key].rows[DATA[key].rows.length - 1].cleared)} ha cleared,{' '}
                {Math.round(DATA[key].rows[DATA[key].rows.length - 1].built)} ha of roofs and pads by {monthName(DATA[key].rows[DATA[key].rows.length - 1].m)}
              </p>
              <BuildProgressChart
                rows={DATA[key].rows} events={SITES[key].events}
                activeIdx={site === key ? idx : null}
                onPick={i => { setPlaying(false); pick(key, i); window.scrollTo({ top: 0, behavior: 'smooth' }); }}
              />
            </div>
          ))}
        </div>
      </section>

      {/* Credit read */}
      <section className="mb-12">
        <h2 className="t-h2 mb-4">What it means for the credit</h2>
        <div className="grid md:grid-cols-2 gap-x-8">
          {[
            ['Physical progress is the cheapest audit of a construction loan', 'Lenders fund draws against the contractor\'s reports. A monthly satellite count of cleared and roofed land is an independent check, and it moved before the borrower announced a pause, as it did at Monarch.'],
            ['The tenant contract depends on delivery', 'Anthropic can end parts of its up to $44.6bn Monarch contract if financing or delivery conditions are missed. Each flat month here moves the delivery date and puts the contract, and the case for lending against it, at risk.'],
            ['Hyperion\'s bonds are paid by Meta\'s lease, not by the buildings', 'The Blue Owl joint venture\'s debt is backed by Meta\'s leases and a 16-year residual value guarantee. Construction progress matters to bondholders because the leases start once buildings are finished.'],
            ['Healthy builds keep both lines rising', 'At Hyperion and Abilene, roofs and pads grew through 2026. At Monarch both lines flattened after August while most of the site was still bare ground. That is the pattern to screen for across other campuses.'],
          ].map(([h, b]) => (
            <div key={h} className="py-4" style={{ borderTop: '1px solid var(--rule)' }}>
              <h3 className="t-h4 mb-2">{h}</h3>
              <p className="t-body m-0" style={{ fontSize: 16 }}>{b}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Method */}
      <section className="mb-12" id="method">
        <h2 className="t-h2 mb-4">How it is measured, and what to be careful of</h2>
        <div className="grid gap-3">
          {[
            ['Images', 'Sentinel-2 Level-2A surface reflectance (10 m) from the free AWS open-data bucket. For each site and month, the scene with the least cloud over the site is used; months without a clear scene are skipped. A GitHub Action adds the newest month every Wednesday.'],
            ['Cleared land', 'A pixel counts as cleared from the first month it loses its vegetation (NDVI below 0.22) and stays bare in every later image, if it was green at some point in 2024. Farm fields that were bare a year earlier are excluded.'],
            ['Roofs and pads', 'A pixel that turns bright (mean visible reflectance above 0.20) and stays bright. This captures roofs, concrete and gravel, so it measures hard surfaces, not finished data halls.'],
            ['Caveats', 'At 10 m you cannot count cranes or trucks. Slower clearing can also mean grading is done and work has moved indoors, so read it with roofs and pads, which also stalled at Monarch. The latest months can still change, because the "stays bare" test needs later images. The Hyperion count covers the campus strip only.'],
          ].map(([h, b]) => (
            <div key={h} className="p-4" style={{ ...card, borderLeft: '3px solid var(--red)' }}>
              <div className="t-h4 mb-1">{h}</div>
              <p className="t-small m-0" style={{ color: 'var(--ink-muted)' }}>{b}</p>
            </div>
          ))}
        </div>
        <p className="t-caption mt-4" style={{ fontFamily: FONT_SANS }}>
          Source: Copernicus Sentinel-2 data (ESA), via the{' '}
          <a href="https://registry.opendata.aws/sentinel-2-l2a-cogs/" style={{ color: 'var(--red)' }}>AWS open-data registry</a>.
          Site facts: DCD (Mar 2026), Meta (Oct 2025), WWNO (Jul 2026), company statements on the Monarch pause (Dec 2026).
          Measurements by The Fulcrum Memo.
        </p>
      </section>
    </PageLayout>
  );
};

export default DataCenterTracker;
