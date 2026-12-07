import { Helmet } from 'react-helmet-async';
import PageLayout from '@/components/PageLayout';

// Scorecard is currently under audit. The call data lives in
// src/data/scorecardCalls.ts and is intentionally kept intact so the
// audit can resume from a frozen record. The public page shows a
// one-line notice only — outcomes and grades are the author's judgment
// and will be published when the audit closes.

export default function Scorecard() {
  return (
    <PageLayout
      title="Scorecard"
      description="Scorecard audit in progress. Outcomes and grades will be published when the audit closes."
    >
      <Helmet>
        <link rel="canonical" href="https://thefulcrummemo.com/#/scorecard" />
      </Helmet>

      <div
        style={{
          maxWidth: 720,
          margin: '0 auto',
          padding: '4rem 0',
        }}
      >
        <p
          style={{
            fontFamily: 'var(--font-serif)',
            fontSize: 'var(--fs-body)',
            lineHeight: 1.6,
            color: 'var(--ink)',
          }}
        >
          Scorecard audit in progress. Calls and sources are frozen; outcomes and
          grades will be published when the audit closes.
        </p>
      </div>
    </PageLayout>
  );
}
