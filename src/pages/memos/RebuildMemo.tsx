import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Download, ChevronDown, ChevronUp } from 'lucide-react';
import PageLayout from '@/components/PageLayout';
import {
  ReadingProgress,
  TableOfContents,
  PullQuote,
  Callout,
  ShareButtons,
  TOCItem,
} from '@/components/iran';
import { useCanvasSize } from '@/components/fulcrum/chartUtils';

/**
 * Rebuild — Investment Note (December 2026).
 * Author's case for Rebuild, written from the customer's side of the table.
 * Cream/Economist tokens throughout; canvas charts with hi-DPI + resize.
 */

const tocItems: TOCItem[] = [
  { id: 'recommendation', title: 'I. Recommendation', level: 1 },
  { id: 'problem', title: 'II. The Problem, From My Own Books', level: 1 },
  { id: 'tam', title: 'III. Why the Software Alone Is Not the Investment', level: 1 },
  { id: 'diligence', title: 'IV. What I Would Test in Diligence', level: 1 },
  { id: 'risks', title: 'V. Risks', level: 1 },
  { id: 'sources', title: 'Sources', level: 1 },
];

const PDF_HREF = `${import.meta.env.BASE_URL}pdfs/Smith_Zac_Rebuild_Investment_Note.pdf`;

/* =============================================================================
 * Interactive 1 — Contractor cash calculator
 * ========================================================================== */

type Preset = { label: string; revenue: number; days: number; haircut: number };

const PRESETS: Preset[] = [
  { label: 'My company, best case', revenue: 100, days: 120, haircut: 8 },
  { label: 'My company, worst case', revenue: 100, days: 180, haircut: 12 },
  { label: 'Industry norm', revenue: 100, days: 75, haircut: 10 },
];

const formatK = (n: number) => {
  if (n >= 1000) return `$${(n / 1000).toFixed(1)}M`;
  return `$${Math.round(n)}K`;
};

const ContractorCashCalc = () => {
  const [revenue, setRevenue] = useState(100); // $K/month
  const [days, setDays] = useState(150);
  const [haircut, setHaircut] = useState(10); // %

  const receivables = (revenue * days) / 30; // $K
  const freed = receivables / 2; // $K
  const haircutYear = revenue * 12 * (haircut / 100); // $K

  const applyPreset = (p: Preset) => {
    setRevenue(p.revenue);
    setDays(p.days);
    setHaircut(p.haircut);
  };

  // marker line at $300K on the receivables bar
  const barMaxK = 1800; // ceiling of receivables at 500K/180 days = 3000; cap for readability
  const equityMarkerK = 300;
  const receivablesPct = Math.min(100, (receivables / barMaxK) * 100);
  const equityPct = Math.min(100, (equityMarkerK / barMaxK) * 100);

  return (
    <div
      className="my-10"
      style={{
        background: 'var(--paper-raised)',
        border: '1px solid var(--rule)',
        borderRadius: 'var(--radius)',
        padding: '1.5rem',
      }}
    >
      <div
        className="t-kicker"
        style={{ color: 'var(--red)', marginBottom: 4 }}
      >
        Interactive 1
      </div>
      <h4
        className="t-h4"
        style={{ fontFamily: 'var(--font-serif)', margin: '0 0 0.25rem' }}
      >
        Contractor cash calculator
      </h4>
      <p
        className="t-small"
        style={{ color: 'var(--ink-muted)', marginBottom: '1.25rem' }}
      >
        Three sliders. Outputs update live. Marker line at $300K is the equity I raised.
      </p>

      {/* Preset buttons */}
      <div className="flex flex-wrap gap-2 mb-5">
        {PRESETS.map((p) => (
          <button
            key={p.label}
            onClick={() => applyPreset(p)}
            style={{
              fontFamily: 'var(--font-sans)',
              fontSize: '11px',
              fontWeight: 600,
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              padding: '6px 10px',
              border: '1px solid var(--ink)',
              background: 'transparent',
              color: 'var(--ink)',
              borderRadius: 'var(--radius)',
              cursor: 'pointer',
            }}
          >
            {p.label}
          </button>
        ))}
      </div>

      {/* Sliders */}
      <div className="grid md:grid-cols-3 gap-5 mb-6">
        <SliderField
          label="Monthly revenue"
          value={revenue}
          min={25}
          max={500}
          step={5}
          display={`$${revenue}K`}
          onChange={setRevenue}
        />
        <SliderField
          label="Days to collect"
          value={days}
          min={30}
          max={180}
          step={5}
          display={`${days} days`}
          onChange={setDays}
        />
        <SliderField
          label="Insurer haircut"
          value={haircut}
          min={0}
          max={15}
          step={1}
          display={`${haircut}%`}
          onChange={setHaircut}
        />
      </div>

      {/* Outputs */}
      <div className="grid md:grid-cols-3 gap-4 mb-5">
        <OutputTile label="Receivables carried" value={formatK(receivables)} />
        <OutputTile label="Cash freed if cycle halved" value={formatK(freed)} />
        <OutputTile
          label="Revenue lost to haircut (yr)"
          value={formatK(haircutYear)}
        />
      </div>

      {/* Bar with $300K equity marker */}
      <div style={{ marginTop: '1rem' }}>
        <div
          className="t-caption"
          style={{ color: 'var(--ink-muted)', marginBottom: 6 }}
        >
          Receivables carried vs. $300K equity raised
        </div>
        <div
          style={{
            position: 'relative',
            height: 28,
            background: '#ece6d6',
            border: '1px solid var(--rule)',
            borderRadius: 2,
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              position: 'absolute',
              top: 0,
              left: 0,
              bottom: 0,
              width: `${receivablesPct}%`,
              background: 'var(--red)',
              opacity: 0.85,
              transition: 'width 0.2s ease',
            }}
          />
          {/* $300K marker */}
          <div
            style={{
              position: 'absolute',
              top: -4,
              bottom: -4,
              left: `${equityPct}%`,
              width: 2,
              background: 'var(--ink)',
            }}
          />
          <div
            style={{
              position: 'absolute',
              top: -18,
              left: `calc(${equityPct}% + 4px)`,
              fontFamily: 'var(--font-sans)',
              fontSize: 10,
              fontWeight: 600,
              letterSpacing: '0.1em',
              textTransform: 'uppercase',
              color: 'var(--ink)',
            }}
          >
            Equity I raised · $300K
          </div>
        </div>
        <div
          className="t-caption"
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            color: 'var(--ink-muted)',
            marginTop: 6,
          }}
        >
          <span>$0</span>
          <span>${(barMaxK / 1000).toFixed(1)}M (scale cap)</span>
        </div>
      </div>
    </div>
  );
};

const SliderField = ({
  label,
  value,
  min,
  max,
  step,
  display,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  display: string;
  onChange: (v: number) => void;
}) => (
  <label style={{ display: 'block' }}>
    <div
      className="t-kicker"
      style={{ color: 'var(--ink-muted)', marginBottom: 6 }}
    >
      {label}
    </div>
    <div
      className="mono"
      style={{
        fontSize: 18,
        color: 'var(--ink)',
        marginBottom: 6,
      }}
    >
      {display}
    </div>
    <input
      type="range"
      min={min}
      max={max}
      step={step}
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      style={{ width: '100%', accentColor: 'var(--red)' }}
    />
  </label>
);

const OutputTile = ({ label, value }: { label: string; value: string }) => (
  <div
    style={{
      background: 'var(--paper)',
      border: '1px solid var(--rule)',
      borderRadius: 'var(--radius)',
      padding: '0.9rem 1rem',
    }}
  >
    <div
      className="t-kicker"
      style={{ color: 'var(--ink-muted)', marginBottom: 4 }}
    >
      {label}
    </div>
    <div
      className="mono"
      style={{ fontSize: 22, fontWeight: 600, color: 'var(--ink)' }}
    >
      {value}
    </div>
  </div>
);

/* =============================================================================
 * Interactive 2 — Days-to-cash horizontal bar chart (canvas)
 * ========================================================================== */

type RangeBar = {
  key: string;
  label: string;
  min: number;
  max: number;
  color: string;
  note?: string;
};

const DAYS_BARS: RangeBar[] = [
  { key: 'industry', label: 'Industry norm · 60–90 days', min: 60, max: 90, color: '#1F3A5F' },
  { key: 'bestopt', label: 'Best Option (author) · 120–180 days', min: 120, max: 180, color: '#C8102E' },
  {
    key: 'target',
    label: 'Target with documented claims + financing · 15–30 days',
    min: 15,
    max: 30,
    color: '#2E7D4F',
    note: "author's target, not a company claim",
  },
];

const DaysToCashChart = () => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const dims = useCanvasSize(containerRef, {
    aspectRatio: 0.7,
    minHeightPx: 380,
    maxHeightPx: 480,
  });
  const [hover, setHover] = useState<{
    i: number;
    x: number;
    y: number;
  } | null>(null);

  const xMax = 200;

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const { cssW, cssH, dpr } = dims;
    if (cssW === 0) return;
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const PAD = { l: 14, r: 24, t: 48, b: 46 };
    const plotX = PAD.l;
    const plotY = PAD.t;
    const plotW = cssW - plotX - PAD.r;
    const plotH = cssH - PAD.t - PAD.b;

    const xOf = (v: number) => plotX + (v / xMax) * plotW;

    // title
    ctx.fillStyle = '#1a1a1a';
    ctx.font = 'bold 13px Helvetica Neue, Arial, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText('Days from completed work to cash', PAD.l, 6);
    ctx.font = 'italic 11px Georgia, serif';
    ctx.fillStyle = '#4a4a4a';
    ctx.fillText('Lower is better. Ranges from source where cited.', PAD.l, 24);

    // X gridlines (behind bars)
    ctx.strokeStyle = 'rgba(26,26,26,0.08)';
    ctx.lineWidth = 1;
    for (const v of [0, 30, 60, 90, 120, 150, 180]) {
      const x = xOf(v);
      ctx.beginPath();
      ctx.moveTo(x, plotY);
      ctx.lineTo(x, plotY + plotH);
      ctx.stroke();
    }

    // bars + labels (label above each bar; range embedded in label; note below)
    const n = DAYS_BARS.length;
    const rowH = plotH / n;
    const barH = 18;
    const labelFont = 'bold 12px Georgia, serif';
    DAYS_BARS.forEach((b, i) => {
      const rowTop = plotY + rowH * i;
      const labelY = rowTop + 4;

      // Label above bar. Embedded range stays visible without hover.
      // Wrap onto a 2nd line at " · " if the full string doesn't fit.
      ctx.fillStyle = '#1a1a1a';
      ctx.font = labelFont;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'top';

      const lines = wrapLabel(ctx, b.label, plotW);
      lines.forEach((ln, idx) => ctx.fillText(ln, plotX, labelY + idx * 15));
      const lineCount = lines.length;

      // bar below label (push down if label wrapped)
      const barY = labelY + 20 + (lineCount - 1) * 15;
      const x1 = xOf(b.min);
      const x2 = xOf(b.max);
      ctx.fillStyle = b.color;
      ctx.globalAlpha = 0.9;
      ctx.fillRect(x1, barY, Math.max(2, x2 - x1), barH);
      ctx.globalAlpha = 1;

      // optional note (below bar, italic)
      if (b.note) {
        ctx.font = 'italic 10px Georgia, serif';
        ctx.fillStyle = '#5A5650';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'top';
        ctx.fillText(b.note, plotX, barY + barH + 3);
      }
    });

    // X axis ticks + "Days" label (below the stack of rows)
    ctx.font = '11px Georgia, serif';
    ctx.fillStyle = '#4a4a4a';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    for (const v of [0, 30, 60, 90, 120, 150, 180]) {
      const x = xOf(v);
      ctx.fillText(String(v), x, plotY + plotH + 4);
    }
    ctx.font = 'bold 11px Helvetica Neue, Arial, sans-serif';
    ctx.fillStyle = '#1a1a1a';
    ctx.fillText('Days', plotX + plotW / 2, plotY + plotH + 22);

    // plot border
    ctx.strokeStyle = '#1a1a1a';
    ctx.lineWidth = 1;
    ctx.strokeRect(plotX, plotY, plotW, plotH);
  }, [dims]);

  useEffect(() => {
    draw();
  }, [draw]);

  const handleMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const y = e.clientY - rect.top;
    const { cssH } = dims;
    const PAD = { t: 48, b: 46 };
    const plotH = cssH - PAD.t - PAD.b;
    const rowH = plotH / DAYS_BARS.length;
    const i = Math.floor((y - PAD.t) / rowH);
    if (i >= 0 && i < DAYS_BARS.length) {
      setHover({ i, x: e.clientX - rect.left, y });
    } else {
      setHover(null);
    }
  };

  const activeBar = hover ? DAYS_BARS[hover.i] : null;

  return (
    <div
      className="my-10"
      style={{
        background: 'var(--paper-raised)',
        border: '1px solid var(--rule)',
        borderRadius: 'var(--radius)',
        padding: '1.5rem',
      }}
    >
      <div
        className="t-kicker"
        style={{ color: 'var(--red)', marginBottom: 4 }}
      >
        Interactive 2
      </div>
      <h4
        className="t-h4"
        style={{ fontFamily: 'var(--font-serif)', margin: '0 0 0.75rem' }}
      >
        Days to cash
      </h4>
      <div ref={containerRef} style={{ position: 'relative', width: '100%' }}>
        <canvas
          ref={canvasRef}
          onMouseMove={handleMove}
          onMouseLeave={() => setHover(null)}
        />
        {activeBar && hover && (
          <div
            style={{
              position: 'absolute',
              left: Math.min(hover.x + 12, dims.cssW - 220),
              top: Math.max(0, hover.y - 50),
              background: 'var(--paper-raised)',
              border: '1px solid var(--ink)',
              borderRadius: 'var(--radius)',
              padding: '8px 10px',
              fontFamily: 'var(--font-sans)',
              fontSize: 12,
              color: 'var(--ink)',
              pointerEvents: 'none',
              boxShadow: 'var(--elev-1)',
              maxWidth: 220,
            }}
          >
            <div style={{ fontWeight: 600 }}>{activeBar.label}</div>
            <div className="mono">
              {activeBar.min}–{activeBar.max} days
            </div>
            {activeBar.note && (
              <div style={{ fontStyle: 'italic', color: 'var(--ink-muted)' }}>
                {activeBar.note}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};

/* =============================================================================
 * Interactive 3 — "Two ways to size it" tabbed chart (canvas)
 * ========================================================================== */

type SizingTab = 'seats' | 'dollars';

const SeatsPerFirm = 62582; // IBISWorld 2025
const SeatsLow = 3240; // 12 * 270
const SeatsHigh = 5148; // 12 * 429

const DOLLARS_BASES = [
  {
    key: 'ibis',
    label: '$7.7B — IBISWorld 2026 industry revenue',
    base: 7700, // $M
  },
  {
    key: 'inv',
    label: '$100B — Asymmetric Capital Partners (investor-cited, not audited)',
    base: 100000, // $M
  },
];

const formatMoney = (millions: number) => {
  if (millions >= 1000) return `$${(millions / 1000).toFixed(1)}B`;
  return `$${Math.round(millions)}M`;
};

const SizingChart = () => {
  const [tab, setTab] = useState<SizingTab>('seats');
  const [takeRate, setTakeRate] = useState(3); // %
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const dims = useCanvasSize(containerRef, {
    aspectRatio: 0.5,
    minHeightPx: 280,
    maxHeightPx: 380,
  });

  const seatsValues = useMemo(
    () => [
      { label: 'Low ($270/mo)', value: (SeatsPerFirm * SeatsLow) / 1_000_000 }, // $M
      { label: 'High ($429/mo)', value: (SeatsPerFirm * SeatsHigh) / 1_000_000 },
    ],
    [],
  );

  const dollarsValues = useMemo(
    () =>
      DOLLARS_BASES.map((b) => ({
        label: b.label,
        value: (b.base * takeRate) / 100,
      })),
    [takeRate],
  );

  const bars = tab === 'seats' ? seatsValues : dollarsValues;

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const { cssW, cssH, dpr } = dims;
    if (cssW === 0) return;
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const PAD = { l: 14, r: 24, t: 36, b: 60 };
    const plotX = PAD.l + 260;
    const plotY = PAD.t;
    const plotW = cssW - plotX - PAD.r;
    const plotH = cssH - PAD.t - PAD.b;

    const vMax = Math.max(...bars.map((b) => b.value)) * 1.15;
    const xOf = (v: number) => plotX + (v / vMax) * plotW;

    // title
    ctx.fillStyle = '#1a1a1a';
    ctx.font = 'bold 13px Helvetica Neue, Arial, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(
      tab === 'seats'
        ? '62,582 firms × $3,240–$5,148/yr (software seats)'
        : `Take rate ${takeRate}% × base (dollars moved)`,
      PAD.l,
      6,
    );
    ctx.font = 'italic 11px Georgia, serif';
    ctx.fillStyle = '#4a4a4a';
    ctx.fillText(
      tab === 'seats'
        ? 'Encircle from $270/mo; DocuSketch $429/mo.'
        : 'Side-by-side across two bases. The gap is itself a diligence question.',
      PAD.l,
      22,
    );

    // gridlines / ticks
    ctx.strokeStyle = 'rgba(26,26,26,0.08)';
    ctx.lineWidth = 1;
    ctx.font = '11px Georgia, serif';
    ctx.fillStyle = '#4a4a4a';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const tickCount = 5;
    for (let i = 0; i <= tickCount; i++) {
      const v = (vMax * i) / tickCount;
      const x = xOf(v);
      ctx.beginPath();
      ctx.moveTo(x, plotY);
      ctx.lineTo(x, plotY + plotH);
      ctx.stroke();
      ctx.fillText(formatMoney(v), x, plotY + plotH + 6);
    }
    ctx.font = 'bold 11px Helvetica Neue, Arial, sans-serif';
    ctx.fillStyle = '#1a1a1a';
    ctx.fillText(
      tab === 'seats' ? 'Annual revenue (seats)' : 'Annual revenue (take-rate × base)',
      plotX + plotW / 2,
      plotY + plotH + 22,
    );

    // bars
    const n = bars.length;
    const rowH = plotH / n;
    const barH = Math.min(30, rowH * 0.55);
    bars.forEach((b, i) => {
      const rowCenter = plotY + rowH * (i + 0.5);
      ctx.fillStyle = '#1a1a1a';
      ctx.font = 'bold 12px Georgia, serif';
      ctx.textAlign = 'right';
      ctx.textBaseline = 'middle';
      // wrap label manually if long
      const maxLabelW = plotX - PAD.l - 10;
      wrapText(ctx, b.label, plotX - 10, rowCenter, maxLabelW, 14);

      const w = Math.max(2, xOf(b.value) - plotX);
      ctx.fillStyle = tab === 'seats' ? '#1F3A5F' : '#C8102E';
      ctx.globalAlpha = 0.9;
      ctx.fillRect(plotX, rowCenter - barH / 2, w, barH);
      ctx.globalAlpha = 1;
      ctx.fillStyle = '#1a1a1a';
      ctx.font = '12px IBM Plex Mono, Menlo, Consolas, monospace';
      ctx.textAlign = 'left';
      ctx.fillText(formatMoney(b.value), plotX + w + 8, rowCenter);
    });

    ctx.strokeStyle = '#1a1a1a';
    ctx.lineWidth = 1;
    ctx.strokeRect(plotX, plotY, plotW, plotH);
  }, [dims, bars, tab, takeRate]);

  useEffect(() => {
    draw();
  }, [draw]);

  return (
    <div
      className="my-10"
      style={{
        background: 'var(--paper-raised)',
        border: '1px solid var(--rule)',
        borderRadius: 'var(--radius)',
        padding: '1.5rem',
      }}
    >
      <div
        className="t-kicker"
        style={{ color: 'var(--red)', marginBottom: 4 }}
      >
        Interactive 3
      </div>
      <div className="flex items-start justify-between flex-wrap gap-3 mb-3">
        <h4
          className="t-h4"
          style={{ fontFamily: 'var(--font-serif)', margin: 0 }}
        >
          Two ways to size it
        </h4>
        <div className="flex gap-2">
          {(['seats', 'dollars'] as SizingTab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              style={{
                fontFamily: 'var(--font-sans)',
                fontSize: '11px',
                fontWeight: 600,
                letterSpacing: '0.12em',
                textTransform: 'uppercase',
                padding: '6px 10px',
                border: '1px solid var(--ink)',
                background: tab === t ? 'var(--ink)' : 'transparent',
                color: tab === t ? 'var(--paper)' : 'var(--ink)',
                borderRadius: 'var(--radius)',
                cursor: 'pointer',
              }}
            >
              {t === 'seats' ? 'Seats' : 'Dollars moved'}
            </button>
          ))}
        </div>
      </div>

      {tab === 'dollars' && (
        <div className="mb-4" style={{ maxWidth: 420 }}>
          <div
            className="t-kicker"
            style={{ color: 'var(--ink-muted)', marginBottom: 4 }}
          >
            Take rate
          </div>
          <div
            className="mono"
            style={{ fontSize: 18, color: 'var(--ink)', marginBottom: 6 }}
          >
            {takeRate}%
          </div>
          <input
            type="range"
            min={1}
            max={5}
            step={1}
            value={takeRate}
            onChange={(e) => setTakeRate(Number(e.target.value))}
            style={{ width: '100%', accentColor: 'var(--red)' }}
          />
        </div>
      )}

      <div ref={containerRef} style={{ width: '100%' }}>
        <canvas ref={canvasRef} />
      </div>

      <p
        className="t-caption"
        style={{ color: 'var(--ink-muted)', marginTop: '0.75rem' }}
      >
        The gap between the two bases is itself a diligence question.
      </p>
    </div>
  );
};

/**
 * Wrap a chart-row label to fit within maxWidth. Returns up to 3 lines.
 * Prefers a break at " · " (keeps the range on its own line); otherwise
 * breaks at word boundaries. Assumes ctx.font is already set to the
 * measurement font before calling.
 */
function wrapLabel(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
): string[] {
  if (ctx.measureText(text).width <= maxWidth) return [text];

  // Preferred split at " · ": produces [head, range].
  const segs: string[] = [];
  const sepIdx = text.lastIndexOf(' · ');
  if (sepIdx > 0) {
    segs.push(text.slice(0, sepIdx));
    segs.push(text.slice(sepIdx + 3));
  } else {
    segs.push(text);
  }

  // For each segment, word-wrap if it still overflows.
  const out: string[] = [];
  for (const seg of segs) {
    if (ctx.measureText(seg).width <= maxWidth) {
      out.push(seg);
      continue;
    }
    const words = seg.split(' ');
    let current = '';
    for (const w of words) {
      const test = current ? current + ' ' + w : w;
      if (ctx.measureText(test).width > maxWidth && current) {
        out.push(current);
        current = w;
      } else {
        current = test;
      }
    }
    if (current) out.push(current);
  }
  return out.slice(0, 3);
}

// Simple canvas text wrapper for 1-2 line labels.
function wrapText(
  ctx: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
) {
  const words = text.split(' ');
  const lines: string[] = [];
  let current = '';
  for (const w of words) {
    const test = current ? current + ' ' + w : w;
    if (ctx.measureText(test).width > maxWidth && current) {
      lines.push(current);
      current = w;
    } else {
      current = test;
    }
  }
  if (current) lines.push(current);
  const linesToDraw = lines.slice(0, 2);
  const startY = y - ((linesToDraw.length - 1) * lineHeight) / 2;
  linesToDraw.forEach((line, i) => {
    ctx.fillText(line, x, startY + i * lineHeight);
  });
}

/* =============================================================================
 * Diligence rows (expandable)
 * ========================================================================== */

type DilRow = { q: string; body: string };

const DIL_ROWS: DilRow[] = [
  {
    q: 'Cycle time versus cash',
    body:
      'Does "claim cycle" end at approval or at payment? Ask for customer days-to-cash before and after adoption. My losses came after approval, not before it.',
  },
  {
    q: 'Revenue quality',
    body:
      'ARR, net retention, independent shops versus franchise operators (the company names Servpro, ServiceMaster, Belfor as users).',
  },
  {
    q: 'Attribution',
    body:
      'How the $40M customer-value figure is measured — whose books, over what period, and against what counterfactual.',
  },
];

const DiligenceAccordion = () => {
  const [open, setOpen] = useState<number | null>(0);
  return (
    <div className="my-6">
      {DIL_ROWS.map((r, i) => {
        const isOpen = open === i;
        return (
          <div
            key={r.q}
            style={{
              borderTop: '1px solid var(--rule)',
              borderBottom: i === DIL_ROWS.length - 1 ? '1px solid var(--rule)' : 'none',
            }}
          >
            <button
              onClick={() => setOpen(isOpen ? null : i)}
              style={{
                width: '100%',
                padding: '14px 0',
                background: 'transparent',
                border: 'none',
                cursor: 'pointer',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                color: 'var(--ink)',
                fontFamily: 'var(--font-serif)',
                fontSize: 'var(--fs-h4)',
                fontWeight: 600,
                textAlign: 'left',
              }}
            >
              <span>{r.q}</span>
              {isOpen ? <ChevronUp size={18} /> : <ChevronDown size={18} />}
            </button>
            {isOpen && (
              <div
                className="t-body"
                style={{
                  paddingBottom: '1rem',
                  color: 'var(--ink)',
                  maxWidth: 680,
                }}
              >
                {r.body}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};

/* =============================================================================
 * Page
 * ========================================================================== */

const RebuildMemo = () => {
  return (
    <PageLayout
      title="Rebuild — the estimate is the wedge, the receivable is the business"
      description="A former restoration operator's case for an AI claims platform, written from the customer's side of the table."
      bare
    >
      <ReadingProgress />
      <div className="memo-page-wrapper pt-10">
        <TableOfContents items={tocItems} />

        <article className="memo-article rebuild-memo">
          <style>{`
            .rebuild-memo section.memo-section { padding-top: 2.75rem; margin-bottom: 1.25rem; }
            .rebuild-memo h2.memo-heading-1 { padding-top: 0; margin-bottom: 1rem; }
          `}</style>
          {/* Deal series banner */}
          <div className="surface-elevated border border-primary/30 p-4 mb-8">
            <p className="text-primary text-[10px] tracking-wider uppercase mb-1">
              Investment Note
            </p>
            <p className="text-muted-foreground text-sm">Rebuild — December 2026</p>
          </div>

          {/* Header */}
          <header className="mb-8">
            <p className="text-primary text-[10px] tracking-[0.2em] uppercase mb-2">
              The Fulcrum Memo
            </p>
            <div className="flex flex-wrap gap-2 mb-4">
              <span className="tag-pill">Investment Note</span>
              <span className="tag-pill">Insurtech</span>
              <span className="tag-pill">Operator POV</span>
            </div>
            <h1 className="text-2xl md:text-4xl font-bold text-foreground mb-4 leading-tight">
              Rebuild: the estimate is the wedge, the receivable is the business
            </h1>
            <p className="text-muted-foreground text-base italic mb-6 leading-relaxed">
              A former restoration operator's case for an AI claims platform, written from the
              customer's side of the table
            </p>
            <div className="flex flex-wrap items-center gap-4 text-muted-foreground text-xs">
              <span>December 2026</span>
              <span className="text-primary">|</span>
              <span>Zac Smith</span>
            </div>
            <div className="mt-4">
              <ShareButtons
                title="Rebuild: the estimate is the wedge, the receivable is the business"
                text="A former restoration operator's case for an AI claims platform, written from the customer's side of the table."
              />
            </div>
          </header>

          <div className="gold-line mb-6" />

          {/* PDF download */}
          <div className="mb-10 print:hidden">
            <a
              href={PDF_HREF}
              download
              target="_blank"
              rel="noopener noreferrer"
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 8,
                fontFamily: 'var(--font-sans)',
                fontWeight: 600,
                fontSize: '13px',
                letterSpacing: '0.1em',
                textTransform: 'uppercase',
                padding: '10px 16px',
                borderRadius: 'var(--radius)',
                border: '1px solid var(--ink)',
                color: 'var(--ink)',
                textDecoration: 'none',
                background: 'transparent',
              }}
            >
              <Download size={14} />
              Download the one-page note (PDF)
            </a>
          </div>

          {/* ================================
             SECTION I — Recommendation
             ================================ */}
          <section id="recommendation" className="memo-section">
            <h2 className="memo-heading-1">
              I. Recommendation
            </h2>

            <div className="memo-body space-y-6">
              <p>
                Track Rebuild now. Seek an allocation in its next round or a secondary. The
                first diligence item is confirming revenue clears $2M ARR — the company has
                not disclosed it.
              </p>
            </div>

            {/* Deal snapshot card — cream, hairline rules */}
            <div
              className="my-8"
              style={{
                background: 'var(--paper-raised)',
                border: '1px solid var(--rule)',
                borderRadius: 'var(--radius)',
                padding: '1.5rem',
              }}
            >
              <div
                className="t-kicker"
                style={{ color: 'var(--red)', marginBottom: 10 }}
              >
                Deal snapshot
              </div>
              <dl className="grid md:grid-cols-2 gap-x-8">
                <SnapshotRow
                  k="Company"
                  v={
                    <>
                      Rebuild (
                      <a
                        href="https://rebuild.work"
                        target="_blank"
                        rel="noopener noreferrer"
                        style={{ color: 'var(--red)', textDecoration: 'none' }}
                      >
                        rebuild.work
                      </a>
                      ), New York City
                    </>
                  }
                />
                <SnapshotRow
                  k="Product"
                  v="AI operating system for property restoration contractors. Captures photos, moisture readings, and voice notes; generates insurer-compliant estimates; exports to Xactimate."
                />
                <SnapshotRow
                  k="Round"
                  v="Series A, more than $13M, announced Sept 15, 2026"
                />
                <SnapshotRow
                  k="Lead"
                  v="Asymmetric Capital Partners. Also Gutter Capital, 25madison, Lightbank, Green Egg Ventures"
                />
                <SnapshotRow
                  k="Earlier funding"
                  v="About $2.1M (SEC Form D, Jan 2025)"
                />
                <SnapshotRow
                  k="Founders"
                  v="Alex Toporek (CEO; grew up in his father's restoration business), John Reim"
                />
                <SnapshotRow
                  k="Company-reported (not audited)"
                  v="Claim cycle times cut more than 50%; reimbursements up 10% to 12%; revenue up nearly 5x in the past year; $40M+ of customer value in twelve months"
                />
                <SnapshotRow
                  k="Named users"
                  v="Franchise operators within Servpro, ServiceMaster, Belfor"
                />
                <SnapshotRow
                  k="Valuation and revenue"
                  v="Not disclosed"
                />
              </dl>
            </div>
          </section>

          {/* ================================
             SECTION II — The problem
             ================================ */}
          <section id="problem" className="memo-section">
            <h2 className="memo-heading-1">
              II. The problem, priced from my own books
            </h2>

            <div className="memo-body space-y-6">
              <p>
                I founded Best Option Restoration in 2024 and grew it to about $100K of
                monthly revenue in five months. The company was profitable on paper and
                still failed. Insurers took 120 to 180 days to pay for completed work, then
                approved 8% to 12% less than I billed, more when documentation was thin.
                Industry norm for the wait is 60 to 90 days (Cotality, 2026). I raised $300K
                of equity.
              </p>
            </div>

            <ContractorCashCalc />

            <DaysToCashChart />

            {/* Key-insight cards */}
            <div className="grid md:grid-cols-2 gap-4 my-8">
              <InsightCard
                kicker="The wait"
                body="$400K to $600K of receivables at $100K a month."
              />
              <InsightCard
                kicker="The haircut"
                body="8% to 12% of billings — $96K to $144K a year."
              />
              <InsightCard
                kicker="The match"
                body="Rebuild reports a 10% to 12% reimbursement lift, almost exactly the haircut."
              />
              <InsightCard
                kicker="The price I'd pay"
                body="2% to 4% of billings to collect in 15 to 30 days."
              />
            </div>

            <PullQuote>
              Applied to my company, the faster cycle is worth about as much cash as my
              entire raise. I would have paid for that before I paid for trucks.
            </PullQuote>
          </section>

          {/* ================================
             SECTION III — TAM
             ================================ */}
          <section id="tam" className="memo-section">
            <h2 className="memo-heading-1">
              III. Why the software alone is not the investment
            </h2>

            <div className="memo-body space-y-6">
              <p>
                About 62,600 U.S. damage restoration businesses (IBISWorld: 62,582 in 2025).
                Comparable tools list at $270 to $429 a month (Encircle from $270;
                DocuSketch $429). Software alone is roughly $200M to $320M a year. Too small
                for a venture outcome. The case depends on charging against dollars moved,
                not seats.
              </p>
            </div>

            <SizingChart />

            <div className="memo-body space-y-6">
              <ul style={{ paddingLeft: 0, listStyle: 'none' }}>
                <li
                  style={{
                    marginBottom: '1rem',
                    paddingLeft: '1.25rem',
                    borderLeft: '2px solid var(--red)',
                  }}
                >
                  <strong>Payments and financing.</strong> Rebuild has said it plans to
                  extend into insurer negotiation and payments. The platform that documents
                  the claim to the insurer's standard is the best-placed party to advance
                  cash against it.
                </li>
                <li
                  style={{
                    marginBottom: '1rem',
                    paddingLeft: '1.25rem',
                    borderLeft: '2px solid var(--red)',
                  }}
                >
                  <strong>The data compounds.</strong> Each estimate records what an insurer
                  approved, cut, and paid, and how fast. That history makes the next
                  estimate stronger and the receivable easier to underwrite.
                </li>
              </ul>
            </div>
          </section>

          {/* ================================
             SECTION IV — Diligence
             ================================ */}
          <section id="diligence" className="memo-section">
            <h2 className="memo-heading-1">
              IV. What I would test in diligence
            </h2>
            <DiligenceAccordion />
          </section>

          {/* ================================
             SECTION V — Risks
             ================================ */}
          <section id="risks" className="memo-section">
            <h2 className="memo-heading-1">
              V. Risks
            </h2>

            <RiskTable />

            <h3
              className="memo-heading-3"
              style={{ marginTop: '2rem' }}
            >
              Competitor map
            </h3>
            <CompetitorMap />

            <Callout variant="warning" title="Attribution">
              Company figures above (claim cycle reduction, reimbursement lift, customer
              value, revenue multiple) are company-reported and not audited.
            </Callout>
          </section>

          {/* ================================
             SOURCES
             ================================ */}
          <section id="sources" className="memo-section">
            <h2 className="memo-heading-1">
              Sources
            </h2>

            <ul
              className="t-body"
              style={{
                listStyle: 'none',
                paddingLeft: 0,
                margin: '1rem 0 1.5rem',
              }}
            >
              {[
                {
                  title: 'Axios Pro: Rebuild raises $13M (Sept 15, 2026)',
                  url: 'https://www.axios.com/pro/fintech-deals/2026/09/15/rebuild-13m-restoration-insurance-claims-software',
                },
                {
                  title: 'Orrick: Rebuild raises $13M',
                  url: 'https://www.orrick.com/en/News/2026/09/Rebuild-Raises-$13M-for-Restoration-Claims-Software',
                },
                {
                  title: 'FinSMEs: Rebuild raises over $13M',
                  url: 'https://www.finsmes.com/2026/09/rebuild-raises-over-13m-in-funding.html',
                },
                {
                  title: 'IBISWorld: Damage restoration businesses in the US',
                  url: 'https://www.ibisworld.com/industry-statistics/number-of-businesses/damage-restoration-services-united-states',
                },
                {
                  title: 'Cotality: Restoration industry trends 2026',
                  url: 'https://www.cotality.com/resources/top-restoration-industry-trends-defining-2026',
                },
                {
                  title: 'R&R Magazine: Albi acquires Oak Estimates',
                  url: 'https://www.randrmagonline.com/articles/92049-albi-acquires-oak-estimates-to-drive-ai-powered-estimating-and-collections-for-restoration-contractors',
                },
                {
                  title: 'Fintech Global: XBuild raises $19M',
                  url: 'https://fintech.global/2026/01/22/xbuild-raises-19m-to-scale-ai-estimating-platform/',
                },
              ].map((s) => (
                <li
                  key={s.url}
                  style={{
                    padding: '8px 0',
                    borderBottom: '1px solid var(--rule)',
                  }}
                >
                  <a
                    href={s.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{
                      color: 'var(--red)',
                      textDecoration: 'none',
                      fontSize: '15px',
                      fontFamily: 'var(--font-serif)',
                    }}
                  >
                    {s.title}
                  </a>
                </li>
              ))}
            </ul>

            <p
              className="t-small"
              style={{ color: 'var(--ink-muted)', fontStyle: 'italic' }}
            >
              Best Option figures are the author's own. Company figures are company-reported
              and not audited.
            </p>
          </section>
        </article>
      </div>
    </PageLayout>
  );
};

/* -- Snapshot row -- */
const SnapshotRow = ({ k, v }: { k: string; v: React.ReactNode }) => (
  <div
    style={{
      padding: '10px 0',
      borderTop: '1px solid var(--rule)',
      display: 'flex',
      flexDirection: 'column',
      gap: 4,
    }}
  >
    <dt
      className="t-kicker"
      style={{ color: 'var(--ink-muted)' }}
    >
      {k}
    </dt>
    <dd
      className="t-body"
      style={{ margin: 0, color: 'var(--ink)', fontSize: 15, lineHeight: 1.55 }}
    >
      {v}
    </dd>
  </div>
);

/* -- Insight card -- */
const InsightCard = ({ kicker, body }: { kicker: string; body: string }) => (
  <div
    style={{
      background: 'var(--paper-raised)',
      border: '1px solid var(--rule)',
      borderLeft: '3px solid var(--red)',
      borderRadius: 'var(--radius)',
      padding: '1rem 1.25rem',
    }}
  >
    <div
      className="t-kicker"
      style={{ color: 'var(--red)', marginBottom: 6 }}
    >
      {kicker}
    </div>
    <div
      className="t-body"
      style={{ color: 'var(--ink)', fontSize: 15, lineHeight: 1.5 }}
    >
      {body}
    </div>
  </div>
);

/* -- Risk table -- */
const RISKS = [
  {
    risk: 'Platform dependence',
    severity: 'High',
    detail:
      'Estimates export to Xactimate, owned by Verisk, which can build the feature or restrict access.',
  },
  {
    risk: 'Insurer response',
    severity: 'High',
    detail:
      'If AI raises every estimate, insurers tighten review and the uplift erodes.',
  },
  {
    risk: 'Competition',
    severity: 'Medium',
    detail:
      'Albi acquired Oak Estimates in June 2026 for AI estimating and collections; XBuild raised a $19M Series A (Jan 2026) for AI estimating, starting in roofing; Encircle and DocuSketch own field documentation.',
  },
  {
    risk: 'Customer fragility',
    severity: 'Medium',
    detail:
      'Small firms with thin cash; churn through business failure.',
  },
];

const RiskTable = () => (
  <div
    className="my-6"
    style={{
      background: 'var(--paper-raised)',
      border: '1px solid var(--rule)',
      borderRadius: 'var(--radius)',
      overflow: 'hidden',
    }}
  >
    <table
      style={{
        width: '100%',
        borderCollapse: 'collapse',
        fontFamily: 'var(--font-serif)',
      }}
    >
      <thead>
        <tr style={{ background: '#efe9d8' }}>
          <Th>Risk</Th>
          <Th style={{ width: 110 }}>Severity</Th>
          <Th>Detail</Th>
        </tr>
      </thead>
      <tbody>
        {RISKS.map((r) => (
          <tr key={r.risk} style={{ borderTop: '1px solid var(--rule)' }}>
            <Td
              style={{
                fontWeight: 600,
                color: 'var(--ink)',
                verticalAlign: 'top',
                minWidth: 180,
              }}
            >
              {r.risk}
            </Td>
            <Td style={{ verticalAlign: 'top' }}>
              <span
                style={{
                  fontFamily: 'var(--font-sans)',
                  fontSize: 11,
                  fontWeight: 600,
                  letterSpacing: '0.1em',
                  textTransform: 'uppercase',
                  padding: '3px 8px',
                  borderRadius: 2,
                  color: r.severity === 'High' ? '#ffffff' : 'var(--ink)',
                  background:
                    r.severity === 'High' ? 'var(--red)' : '#e0d9c5',
                  border:
                    r.severity === 'High'
                      ? '1px solid var(--red-deep)'
                      : '1px solid var(--rule)',
                }}
              >
                {r.severity}
              </span>
            </Td>
            <Td
              style={{
                color: 'var(--ink)',
                verticalAlign: 'top',
                fontSize: 15,
                lineHeight: 1.55,
              }}
            >
              {r.detail}
            </Td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const Th = ({ children, style }: { children: React.ReactNode; style?: React.CSSProperties }) => (
  <th
    style={{
      textAlign: 'left',
      padding: '10px 14px',
      fontFamily: 'var(--font-sans)',
      fontSize: 11,
      fontWeight: 600,
      letterSpacing: '0.12em',
      textTransform: 'uppercase',
      color: 'var(--ink-muted)',
      ...style,
    }}
  >
    {children}
  </th>
);

const Td = ({
  children,
  style,
}: {
  children: React.ReactNode;
  style?: React.CSSProperties;
}) => (
  <td style={{ padding: '12px 14px', ...style }}>{children}</td>
);

/* -- Competitor map -- */
const COMPETITORS = [
  { name: 'Rebuild', field: 'Yes', ai: 'Yes', pay: 'Planned', stage: 'Series A, $13M+ (Sept 2026)' },
  { name: 'Albi', field: '—', ai: 'Yes (via Oak Estimates acq.)', pay: 'Yes (collections)', stage: 'Acquired Oak Estimates, June 2026' },
  { name: 'XBuild', field: '—', ai: 'Yes (roofing first)', pay: '—', stage: 'Series A, $19M (Jan 2026)' },
  { name: 'Encircle', field: 'Yes', ai: '—', pay: '—', stage: 'From $270/mo' },
  { name: 'DocuSketch', field: 'Yes', ai: '—', pay: '—', stage: '$429/mo' },
];

const CompetitorMap = () => (
  <div
    className="my-6"
    style={{
      background: 'var(--paper-raised)',
      border: '1px solid var(--rule)',
      borderRadius: 'var(--radius)',
      overflow: 'auto',
    }}
  >
    <table
      style={{
        width: '100%',
        borderCollapse: 'collapse',
        fontFamily: 'var(--font-serif)',
        minWidth: 640,
      }}
    >
      <thead>
        <tr style={{ background: '#efe9d8' }}>
          <Th>Company</Th>
          <Th>Field capture</Th>
          <Th>AI estimating</Th>
          <Th>Collections / payments</Th>
          <Th>Stage or funding</Th>
        </tr>
      </thead>
      <tbody>
        {COMPETITORS.map((c) => (
          <tr key={c.name} style={{ borderTop: '1px solid var(--rule)' }}>
            <Td style={{ fontWeight: 600 }}>{c.name}</Td>
            <Td style={{ fontSize: 14 }}>{c.field}</Td>
            <Td style={{ fontSize: 14 }}>{c.ai}</Td>
            <Td style={{ fontSize: 14 }}>{c.pay}</Td>
            <Td style={{ fontSize: 14 }}>{c.stage}</Td>
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

export default RebuildMemo;
