import { Link } from 'react-router-dom';
import PageLayout from '@/components/PageLayout';
import { PageHeader } from '@/components/system';

/**
 * /casework — index page. Engagements Zac was inside (not analysis of
 * others' situations, which lives under /memos).
 */
const Casework = () => {
  return (
    <PageLayout
      title="Casework"
      description="Restructuring engagements I have led or advised, as case studies."
    >
      <PageHeader
        kicker="Case work"
        title="Deals I have been inside."
        dek="A restructuring I lived through, from the operator's side."
      />

      <section className="grid md:grid-cols-2 gap-6">
        <CaseCard
          kicker="Lived case · 2024–2025"
          title="Best Option Restoration"
          summary="A $300K-raised restoration company that scaled from $0 to $100K in monthly revenue within 5 months, hit a 90–120 day collection crunch with insurance carriers, and spent 18 months managing creditors before returning most investor capital through an orderly wind-down."
          to="/casework/restoration"
          cta="Read the case →"
        />
      </section>
    </PageLayout>
  );
};

const CaseCard = ({
  kicker,
  title,
  summary,
  to,
  cta,
}: {
  kicker: string;
  title: string;
  summary: string;
  to: string;
  cta: string;
}) => (
  <Link
    to={to}
    className="block p-7 h-full flex flex-col hover:opacity-90 transition-opacity"
    style={{
      background: 'var(--paper-raised)',
      border: '1px solid var(--rule)',
      color: 'var(--ink)',
    }}
  >
    <div className="t-kicker mb-3" style={{ color: 'var(--red)' }}>
      {kicker}
    </div>
    <h2 className="t-h3 m-0 mb-4">{title}</h2>
    <p className="t-body mb-6 flex-1 m-0" style={{ color: 'var(--ink-muted)' }}>
      {summary}
    </p>
    <div className="t-kicker" style={{ color: 'var(--ink)' }}>
      {cta}
    </div>
  </Link>
);

export default Casework;
