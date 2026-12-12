import { Fragment } from 'react';

// Renders prose that may carry an inline correction marker of the form
//   "... 313 bps [corrected Nov 2026; originally published as 435 bps]"
// The bracketed clause is shown as a small, visually distinct marker so the
// CorrectionNote banner's "marked inline" promise holds on every page.

const MARKER = /\[(corrected [^\];]+);\s*originally published as ([^\]]+)\]/g;

export function hasCorrectionMarker(text: string): boolean {
  MARKER.lastIndex = 0;
  return MARKER.test(text);
}

const CorrectedText = ({ text }: { text: string }) => {
  if (!hasCorrectionMarker(text)) return <>{text}</>;

  const parts: React.ReactNode[] = [];
  let last = 0;
  MARKER.lastIndex = 0;
  let m: RegExpExecArray | null;
  while ((m = MARKER.exec(text)) !== null) {
    if (m.index > last) parts.push(<Fragment key={`t${last}`}>{text.slice(last, m.index)}</Fragment>);
    const when = m[1].replace(/^corrected\s+/i, '');
    parts.push(
      <span
        key={`c${m.index}`}
        role="note"
        title={`Corrected ${when}. Originally published as ${m[2]}.`}
        className="inline-flex items-baseline gap-1 align-baseline ml-1 px-1.5 rounded-sm text-[10px] uppercase tracking-[0.12em] font-semibold whitespace-nowrap"
        style={{
          color: 'var(--warn, #8A5A17)',
          background: 'rgba(183, 121, 31, 0.10)',
          border: '1px solid rgba(183, 121, 31, 0.35)',
        }}
      >
        Corrected {when}
        <span className="normal-case tracking-normal font-normal" style={{ color: 'var(--ink-muted, #5a5a5a)' }}>
          · was {m[2]}
        </span>
      </span>,
    );
    last = m.index + m[0].length;
  }
  if (last < text.length) parts.push(<Fragment key={`t${last}`}>{text.slice(last)}</Fragment>);
  return <>{parts}</>;
};

export default CorrectedText;
