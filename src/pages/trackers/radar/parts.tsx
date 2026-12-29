/** Shared marks and the page frame for the Distress Radar. */
import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { BASE, LEVELS, PHASES, TAG, VERDICT, companyPath, fmtCount, phaseName, useRadar, type Company, type Phase, type Radar, type Verdict } from './data';
import './radar.css';

export const VerdictMark = ({ v }: { v: Verdict }) => <span className={`v ${v}`}>{VERDICT[v]}</span>;
export const Pips = ({ n, big = false }: { n: number; big?: boolean }) => (
  <span className={`pips p${n}${big ? ' big' : ''}`} aria-hidden="true">{[1, 2, 3, 4, 5].map((i) => <i key={i} className={i <= n ? 'on' : ''} />)}</span>
);
export const Level = ({ n }: { n: number }) => <span className="lv"><Pips n={n} />{LEVELS[n].name}</span>;
export const PhaseMark = ({ p }: { p: Phase }) => (
  <span className="ph"><i style={{ background: PHASES[p.ph].color }} /><span>{phaseName(p)}{p.rank && <small className="muted">{fmtCount(p.rank)} of {fmtCount(p.of)}</small>}</span></span>
);
export const Tags = ({ tags, max = 9 }: { tags: string[]; max?: number }) =>
  tags.length ? <span className="tags">{tags.slice(0, max).map((t) => <span key={t} className="tag">{TAG[t] ?? t}</span>)}</span> : null;
export const CompanyLink = ({ c }: { c: Company }) => (
  <><Link to={companyPath(c.c)}>{c.n}</Link>{c.tk && <span className="muted small"> {c.tk}</span>}</>
);
export const Segmented = <T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) => (
  <div className="seg" role="group" aria-label={label}>
    {options.map(([v, l]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}>{l}</button>)}
  </div>
);
export const LevelRules = ({ current }: { current?: number }) => (
  <ol className="steps">
    {LEVELS.map((l, i) => <li key={l.name} className={i === current ? 'on' : ''}><Pips n={i} /><b>{l.name}</b><p className="small">{l.rule}</p></li>).reverse()}
  </ol>
);

export const PhaseRules = ({ current }: { current?: number }) => (
  <ol className="steps two">
    {PHASES.map((l, i) => <li key={l.name} className={i === current ? 'on' : ''}><span className="ph"><i style={{ background: l.color }} /><b>{l.name}</b></span><p className="small">{l.rule}</p></li>).reverse()}
  </ol>
);

const Finder = ({ companies }: { companies: Company[] }) => {
  const [q, setQ] = useState('');
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(0);
  const box = useRef<HTMLDivElement>(null);
  const id = useId();
  const go = useNavigate();
  const word = q.trim().toLowerCase();
  const rank = (c: Company) => (c.tk?.toLowerCase() === word ? 2 : 0) + (c.n.toLowerCase().startsWith(word) ? 1 : 0);
  const hits = word ? companies.filter((c) => c.n.toLowerCase().includes(word) || c.tk?.toLowerCase().startsWith(word))
    .sort((a, b) => rank(b) - rank(a) || (b.p?.ph ?? 0) - (a.p?.ph ?? 0) || b.lv - a.lv).slice(0, 7) : [];

  useEffect(() => {
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('pointerdown', away);
    return () => document.removeEventListener('pointerdown', away);
  }, []);
  const pick = (c: Company) => { setQ(''); setOpen(false); go(companyPath(c.c)); };
  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Escape') setOpen(false);
    if (!hits.length) return;
    if (e.key === 'Enter') { e.preventDefault(); pick(hits[at]); }
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setOpen(true); setAt((at + (e.key === 'ArrowDown' ? 1 : hits.length - 1)) % hits.length); }
  };
  const show = open && !!word;
  return (
    <div className="find" ref={box}>
      <input type="search" role="combobox" aria-label="Find a company or ticker" placeholder="Find a company or ticker" autoComplete="off"
        aria-expanded={show} aria-controls={id} aria-autocomplete="list" aria-activedescendant={show && hits.length ? `${id}-${at}` : undefined}
        value={q} onChange={(e) => { setQ(e.target.value); setAt(0); setOpen(true); }} onFocus={() => setOpen(true)} onKeyDown={onKeyDown} />
      {show && (
        <div className="hits">
          <ul id={id} role="listbox" aria-label="Matching companies">
            {hits.map((c, i) => (
              <li key={c.c} id={`${id}-${i}`} role="option" aria-selected={i === at} onPointerEnter={() => setAt(i)} onClick={() => pick(c)}>
                <span>{c.n} <span className="muted small">{c.tk}</span></span>{c.p ? <span className="small muted">{phaseName(c.p)}</span> : <Pips n={c.lv} />}
              </li>
            ))}
          </ul>
          {!hits.length && <p>No company matches. It may be private, foreign, a financial, or under $100m with no distress filing.</p>}
        </div>
      )}
    </div>
  );
};

/** Page frame: site layout, section bar, search, and the loading and failure states. */
export const RadarPage = ({ title, description, children }: { title: string; description: string; children: (radar: Radar) => ReactNode }) => {
  const { radar, failed } = useRadar();
  return (
    <PageLayout title={title} description={description} bare>
      <div className="dr">
        <div className="bar">
          <div className="wrap">
            <nav aria-label="Distress Radar">
              <NavLink to={BASE} end>Today</NavLink>
              <NavLink to={`${BASE}/explore`}>Explore</NavLink>
              <NavLink to={`${BASE}/method`}>Method</NavLink>
            </nav>
            <Finder companies={radar?.companies ?? []} />
          </div>
        </div>
        <div className="wrap page">
          {radar ? children(radar) : failed ? (
            <><h1>The filings didn’t load</h1><p className="lede">Check your connection, then reload the page.</p></>
          ) : <p className="muted" role="status">Loading the filings…</p>}
          <p className="source">Source: SEC EDGAR filings and XBRL. Phases, ranks, signals and verdicts by The Fulcrum Memo. A research screen, not investment advice.</p>
        </div>
      </div>
    </PageLayout>
  );
};
