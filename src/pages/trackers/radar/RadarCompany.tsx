/** /trackers/distress-radar/company/:cik: one company's level, filings, ratios, debt and peers. */
import type { ReactNode } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  BASE, EVENT, FLAG, LEVELS, PHASES, daysBefore, edgarUrl, excerpt, exploreLink, fmtChange, fmtCount, fmtCoverage, fmtDate, fmtLeverage, fmtMoney, fmtRunway, fmtZ, phaseName, phaseWhy, useFilingText,
  type Company, type Filing, type FilingText, type Phase, type Radar,
} from './data';
import { CompanyLink, Level, LevelRules, PhaseMark, PhaseRules, Pips, RadarPage, Tags, VerdictMark } from './parts';

const Input = ({ label, children }: { label: string; children: ReactNode }) => <div className="inp"><dt>{label}</dt><dd>{children}</dd></div>;

const Event = ({ f, t }: { f: Filing; t: FilingText }) => (
  <article className={`ev ${f.v}`}>
    <time dateTime={f.d}>{fmtDate(f.d)}</time><span className="dot" />
    <div className="body">
      <div className="top"><VerdictMark v={f.v} /><span className="small muted">{f.f}, {f.k} confidence</span></div>
      <Tags tags={f.g} />
      <div className="pair">
        <p>{t.reason}</p>
        {t.quote && <blockquote>“{t.quote}”<cite>{t.src}, {t.ok ? 'quote matched to the filing' : 'quote not matched to the filing'}</cite></blockquote>}
      </div>
      {f.r.length > 0 && <p className="small muted">Caution flags: {f.r.map((r) => FLAG[r] ?? r).join(', ')}</p>}
      <details><summary>{t.tactics.length ? 'What to check, and why these tags' : 'What to check'}</summary><p>{t.next}</p>
        {t.tactics.length > 0 && <ul>{t.tactics.map((w) => <li key={w} className="small">{w}</li>)}</ul>}</details>
      <p className="small"><a href={t.url} target="_blank" rel="noopener noreferrer">Open on EDGAR</a></p>
    </div>
  </article>
);

const PhaseCard = ({ p, c, radar: { meta } }: { p: Phase; c: Company; radar: Radar }) => {
  const x = PHASES[p.ph], test = meta.phases.tests[p.ph];
  const newer = c.lv === 5 && p.ph < 4;
  return (
    <div className="card phase" style={{ borderTopColor: x.color }}>
      <div>
        <p className="small muted">Phase on {fmtDate(meta.phases.asOf, true)}</p>
        <h2 className="lvname">{phaseName(p)}</h2>
        {p.rank ? <p><b>Rank {fmtCount(p.rank)} of {fmtCount(p.of)}</b> {x.name.toLowerCase()} companies. Rank 1 is the most likely to fall further.</p>
          : <p>Stays here for 24 months from the filing, even after the company comes out of bankruptcy.</p>}
        {p.was != null && p.was !== p.ph && <p className="small">{p.was < p.ph ? 'Down' : 'Up'} from {PHASES[p.was].name.toLowerCase()} on {fmtDate(meta.phases.prevQuarterEnd)}.</p>}
        <details><summary>How phases are set</summary><PhaseRules current={p.ph} /></details>
      </div>
      <dl>
        <Input label="Why this phase">{p.why ? <>
          <b>{EVENT[p.why.s]}</b>, <a href={p.why.u} target="_blank" rel="noopener noreferrer">{p.why.f} of {fmtDate(p.why.d, true)}</a>
          {p.why.t && <blockquote>“{excerpt(p.why.t)}”</blockquote>}
          {p.ph !== 4 && <span className="small muted">Picked out by word rules, not read by a person. Open the filing before relying on it.</span>}
        </> : p.ph === 1 ? `${phaseWhy(p)}, over the last four quarters` : p.cov == null && p.lev == null ? 'No filing in 15 months shows a doubt, waiver, default or restructuring. Its interest cover and leverage aren’t tagged, so this is a weak read'
          : 'No filing in 15 months shows a doubt, waiver, default or restructuring, and the ratios we have are not strained'}</Input>
        {p.rank && test && <Input label="What the rank has meant">
          <div className="track fifths">{[1, 2, 3, 4, 5].map((i) => <u key={i} className={i === p.fifth ? 'on' : ''} />)}</div>
          In past tests, {test.fifth_rate_pct[p.fifth! - 1].toFixed(0)}% of companies in this fifth of the phase {x.next} within 12 months. For the whole phase it was {test.all_rate_pct.toFixed(0)}%.</Input>}
        <Input label="Last four quarters">EBIT / interest <b>{fmtCoverage(p.cov)}</b>, net debt / EBITDA <b>{fmtLeverage(p.lev)}</b>, Altman Z″ <b>{fmtZ(p.z)}</b>. <span className="muted">Latest report {fmtDate(p.rep, true)}.</span></Input>
        <Input label="Stock, 12 months">{p.px != null ? <><b>{fmtChange(p.px)}</b>{meta.phases.pricesThrough && <span className="muted"> to {fmtDate(meta.phases.pricesThrough, true)}.</span>} {p.rank ? 'The rank uses this, how much the price swings and how far it sits below its three-year high.' : ''}</>
          : p.rank ? 'No traded stock found, so the rank uses filings alone.' : 'No traded stock found.'}</Input>
        {p.mk && <Input label="Debt, as funds value it"><b>{p.mk.p.toFixed(0)} cents on the dollar</b>{p.mk.lo < p.mk.p - 2 && <>, lowest {p.mk.lo.toFixed(0)}</>}{p.mk.s != null && p.mk.s < 40 && <>, a yield about {p.mk.s.toFixed(1)} points {p.mk.s < 0 ? 'under' : 'over'} Treasuries</>}.
          {p.mk.df ? <> {p.mk.df} of the holdings {p.mk.df === 1 ? 'is' : 'are'} marked in default.</> : null}
          <span className="muted"> The middle of {p.mk.n} bond and loan holdings in {p.mk.f} mutual fund reports, the newest for {fmtDate(p.mk.d, true)}. Shown for reference; the rank doesn’t use it.</span></Input>}
        <Input label="Signals, 12 months">{p.sig.length ? <span className="tags">{p.sig.map(([k, n]) => <span key={k} className="tag">{EVENT[k]}{n > 1 && ` ×${n}`}</span>)}</span> : 'None'}</Input>
        {p.relief && <Input label="Read this first">Covenant relief alone is the milder half of the distressed phase. In our tests it went with about half the usual odds of a restructuring.</Input>}
        {newer && <Input label="Bankruptcy 8-K">{c.why.replace(/\d{4}-\d\d-\d\d/, (d) => fmtDate(d, true))}. The phase counts only filings that name this company as the debtor, and updates weekly.</Input>}
      </dl>
    </div>
  );
};

const Profile = ({ c, radar }: { c: Company; radar: Radar }) => {
  const { meta, companies, filingsOf } = radar;
  const { text, failed } = useFilingText(c.c);
  const filings = filingsOf.get(c.c) ?? [];
  const x = c.ratio;
  const stale = x && x.lastFiled < daysBefore(meta.radar.asOf, 100);
  const next = filings.filter((f) => f.d >= meta.cutoff && f.v !== 'likely_false_alarm').slice(0, 3);
  const clash = c.debtSrc === 'feed' && c.debtR != null && (c.debtR > c.debt! * 2 || c.debtR < c.debt! / 2);
  const peers = companies.filter((p) => p.ind === c.ind && p.c !== c.c && p.lv > 0)
    .sort((a, b) => +!!b.ratio - +!!a.ratio || b.lv - a.lv || (b.debt ?? 0) - (a.debt ?? 0)).slice(0, 7);
  const industry = exploreLink({ g: 'c', ind: [c.ind] });

  return (
    <>
      <p className="crumb"><Link to={BASE}>Distress Radar</Link> / <Link to={industry}>{c.ind}</Link></p>
      <h1>{c.n}</h1>
      <p className="ids">
        {c.tk && <><b>{c.tk}</b>, </>}{c.tko.length > 0 && `also ${c.tko.join(', ')}, `}{c.tkw.length > 0 && `warrants or units ${c.tkw.join(', ')}, `}{c.sic && `${c.sic}, `}
        <a href={edgarUrl(c.c)} target="_blank" rel="noopener noreferrer">CIK {c.c} on EDGAR</a>
      </p>
      {stale && <div className="note"><b>Old numbers.</b> The latest XBRL filing behind these ratios is dated {fmtDate(x.lastFiled, true)}. A newer report is late or not yet tagged.</div>}

      {c.p && <PhaseCard p={c.p} c={c} radar={radar} />}

      <div className="card">
        <div>
          <p className="small muted">Filing level, last 90 days</p>
          <Pips n={c.lv} big /><h2 className="lvname">{LEVELS[c.lv].name}</h2>
          {!c.p && <p className="small muted">No phase: the company has under $100m of debt and liabilities, is a financial, or has no recent 10-Q or 10-K.</p>}
          <p>{c.why.replace(/\d{4}-\d\d-\d\d/, (d) => fmtDate(d, true))}.</p>
          <details><summary>How the level is set</summary>
            <p className="small muted">The first rule that fits, from the top. The levels say how far along a company is. They are not default odds and not a credit rating.</p>
            <LevelRules current={c.lv} /></details>
        </div>
        <dl>
          <Input label="Ratio rank">{x ? <>
            <div className="track"><u /><i style={{ left: `calc(${x.pctl * 100}% - 2px)` }} /></div>
            Riskier than {Math.min(99, Math.floor(x.pctl * 100))}% of {fmtCount(meta.radar.scored)} scored companies{x.tier && <>. Flag: <b>{x.tier}</b></>}{x.new && '. New to the list this quarter'}
          </> : <span className="muted">Not on the ratio watchlist. Either it isn’t scored (under $250m of debt, a bank or REIT, or a missing figure) or it sits outside the riskiest tenth.</span>}</Input>
          <Input label="Filing cluster">{c.st ? <><b>{c.st.toFixed(1)}</b>, from {c.sig} signals between {fmtDate(c.ws)} and {fmtDate(c.we)}</> : 'No cluster: fewer than two signals in 90 days'}</Input>
          <Input label="Latest verdict">{c.lastv ? <><VerdictMark v={c.lastv} /> on {fmtDate(c.last)}
            {c.worst && c.worst !== c.lastv && <><br /><span className="muted">Most serious in 90 days:</span> <VerdictMark v={c.worst} /></>}</> : 'No scored filing'}</Input>
          <Input label="Active tactics">{c.tags.length ? <Tags tags={c.tags} max={20} /> : 'None in the last 90 days'}</Input>
          <Input label="Funded debt"><b>{fmtMoney(c.debt)}</b>{clash && <span className="alert">. Sources disagree: the ratio file has {fmtMoney(c.debtR)}</span>}</Input>
        </dl>
      </div>

      {filings.length > 0 && !text && <p className="muted" role="status">{failed ? 'The filing details didn’t load. Reload the page to try again.' : 'Loading the filing details…'}</p>}

      {text && next.length > 0 && (
        <section><div className="head"><h2>What to check next</h2></div>
          <ol className="next">{next.map((f) => <li key={f.a}><p>{text[f.a].next}</p><span className="small muted">From the {f.f} of {fmtDate(f.d)}</span></li>)}</ol></section>
      )}

      <section>
        <div className="head"><h2>Ratios, last fiscal year</h2></div>
        {x ? <>
          <dl className="figs">
            <div><dt>Altman Z″</dt><dd>{fmtZ(x.altman)}</dd><dd className="hint">Below 1.1 is the distress zone</dd></div>
            <div><dt>EBIT / interest</dt><dd>{fmtCoverage(x.coverage)}</dd><dd className="hint">Below 1× means operating profit doesn’t cover interest</dd></div>
            <div><dt>Net debt / EBITDA</dt><dd>{fmtLeverage(x.netLeverage)}</dd><dd className="hint">{(x.netLeverage ?? 0) >= 999 ? 'Negative EBITDA, so no multiple' : 'Years of EBITDA to repay net debt'}</dd></div>
            <div><dt>Cash runway</dt><dd>{fmtRunway(x.runwayMonths)}</dd><dd className="hint">Cash divided by monthly free cash burn</dd></div>
          </dl>
          <div className="note"><b>These can lag.</b> EBIT, interest, EBITDA and cash flow come from the last full fiscal year. A turn in recent quarters doesn’t show yet.</div>
        </> : <p className="stub">Not on the ratio watchlist, so there is no full ratio set.{c.p && ' The phase box above has the last four quarters.'}</p>}
      </section>

      <section>
        <div className="head"><h2>Filing timeline</h2>{filings.length > 0 && <span className="muted small">{filings.length} scored filing{filings.length > 1 && 's'} since {fmtDate(meta.oldest)}</span>}</div>
        {!filings.length ? <p className="stub">No distress filing in the daily feed, which starts {fmtDate(meta.oldest, true)}.</p> : text && <>
          {filings.slice(0, 3).map((f) => <Event key={f.a} f={f} t={text[f.a]} />)}
          {filings.length > 3 && <details className="older"><summary>Show {filings.length - 3} older filing{filings.length > 4 && 's'}</summary>{filings.slice(3).map((f) => <Event key={f.a} f={f} t={text[f.a]} />)}</details>}
        </>}
      </section>

      <section>
        <div className="head"><h2>Debt</h2></div>
        <p>{c.debt != null ? <>Funded debt of <b>{fmtMoney(c.debt)}</b>, {c.debtSrc === 'feed' ? 'the largest debt figure tagged in its last four quarter-end balance sheets' : c.debtSrc === 'ratio' ? 'from the ratio file' : 'added up from its latest balance sheet'}.</> : 'No debt figure found in XBRL. That is a gap in the tags, not proof of no debt.'}
          {x && (x.maturities24mM != null ? <> <b>{fmtMoney(x.maturities24mM)}</b> falls due within 24 months.</> : ' Maturities aren’t tagged.')}</p>
        {clash && <div className="note">Our two sources disagree by more than double: {fmtMoney(c.debt)} against {fmtMoney(c.debtR)}. Check the balance sheet before using either.</div>}
        <p className="stub">Not shown here: year-by-year maturities, coupons, liens and seniority, covenant levels.</p>
      </section>

      {peers.length > 0 && c.ind !== 'Not classified' && (
        <section>
          <div className="head"><div><h2>Peers in {c.ind.toLowerCase()}</h2><p>Names with a live signal. Ratios are published only for the riskiest tenth, so a blank is not a clean bill of health.</p></div>
            <Link className="small" to={industry}>All in this industry</Link></div>
          <table className="cards">
            <thead><tr><th>Company</th><th>Phase</th><th className="n">Altman Z″</th><th className="n">EBIT / interest</th><th className="n">Runway</th><th className="n">Cluster</th><th className="n">Debt</th></tr></thead>
            <tbody>{[c, ...peers].map((p) => (
              <tr key={p.c} className={p === c ? 'self' : ''}>
                <td>{p === c ? <b>{p.n}</b> : <CompanyLink c={p} />}</td><td>{p.p ? <PhaseMark p={p.p} /> : <Level n={p.lv} />}</td>
                {p.ratio ? <><td className="n" data-l="Z″">{fmtZ(p.ratio.altman)}</td><td className="n" data-l="EBIT / interest">{fmtCoverage(p.ratio.coverage)}</td><td className="n" data-l="Runway">{fmtRunway(p.ratio.runwayMonths)}</td></>
                  : <><td className="n" /><td className="n" /><td className="n" /></>}
                <td className="n" data-l="Cluster">{p.st ? p.st.toFixed(1) : '0'}</td><td className="n" data-l="Debt">{fmtMoney(p.debt)}</td>
              </tr>
            ))}</tbody>
          </table>
        </section>
      )}
    </>
  );
};

const RadarCompany = () => {
  const cik = (useParams().cik ?? '').replace(/^0+/, '');
  return (
    <RadarPage title="Company distress profile" description="A company's distress level, filings, ratios, debt and peers, read from its SEC filings.">
      {(radar) => {
        const c = radar.byCik.get(cik);
        return c ? <Profile key={cik} c={c} radar={radar} />
          : <><h1>No such company</h1><p className="lede">Nothing we have scored matches this address. Search for a name or ticker above.</p></>;
      }}
    </RadarPage>
  );
};
export default RadarCompany;
