/** /trackers/distress-radar: what was filed, where companies stand, and whether the Radar works. */
import { useState } from 'react';
import { Link } from 'react-router-dom';
import { BASE, PHASES, SIGNAL, VERDICT, companyPath, daysBefore, exploreLink, fmtCount, fmtCoverage, fmtDate, fmtMoney, fmtRunway, phaseSignals, type Radar } from './data';
import { CompanyLink, Level, PhaseMark, RadarPage, Segmented, Tags, VerdictMark } from './parts';

const Today = ({ radar: { meta, companies, filings, byCik } }: { radar: Radar }) => {
  const [span, setSpan] = useState<'day' | 'week'>('day');
  const [min, setMin] = useState<'25' | '250'>('25');
  const [all, setAll] = useState(false);
  const [from, setFrom] = useState(1);
  const big = (debt: number | null) => debt != null && debt >= +min;

  const since = span === 'day' ? meta.newest : daysBefore(meta.newest, 6);
  const read = filings.filter((f) => f.d >= since);
  const hot = read.filter((f) => f.h).map((f) => ({ f, c: byCik.get(f.c)! }));
  const shown = hot.filter(({ c }) => all || big(c.debt)).sort((a, b) => b.f.d.localeCompare(a.f.d) || (b.c.debt ?? 0) - (a.c.debt ?? 0));
  const clusters = companies.filter((c) => c.lv < 5 && c.st > 0 && big(c.debt)).sort((a, b) => b.st - a.st || b.debt! - a.debt!).slice(0, 12);
  const top = clusters[0]?.st ?? 1;
  const ph = meta.phases, test = ph.tests[from], standing = ph.counts.reduce((a, b) => a + b, 0);
  const fallers = companies.filter((c) => c.p?.ph === from && c.p.rank! <= 10).sort((a, b) => a.p!.rank! - b.p!.rank!);
  const { backtest: bt, liveRecord: rec } = meta.radar;

  return (
    <>
      <h1>Distress Radar</h1>
      <p className="lede">What US companies told the SEC about running out of room. Filings through {fmtDate(meta.newest, true)}; ratios as of {fmtDate(meta.radar.asOf, true)}.</p>

      <section className="first">
        <div className="head">
          <div>
            <h2>{span === 'day' ? `New on ${fmtDate(meta.newest)}` : 'New in the last seven days'}</h2>
            <p>{hot.length} of {read.length} filings read as real distress or a restructuring move.</p>
          </div>
          <div className="tools">
            <Segmented<'day' | 'week'> label="Period" value={span} onChange={setSpan} options={[['day', 'Latest day'], ['week', 'Seven days']]} />
            <Segmented label="Minimum debt" value={min} onChange={(m) => { setMin(m); setAll(false); }} options={[['25', '$25m+'], ['250', '$250m+']]} />
          </div>
        </div>
        <div className="new">
          {shown.map(({ f, c }) => (
            <article key={f.a} className="item">
              <div><h3><Link to={companyPath(c.c)}>{c.n}</Link></h3>{c.p ? <PhaseMark p={c.p} /> : <Level n={c.lv} />}</div>
              <div className="m"><p>{f.h}</p><div className="marks"><VerdictMark v={f.v} /><Tags tags={f.g} /></div></div>
              <div className="r"><b>{fmtMoney(c.debt)}</b><small className="muted">debt, {f.f}, {fmtDate(f.d)}</small></div>
            </article>
          ))}
          {!shown.length && <p className="none">{hot.length ? 'No filing meets this debt cut. Lower it, or widen the period.' : 'No filing read as real distress or a restructuring move. Widen the period.'}</p>}
        </div>
        {(all || hot.length > shown.length) && (
          <button type="button" className="link" onClick={() => setAll(!all)}>
            {all ? `Show only $${min}m+` : `Show ${hot.length - shown.length} more: under $${min}m of debt, or no debt figure found`}
          </button>
        )}
      </section>

      <section>
        <div className="head"><div><h2>Where {fmtCount(standing)} companies stand</h2>
          <p>Every non-financial filer with $100m or more of debt or liabilities, placed by its balance sheet and its filings through {fmtDate(ph.eventsThrough, true)}. Pick a phase to see its names in order of risk.</p></div></div>
        <div className="ladder five">
          {PHASES.map((l, i) => (
            <Link key={l.name} to={exploreLink({ g: 'c', ph: [String(i)], sort: 'phase' })} style={{ borderColor: l.color }}>
              <b>{fmtCount(ph.counts[i])}</b><span>{l.name}</span><small>{l.rule}{i === 2 && ` ${ph.reliefOnly} have covenant relief only.`}</small>
              {i > 0 && <small className="moved">{ph.worse[i]} fell into it since {fmtDate(ph.prevQuarterEnd)}</small>}
            </Link>
          )).reverse()}
        </div>
      </section>

      <section>
        <div className="head"><div><h2>Next to fall</h2>
          <p>The companies most likely to move down a phase within 12 months. In past tests, {test.fifth_rate_pct[0].toFixed(0)}% of the riskiest fifth of {PHASES[from].name.toLowerCase()} companies {PHASES[from].next}, against {test.all_rate_pct.toFixed(0)}% of all of them.</p></div>
          <Segmented label="Starting phase" value={String(from)} onChange={(v) => setFrom(+v)} options={[3, 2, 1, 0].map((i) => [String(i), PHASES[i].name])} /></div>
        <table className="cards short">
          <thead><tr><th className="n rk">Rank</th><th>Company</th><th>Filings behind it</th><th className="n">EBIT / interest</th><th className="n">Runway</th><th className="n">Debt</th></tr></thead>
          <tbody>{fallers.map((c) => (
            <tr key={c.c}>
              <td className="n rk" data-l="Rank">{c.p!.rank}</td>
              <td><CompanyLink c={c} /><div className="muted small">{c.ind}</div></td>
              <td className="w small">{phaseSignals(c.p!)}</td>
              <td className="n" data-l="EBIT / interest">{fmtCoverage(c.p!.cov)}</td>
              <td className="n" data-l="Runway">{c.p!.run === 999 ? 'No cash burn' : c.p!.run == null ? 'n/a' : fmtRunway(c.p!.run)}</td>
              <td className="n" data-l="Debt">{fmtMoney(c.debt)}</td>
            </tr>
          ))}</tbody>
        </table>
        <Link className="small" to={exploreLink({ g: 'c', ph: [String(from)], sort: 'phase' })}>See all {fmtCount(ph.counts[from])} {PHASES[from].name.toLowerCase()} companies</Link>
      </section>

      <section>
        <div className="head"><div><h2>Pre-filing radar</h2>
          <p>Strongest filing clusters among companies with ${min}m+ of debt and no bankruptcy 8-K. Color is the most serious verdict in 90 days, because a cluster can also be an accounting problem.</p></div>
          <Link className="small" to={exploreLink({ g: 'c', smin: '8', lv: ['0', '1', '2', '3', '4'], sort: 'cluster' })}>See all clusters</Link></div>
        <table className="cards short">
          <thead><tr><th>Company</th><th className="cl">Cluster strength</th><th>Signals</th><th>Phase</th><th className="n">Debt</th></tr></thead>
          <tbody>{clusters.map((c) => (
            <tr key={c.c}>
              <td><CompanyLink c={c} /><div className="muted small">{c.ind}</div></td>
              <td className="w"><div className={`meter ${c.worst ?? ''}`}><i style={{ width: `${(c.st / top) * 70}%` }} /><b>{c.st.toFixed(1)}</b></div>
                <span className="small muted">{c.worst ? VERDICT[c.worst] : 'No filing in 90 days'}</span></td>
              <td className="w small">{c.types.map((t) => SIGNAL[t] ?? t).join(', ')}</td>
              <td>{c.p ? <PhaseMark p={c.p} /> : <span className="small muted">No phase</span>}</td>
              <td className="n">{fmtMoney(c.debt)}</td>
            </tr>
          ))}</tbody>
        </table>
      </section>

      <section>
        <div className="head"><div><h2>Does it work?</h2>
          <p>The ratio score is backtested. The filing verdicts are not yet, and can’t be scored on past filings without hindsight. <Link to={`${BASE}/method`}>How we test it</Link></p></div></div>
        <div className="proof">
          {bt.lift_12m != null && <div><b>{bt.lift_12m.toFixed(1)}×</b><p>as likely as average to file within 12 months, for companies in the top tenth (2017–2026)</p></div>}
          {bt.auc_12m != null && <div><b>{bt.auc_12m.toFixed(2)}</b><p>AUC at 12 months, where 0.50 is a coin flip</p></div>}
          <div><b>{rec.flaggedBefore} of {rec.inUniverse}</b><p>scored companies that filed in the last year were on the list first. {rec.filings12m - rec.inUniverse} other filers were never scored.</p></div>
          <div><b>{meta.lead.warned} of {meta.lead.petitions}</b><p>new petitions since {fmtDate(meta.oldest)} had an earlier filing signal{meta.lead.medianDays != null && `, a median of ${meta.lead.medianDays} days before`}</p></div>
        </div>
      </section>
    </>
  );
};

const RadarToday = () => (
  <RadarPage title="Distress Radar" description="US companies in financial distress, read daily from their SEC filings and ranked weekly by a backtested ratio score.">
    {(radar) => <Today radar={radar} />}
  </RadarPage>
);
export default RadarToday;
