/** /trackers/distress-radar/method: coverage, scoring, tests, limits and the live record. */
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { VERDICT, companyPath, fmtCount, fmtDate, type Radar, type RecordRow, type Verdict } from './data';
import { LevelRules, RadarPage, VerdictMark } from './parts';

const Topic = ({ title, children }: { title: string; children: ReactNode }) => <section className="meth"><h2>{title}</h2><div>{children}</div></section>;
const CHAPTER: Record<string, string> = { chapter_11: 'Ch. 11', chapter_15: 'Ch. 15', chapter_7: 'Ch. 7' };
const outcome = (r: RecordRow) => (r.flaggedBefore ? `Yes, from ${fmtDate(r.firstFlag, true)} (${r.leadMonths} months ahead)`
  : r.inUniverse ? 'No, scored but not in the top tenth' : r.status === 'missing' ? 'Not scored: a needed figure is missing from its XBRL' : 'Outside the universe');

const Method = ({ radar: { meta, byCik } }: { radar: Radar }) => {
  const { radar: r, verdicts, flags, lead } = meta;
  const bt = r.backtest;
  const most = Math.max(...Object.values(verdicts));
  const weeks = Math.round((Date.parse(meta.newest) - Date.parse(meta.oldest)) / 6048e5);
  return (
    <>
      <h1>Method</h1>
      <p className="lede">Two systems feed the Radar. One ranks balance sheets. The other reads filings. They cover different companies and have been tested to different standards.</p>

      <Topic title="Who is covered">
        <p>The ratio score covers {fmtCount(r.universe)} US filers outside banks, insurers, lenders and REITs with at least $250m of debt or liabilities. {fmtCount(r.scored)} had every figure it needs, and the riskiest tenth, {r.flagged}, make the watchlist. Companies already in a bankruptcy case are left out for 24 months.</p>
        <p>The filing feed has no size floor. It holds {fmtCount(meta.nFilings)} filings from {fmtCount(meta.nIssuers)} companies since {fmtDate(meta.oldest, true)}, most of them small.</p>
      </Topic>
      <Topic title="Ratio score">
        <div className="formula">Score = average percentile rank of Altman Z″, EBIT ÷ interest, and net debt ÷ EBITDA</div>
        <p>Nothing is fitted to past bankruptcies. {bt.lift_12m != null && bt.top_decile_precision_12m_pct != null && bt.base_rate_12m_pct != null && <>From 2017 to 2026 the top tenth filed within 12 months {bt.top_decile_precision_12m_pct.toFixed(2)}% of the time, against {bt.base_rate_12m_pct.toFixed(2)}% for all: {bt.lift_12m.toFixed(1)} times as often. </>}Most companies on the list still do not file.</p>
        <p>EBIT, interest, EBITDA and cash flow come from the last full fiscal year, so they can be up to a year old. A company whose recent quarters improved or collapsed can look better or worse here than it is. The test and the live list use only facts filed on or before each date.</p>
      </Topic>
      <Topic title="Filing signals">
        <p>Rules pick out bankruptcy, default, delisting and restatement 8-Ks, late 10-Qs and 10-Ks, going-concern language, forbearance, amendments, exchanges and T-3 indentures. No model is involved at this step. Two or more signals inside 90 days make a cluster, weighted by severity.</p>
      </Topic>
      <Topic title="Verdicts">
        <p>Claude, an AI model, reads the relevant text of each filing and gives one verdict, a confidence, tags, a short reason, a key quote and what to check next. {fmtCount(meta.secondReads)} harder filings got a second read by the same model. Verdicts can be wrong, so read the filing before acting on one.</p>
        <table><tbody>{(Object.keys(VERDICT) as Verdict[]).map((v) => (
          <tr key={v}><td><VerdictMark v={v} /></td><td className="bars"><div className={`meter ${v}`}><i style={{ width: `${((verdicts[v] ?? 0) / most) * 80}%` }} /><b>{fmtCount(verdicts[v] ?? 0)}</b></div></td></tr>
        ))}</tbody></table>
      </Topic>
      <Topic title="Quote check">
        <p>Code looks for each key quote word for word in the stored filing text. A miss triggers one retry, then the verdict drops to unclear. {fmtCount(meta.quotesMatched)} of {fmtCount(meta.nFilings)} filings have a matched quote{meta.noQuote > 0 && `, and ${meta.noQuote} have no quote`}.</p>
        <p>A matching quote proves the words are in the filing. It doesn’t prove the verdict is right.</p>
      </Topic>
      <Topic title="Caution flags">
        <p>Rules mark filings that often turn out to be false alarms, such as {fmtCount(flags.early_stage_going_concern ?? 0)} going-concern filings from companies with little debt, or {fmtCount(flags.exhibit_only_mention ?? 0)} where the phrase sits only in an exhibit. A flag never removes a filing. You can leave flags out in Explore, and the debt filters always say what they hide.</p>
      </Topic>
      <Topic title="Levels">
        <p>The level takes the first rule that fits, from the top. It says how far along a company is, not how likely it is to default.</p>
        <LevelRules />
        <p>We don’t use letter grades. A letter implies a tested default rate for each grade and reads like an agency rating. These rules are new and untested.</p>
      </Topic>
      <Topic title="No hindsight">
        <p>The model may already know how a past company ended up, so verdicts are never used in a backtest. Only the ratios and the rule-based signals, each as it stood on the day, can be tested on history. Verdicts can only be judged on filings scored as they arrive.</p>
        <p>Since {fmtDate(meta.oldest, true)}, {lead.warned} of {lead.petitions} companies with a new petition had an earlier rule-based signal. The feed reaches back only {weeks} weeks, so an earlier warning would not be counted.</p>
      </Topic>

      <section>
        <div className="head"><div><h2>The live record</h2><p>Every company that filed a bankruptcy 8-K (Item 1.03) in the last 12 months, checked against the ratio watchlists from the 13 months before its first filing.</p></div></div>
        <table className="cards record">
          <thead><tr><th>Filed</th><th>Company</th><th>Type</th><th>On the list before?</th></tr></thead>
          <tbody>{meta.record.map((x) => (
            <tr key={x.cik + x.date} className={x.inUniverse ? '' : 'muted'}>
              <td className="nowrap">{fmtDate(x.date, true)}</td><td>{byCik.has(x.cik) ? <Link to={companyPath(x.cik)}>{x.name}</Link> : <a href={x.url} target="_blank" rel="noopener noreferrer">{x.name}</a>}</td>
              <td>{CHAPTER[x.chapter] ?? x.chapter}</td><td className={x.flaggedBefore ? 'w hit' : 'w'}>{outcome(x)}</td>
            </tr>
          ))}</tbody>
        </table>
      </section>
    </>
  );
};

const RadarMethod = () => (
  <RadarPage title="How the Distress Radar works" description="Coverage, the ratio score and its backtest, how filings are read and checked, and the live record against new bankruptcies.">
    {(radar) => <Method radar={radar} />}
  </RadarPage>
);
export default RadarMethod;
