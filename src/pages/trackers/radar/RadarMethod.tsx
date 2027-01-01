/** /trackers/distress-radar/method: coverage, scoring, tests, limits and the live record. */
import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { PHASES, VERDICT, companyPath, fmtCount, fmtDate, type Radar, type RecordRow, type Verdict } from './data';
import { LevelRules, PhaseRules, RadarPage, VerdictMark } from './parts';

const Topic = ({ title, children }: { title: string; children: ReactNode }) => <section className="meth"><h2>{title}</h2><div>{children}</div></section>;
const CHAPTER: Record<string, string> = { chapter_11: 'Ch. 11', chapter_15: 'Ch. 15', chapter_7: 'Ch. 7' };
const outcome = (r: RecordRow) => (r.flaggedBefore ? `Yes, from ${fmtDate(r.firstFlag, true)} (${r.leadMonths} months ahead)`
  : r.inUniverse ? 'No, scored but not in the top tenth' : r.status === 'missing' ? 'Not scored: a needed figure is missing from its XBRL' : 'Outside the universe');

const Method = ({ radar: { meta, byCik } }: { radar: Radar }) => {
  const { radar: r, verdicts, flags, lead } = meta;
  const bt = r.backtest, ph = meta.phases;
  const most = Math.max(...Object.values(verdicts));
  const weeks = Math.round((Date.parse(meta.newest) - Date.parse(meta.oldest)) / 6048e5);
  return (
    <>
      <h1>Method</h1>
      <p className="lede">The Radar places each company in a phase and ranks it there. A simpler ratio score and a daily filing reader sit beside it. Each has been tested to a different standard.</p>

      <Topic title="Phases">
        <p>Each week {fmtCount(ph.counts.reduce((a, b) => a + b, 0))} non-financial filers with $100m or more of debt or liabilities get a phase. The first rule that fits, from the top, wins.</p>
        <PhaseRules />
        <p>Word rules find the filing sentences, and every company page shows the sentence it used. The rules make mistakes: they can pick up another company’s forbearance or an old one. On December 29, 2026 we read the matched sentence for each restructuring and distressed name and removed the wrong ones we found. Names added since then have not had that check.</p>
        <p>Distressed holds two kinds of company. {ph.reliefOnly} of the {ph.counts[2]} are there on covenant relief alone, which in our tests went with about half the usual odds of a restructuring. They are labeled “Covenant relief”.</p>
        <p>Healthy means no warning found. {ph.blind} of those companies tag neither interest cover nor leverage, so only their filings were checked. A subsidiary that files a joint report with its parent can also show the parent’s debt.</p>
      </Topic>
      <Topic title="Rank within a phase">
        <p>One model per step orders the companies in each phase by how likely they are to fall to the next one within 12 months. It uses ratios over the last four quarters, their one-year change, and counts of filings such as listing notices, late reports and going-concern doubts. It also uses three readings of the stock price: the change over one year, how much the price swings, and how far it sits below its three-year high. The models are fixed; the weekly run doesn’t refit them.</p>
        <p>The stock usually falls before the filings show trouble: in the year before a company first counted as distressed, its stock had typically lost 46%. {ph.priced != null && ph.pricesThrough ? <>This week {fmtCount(ph.priced)} companies were ranked with prices to {fmtDate(ph.pricesThrough, true)}. The rest have no traded stock we could find and are ranked on filings alone.</> : <>This week’s prices were not available, so every company is ranked on filings alone.</>} Prices come from Yahoo Finance.</p>
        <p>Where mutual funds hold a company’s bonds or loans, its page shows what they value that debt at, from the funds’ quarterly reports to the SEC (Form N-PORT). These figures are several months old by the time the SEC publishes them. We tested them as an input to the rank, including for companies with no traded stock, and they added nothing reliable, so they are shown for reference only.</p>
        <p>We tested them on 2015 to 2025, each year scored by a model that had seen only earlier years. AUC is the chance that a company that fell was ranked above one that didn’t; 0.50 is a coin flip.</p>
        <table className="cards short"><thead><tr><th>Companies that were</th><th className="n">Riskiest fifth fell</th><th className="n">Safest fifth fell</th><th className="n">All fell</th><th className="n">AUC</th><th className="n">Without prices</th><th className="n">Ratio score AUC</th></tr></thead>
          <tbody>{ph.tests.map((t, i) => (
            <tr key={PHASES[i].name}><td><b>{PHASES[i].name}</b><div className="small muted">{PHASES[i].next}</div></td><td className="n" data-l="Riskiest fifth">{t.fifth_rate_pct[0].toFixed(1)}%</td><td className="n" data-l="Safest fifth">{t.fifth_rate_pct[4].toFixed(1)}%</td>
              <td className="n" data-l="All">{t.all_rate_pct.toFixed(1)}%</td><td className="n" data-l="AUC">{t.auc.toFixed(2)}</td><td className="n" data-l="Without prices">{t.auc_filings != null ? t.auc_filings.toFixed(2) : 'n/a'}</td><td className="n" data-l="Ratio score">{t.auc_ratio_score.toFixed(2)}</td></tr>
          ))}</tbody></table>
        <p>We show ranks, not odds. In the last two phases the model’s own odds ran too high. The price test used prices from SEC settlement records, which include delisted stocks; the weekly run takes them from Yahoo Finance. A better rank has not meant a profitable trade: in the same tests, selling short the riskiest names showed no reliable return.</p>
      </Topic>
      <Topic title="Who else is covered">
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
      <Topic title="Filing levels">
        <p>The filing level looks only at the last 90 days, and covers small companies that have no phase. It takes the first rule that fits, from the top. It says how far along a company is, not how likely it is to default.</p>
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
  <RadarPage title="How the Distress Radar works" description="The phases, the rank in each phase and its backtest, how filings are read and checked, and the live record against new bankruptcies.">
    {(radar) => <Method radar={radar} />}
  </RadarPage>
);
export default RadarMethod;
