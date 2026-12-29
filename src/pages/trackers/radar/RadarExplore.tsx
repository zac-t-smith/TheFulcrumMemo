/** /trackers/distress-radar/explore: every scored filing and company, filtered by the address bar. */
import { useMemo, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  FLAG, LEVELS, PHASES, PRESETS, SIGNAL, TAG, VERDICT, exploreLink, fmtCount, fmtCoverage, fmtDate, fmtLeverage, fmtMoney, fmtRunway, fmtZ, phaseSignals,
  isListKey, readQuery, runQuery, writeQuery, type Company, type ListKey, type Query, type Radar,
} from './data';
import { CompanyLink, Level, PhaseMark, RadarPage, Segmented, Tags, VerdictMark } from './parts';

const PAGE = 40;
const OPTIONS: Record<ListKey, Record<string, string>> = {
  v: VERDICT, tag: TAG, sig: SIGNAL, xf: FLAG, ind: {}, t: { 1: 'Tier 1, critical', 2: 'Tier 2, elevated', 3: 'Tier 3, watch' },
  lv: Object.fromEntries(LEVELS.map((l, i) => [i, l.name])),
  ph: Object.fromEntries(PHASES.map((l, i) => [i, l.name])),
};
const CHIP: Record<string, (v: string) => string> = {
  q: (v) => `“${v}”`, dmin: (v) => `Debt $${(+v).toLocaleString('en-US')}m+`, unk: () => 'Keep unknown debt', days: (v) => `Last ${v} days`, smin: (v) => `Cluster ${v}+`,
  cov: (v) => `EBIT / interest below ${v}×`, z: (v) => `Z″ below ${v}`, run: (v) => `Runway below ${v} months`,
  wv: (v) => `Worst verdict: ${VERDICT[v as keyof typeof VERDICT] ?? v}`, wl: () => 'Ratio watchlist', nw: () => 'New to the watchlist',
};
const lastFirst = (o: [string, string][]) => [...o].reverse();

const PhaseRow = ({ c }: { c: Company }) => (
  <tr>
    <td><CompanyLink c={c} /><div className="small muted">{c.ind}</div></td>
    <td><PhaseMark p={c.p!} /></td>
    <td className="w small">{phaseSignals(c.p!)}</td>
    <td className="n" data-l="EBIT / interest">{fmtCoverage(c.p!.cov)}</td>
    <td className="n" data-l="Leverage">{fmtLeverage(c.p!.lev)}</td>
    <td className="n" data-l="Debt">{fmtMoney(c.debt)}</td>
  </tr>
);

const CompanyRow = ({ c, ratios }: { c: Company; ratios: boolean }) => (
  <tr>
    <td><CompanyLink c={c} /><div className="small muted">{c.ind}{ratios && c.ratio?.new && <b className="alert">, new this quarter</b>}</div></td>
    <td><Level n={c.lv} /></td>
    {ratios ? <>
      <td className="n" data-l="Z″">{fmtZ(c.ratio!.altman)}</td><td className="n" data-l="EBIT / interest">{fmtCoverage(c.ratio!.coverage)}</td>
      <td className="n" data-l="Leverage">{fmtLeverage(c.ratio!.netLeverage)}</td><td className="n" data-l="Runway">{fmtRunway(c.ratio!.runwayMonths)}</td>
    </> : <>
      <td>{c.p && <PhaseMark p={c.p} />}</td><td>{c.worst && <VerdictMark v={c.worst} />}</td><td className="n" data-l="Cluster">{c.st ? c.st.toFixed(1) : '0'}</td>
    </>}
    <td className="n" data-l="Debt">{fmtMoney(c.debt)}</td>
  </tr>
);

const Explore = ({ radar }: { radar: Radar }) => {
  const { meta, companies, byCik } = radar;
  const [params, setParams] = useSearchParams();
  const key = params.toString();
  const q = useMemo(() => readQuery(new URLSearchParams(key)), [key]);
  const results = useMemo(() => runQuery(radar, q), [radar, q]);
  const [pages, setPages] = useState({ key, n: 1 });
  const [railOpen, setRailOpen] = useState(false);
  const [copied, setCopied] = useState('');
  const shown = PAGE * (pages.key === key ? pages.n : 1);
  const byCompany = q.g === 'c', ratios = byCompany && q.wl === '1', phases = byCompany && !ratios && !!q.ph;

  const update = (patch: Query) => setParams(writeQuery({ ...q, ...patch }), { replace: true });
  const toggle = (k: ListKey, v: string) => update({ [k]: q[k]?.includes(v) ? q[k].filter((x) => x !== v) : [...(q[k] ?? []), v] });
  const show = (g: 'f' | 'c') => update(g === 'c' ? { g, sort: q.sort } : { g: undefined, wv: undefined, sort: q.sort === 'rank' || q.sort === 'phase' ? undefined : q.sort });

  const checks = (k: ListKey, options: [string, string][], counts?: Record<string, number>) => options.map(([v, label]) => (
    <label key={v} className="ck"><input type="checkbox" checked={!!q[k]?.includes(v)} onChange={() => toggle(k, v)} />{label}{counts && <span>{fmtCount(counts[v] ?? 0)}</span>}</label>
  ));
  const single = (k: 'unk' | 'wl' | 'nw', label: string) => (
    <label className="ck"><input type="checkbox" checked={q[k] === '1'} onChange={(e) => update({ [k]: e.target.checked ? '1' : undefined })} />{label}</label>
  );
  const select = (k: 'dmin' | 'days' | 'smin' | 'cov' | 'z' | 'run', label: string, options: [string, string][]) => (
    <label className="fld">{label}<select value={q[k] ?? ''} onChange={(e) => update({ [k]: e.target.value || undefined })}>
      <option value="">Any</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
  );
  const fold = (label: string, on: boolean, inner: ReactNode) => <fieldset><details open={on || undefined}><summary>{label}</summary>{inner}</details></fieldset>;

  const chips = Object.entries(q).flatMap(([k, v]): { label: string; drop: () => void }[] => {
    if (k === 'g' || k === 'sort') return [];
    if (isListKey(k)) return (v as string[]).map((x) => ({ label: `${k === 'xf' ? 'Not: ' : ''}${OPTIONS[k][x] ?? x}`, drop: () => toggle(k, x) }));
    return [{ label: CHIP[k]?.(v as string) ?? String(v), drop: () => update({ [k]: undefined }) }];
  });
  const copy = () => navigator.clipboard.writeText(window.location.href).then(() => setCopied(key), () => setCopied(''));
  const noun = byCompany ? ['company', 'companies'] : ['filing', 'filings'];
  const sorts: [string, string][] = [['', byCompany ? 'Highest filing level' : 'Newest'], ...(byCompany ? [['phase', 'Phase, then rank'], ['rank', 'Weakest ratios']] as [string, string][] : []), ['debt', 'Most debt'], ['cluster', 'Strongest cluster'], ['name', 'Name']];

  return (
    <>
      <h1>Explore</h1>
      <p className="lede">Every filing we have scored and every company we have placed: {fmtCount(meta.nFilings)} filings, {fmtCount(companies.length)} companies.</p>
      <div className="pre" role="group" aria-label="Saved queries">
        {PRESETS.map((p) => <Link key={p.label} to={exploreLink(p.q)} aria-current={writeQuery(p.q).toString() === writeQuery(q).toString() ? 'true' : undefined}>{p.label}</Link>)}
      </div>
      <div className="exp">
        <form className={`rail${railOpen ? ' open' : ''}`} onSubmit={(e) => e.preventDefault()} aria-label="Filters">
          <label className="fld">Name, ticker or industry<input type="search" value={q.q ?? ''} onChange={(e) => update({ q: e.target.value || undefined })} /></label>
          <fieldset><legend>Phase</legend>{checks('ph', lastFirst(Object.entries(OPTIONS.ph)), Object.fromEntries(meta.phases.counts.map((n, i) => [i, n])))}</fieldset>
          <fieldset><legend>Verdict</legend>{checks('v', Object.entries(VERDICT), meta.verdicts)}</fieldset>
          <fieldset><legend>Debt</legend>{select('dmin', 'At least', [['25', '$25m'], ['100', '$100m'], ['250', '$250m'], ['1000', '$1bn']])}{single('unk', 'Keep companies with no debt figure')}</fieldset>
          <fieldset><legend>Filed</legend>{select('days', 'Within', [['7', '7 days'], ['30', '30 days'], ['60', '60 days'], ['90', '90 days']])}</fieldset>
          {fold('Tactics and events', !!q.tag, checks('tag', Object.entries(TAG), meta.tags))}
          {fold('Filing level', !!q.lv, checks('lv', lastFirst(Object.entries(OPTIONS.lv)), meta.levels))}
          {fold('Industry', !!q.ind, checks('ind', Object.keys(meta.industries).sort().map((i) => [i, i]), meta.industries))}
          {fold('Filing signal', !!q.sig, checks('sig', Object.entries(SIGNAL), meta.signals))}
          {fold('Severity tier', !!q.t, checks('t', Object.entries(OPTIONS.t)))}
          {fold('Leave out caution flags', !!q.xf, checks('xf', Object.entries(FLAG), meta.flags))}
          {fold('Ratios and cluster', !!(q.smin || q.cov || q.z || q.run || q.wl || q.nw), <>
            {single('wl', 'On the ratio watchlist')}{single('nw', 'New to it this quarter')}
            {select('smin', 'Cluster strength at least', [['5', '5'], ['8', '8'], ['12', '12']])}
            {select('cov', 'EBIT / interest below', [['1', '1×'], ['0', '0×'], ['-5', '−5×']])}
            {select('z', 'Altman Z″ below', [['1.1', '1.1'], ['0', '0'], ['-5', '−5']])}
            {select('run', 'Runway below', [['12', '12 months'], ['6', '6 months']])}
            <p className="small muted">Ratio filters cover only the {meta.radar.flagged} watchlist names.</p></>)}
        </form>

        <div>
          <div className="tools">
            <h2 aria-live="polite">{fmtCount(results.rows.length)} {noun[+(results.rows.length !== 1)]}</h2>
            <button type="button" className="btn mob" aria-expanded={railOpen} onClick={() => setRailOpen(!railOpen)}>{railOpen ? 'Hide filters' : 'Filters'}</button>
            <Segmented label="Show" value={byCompany ? 'c' : 'f'} onChange={show} options={[['f', 'Filings'], ['c', 'Companies']]} />
            <label className="fld"><select aria-label="Sort by" value={q.sort ?? ''} onChange={(e) => update({ sort: e.target.value || undefined })}>{sorts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
          </div>
          {chips.length > 0 && <div className="chips">{chips.map((c) => <button key={c.label} type="button" onClick={c.drop} aria-label={`Remove ${c.label}`}>{c.label} ×</button>)}
            <Link to={exploreLink({ g: q.g })}>Clear all</Link></div>}
          {phases && <p className="small muted">Rank 1 is the company most likely to move down from its phase within 12 months. EBIT, interest and EBITDA are the last four quarters.</p>}
          {results.hidden > 0 && <p className="small muted">The debt filter leaves out {fmtCount(results.hidden)} {noun[+(results.hidden !== 1)]} with no debt figure in XBRL. Tick “Keep companies with no debt figure” to bring them back.</p>}

          {!results.rows.length ? <p className="stub">Nothing matches all of these. Remove a filter to widen the search.</p> : results.kind === 'c' ? (
            <table className="cards">
              <thead><tr><th>Company</th>{phases ? <><th>Phase and rank</th><th>Filings behind it</th><th className="n">EBIT / interest</th><th className="n">Net debt / EBITDA</th></> : <><th>Filing level</th>{ratios ? <><th className="n">Altman Z″</th><th className="n">EBIT / interest</th><th className="n">Net debt / EBITDA</th><th className="n">Runway</th></>
                : <><th>Phase and rank</th><th>Worst verdict, 90 days</th><th className="n">Cluster</th></>}</>}<th className="n">Debt</th></tr></thead>
              <tbody>{results.rows.slice(0, shown).map((c) => (phases ? <PhaseRow key={c.c} c={c} /> : <CompanyRow key={c.c} c={c} ratios={ratios} />))}</tbody>
            </table>
          ) : (
            <table className="cards">
              <thead><tr><th className="when">Filed</th><th>Company</th><th>Verdict</th><th>Tactics, or the signal that fired</th><th className="n">Debt</th></tr></thead>
              <tbody>{results.rows.slice(0, shown).map((f) => {
                const c = byCik.get(f.c)!;
                return (
                  <tr key={f.a}>
                    <td className="nowrap">{fmtDate(f.d)} <span className="small muted">{f.f}</span></td><td><CompanyLink c={c} /></td><td><VerdictMark v={f.v} /></td>
                    <td className="w">{f.g.length ? <Tags tags={f.g} max={4} /> : <span className="small muted">{f.s.map((s) => SIGNAL[s] ?? s).join(', ')}</span>}</td>
                    <td className="n" data-l="Debt">{fmtMoney(c.debt)}</td>
                  </tr>
                );
              })}</tbody>
            </table>
          )}
          <div className="foot">
            {results.rows.length > shown && <button type="button" className="btn" onClick={() => setPages({ key, n: shown / PAGE + 1 })}>Show {Math.min(PAGE, results.rows.length - shown)} more</button>}
            <button type="button" className="link" onClick={copy}>{copied === key && copied !== '' ? 'Link copied' : 'Copy link to this view'}</button>
          </div>
        </div>
      </div>
    </>
  );
};

const RadarExplore = () => (
  <RadarPage title="Explore the Distress Radar" description="Filter every scored SEC distress filing by verdict, tactic, industry, debt and date, and share the result as a link.">
    {(radar) => <Explore radar={radar} />}
  </RadarPage>
);
export default RadarExplore;
