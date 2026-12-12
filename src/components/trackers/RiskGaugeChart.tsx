/**
 * RiskGaugeChart — the RX risk gauge, drawn like a risk-colored price chart.
 *
 * Top panel: the BAA–Treasury spread (what the market charges for corporate
 * credit), each monthly segment colored by the Cycle Probability band read
 * that month. Middle strip: the Excess Bond Premium percentile. Bottom panel:
 * what followed — the business-loan charge-off rate, or public Chapter 11
 * filings per quarter (toggle). One crosshair runs through all three.
 *
 * Canvas, cream theme, data from src/data/rxRiskGauge.json.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { useCanvasSize, FONT_SANS, FONT_SERIF, stressColor } from '@/components/fulcrum/chartUtils';

export interface GaugeRow { m: string; baa: number | null; p: number | null; ebp: number | null; corb: number | null; ch11: number | null }

export const BAND_COLORS = ['#1f6b3a', '#6fb487', '#d98484', '#8a1818'];
const INK = '#1a1a1a';
const SOFT = '#5a5650';
const GRID = '#e5e0d2';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const monthLabel = (m: string) => `${MONTHS[+m.slice(5) - 1]} ${m.slice(0, 4)}`;
export const bandOf = (p: number, cuts: number[]) => cuts.filter(c => p >= c).length;

interface Props {
  rows: GaugeRow[];
  cuts: number[];
  bandNames: string[];
  lower: 'corb' | 'ch11';
}

export const RiskGaugeChart = ({ rows, cuts, bandNames, lower }: Props) => {
  const ref = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const dims = useCanvasSize(ref, { aspectRatio: 0.52, minHeightPx: 400, maxHeightPx: 600 });
  const [hover, setHover] = useState<number | null>(null);

  // Quarterly Ch11 sums, plotted at the quarter's middle month.
  const ch11Q = useMemo(() => {
    const out: { i: number; v: number }[] = [];
    for (let i = 0; i < rows.length; i++) {
      const mo = +rows[i].m.slice(5);
      if (mo % 3 !== 1 || rows[i].ch11 == null) continue;
      const q = rows.slice(i, i + 3).filter(r => r.ch11 != null);
      if (q.length === 3) out.push({ i: i + 1, v: q.reduce((a, r) => a + (r.ch11 as number), 0) });
    }
    return out;
  }, [rows]);

  const geom = useMemo(() => {
    if (!dims.cssW) return null;
    const W = dims.cssW, H = dims.cssH;
    const PAD = { l: 44, r: dims.isNarrow ? 10 : 18, t: 26, b: 24 };
    const top0 = PAD.t, top1 = Math.round(H * 0.56);
    const strip0 = top1 + 22, strip1 = strip0 + 12;
    const low0 = strip1 + 30, low1 = H - PAD.b;
    const n = rows.length;
    const x = (i: number) => PAD.l + ((W - PAD.l - PAD.r) * i) / Math.max(1, n - 1);
    const baaMax = Math.ceil(Math.max(...rows.map(r => r.baa ?? 0)) / 100) * 100;
    const yTop = (v: number) => top1 - ((top1 - top0) * v) / baaMax;
    const lowMax = lower === 'corb'
      ? Math.ceil(Math.max(...rows.map(r => r.corb ?? 0)))
      : Math.ceil(Math.max(...ch11Q.map(q => q.v)) / 10) * 10;
    const yLow = (v: number) => low1 - ((low1 - low0) * v) / lowMax;
    return { W, H, PAD, top0, top1, strip0, strip1, low0, low1, x, yTop, yLow, baaMax, lowMax };
  }, [dims, rows, lower, ch11Q]);

  useEffect(() => {
    const c = cv.current;
    if (!c || !geom) return;
    const { W, H, PAD, top0, top1, strip0, strip1, low0, low1, x, yTop, yLow, baaMax, lowMax } = geom;
    c.width = W * dims.dpr; c.height = H * dims.dpr;
    c.style.width = `${W}px`; c.style.height = `${H}px`;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    ctx.setTransform(dims.dpr, 0, 0, dims.dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    // Panel titles.
    ctx.font = `600 12px ${FONT_SANS}`;
    ctx.fillStyle = INK;
    ctx.textAlign = 'left';
    const nar = dims.isNarrow;
    ctx.fillText(nar ? 'BAA spread, bps, gauge color' : 'BAA–Treasury spread, bps, colored by the gauge', PAD.l, top0 - 10);
    ctx.fillText(nar ? 'Bond risk premium, pctl' : 'Bond risk premium (EBP), percentile', PAD.l, strip0 - 6);
    ctx.fillText(lower === 'corb'
      ? (nar ? 'Then: charge-off rate, %' : 'What followed: business-loan charge-off rate, %')
      : (nar ? 'Then: public Ch11s per quarter' : 'What followed: public Chapter 11 filings per quarter'), PAD.l, low0 - 10);

    // Grids + axis labels.
    ctx.font = `11px ${FONT_SERIF}`;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    const grid = (y: number, label: string) => {
      ctx.strokeStyle = GRID; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(PAD.l, y); ctx.lineTo(W - PAD.r, y); ctx.stroke();
      ctx.fillStyle = SOFT; ctx.fillText(label, PAD.l - 6, y);
    };
    const step = baaMax > 400 ? 200 : 100;
    for (let v = 0; v <= baaMax; v += step) grid(yTop(v), String(v));
    const lstep = lower === 'corb' ? (lowMax > 2 ? 1 : 0.5) : lowMax > 40 ? 20 : 10;
    for (let v = 0; v <= lowMax + 1e-9; v += lstep) grid(yLow(v), lower === 'corb' ? v.toFixed(lstep < 1 ? 1 : 0) : String(v));
    ctx.textBaseline = 'alphabetic';

    // X labels: every 2 or 4 years.
    ctx.textAlign = 'center';
    ctx.fillStyle = SOFT;
    const every = dims.isNarrow ? 6 : 2;
    rows.forEach((r, i) => {
      const yr = +r.m.slice(0, 4);
      if (r.m.endsWith('-01') && yr % every === 0) ctx.fillText(String(yr), x(i), H - 7);
    });

    // Risk-colored spread line.
    ctx.lineWidth = 2.2;
    ctx.lineCap = 'round';
    for (let i = 1; i < rows.length; i++) {
      const a = rows[i - 1], b = rows[i];
      if (a.baa == null || b.baa == null || b.p == null) continue;
      ctx.strokeStyle = BAND_COLORS[bandOf(b.p, cuts)];
      ctx.beginPath(); ctx.moveTo(x(i - 1), yTop(a.baa)); ctx.lineTo(x(i), yTop(b.baa)); ctx.stroke();
    }
    ctx.lineCap = 'butt';

    // Legend (top right).
    if (!dims.isNarrow) {
      ctx.font = `600 11px ${FONT_SANS}`;
      ctx.textAlign = 'left';
      let lx = W - PAD.r;
      const items = bandNames.map((n, k) => ({ n, c: BAND_COLORS[k] })).reverse();
      items.forEach(it => {
        const tw = ctx.measureText(it.n).width;
        lx -= tw + 22;
        ctx.fillStyle = it.c; ctx.fillRect(lx, top0 - 19, 12, 10);
        ctx.fillStyle = INK; ctx.fillText(it.n, lx + 16, top0 - 10);
      });
    }

    // EBP strip.
    const cw = (W - PAD.l - PAD.r) / Math.max(1, rows.length - 1);
    rows.forEach((r, i) => {
      if (r.ebp == null) return;
      ctx.fillStyle = stressColor(r.ebp * 100, 1);
      ctx.fillRect(x(i) - cw / 2, strip0, cw + 0.5, strip1 - strip0);
    });

    // Lower panel.
    if (lower === 'corb') {
      ctx.strokeStyle = INK; ctx.lineWidth = 1.8;
      ctx.beginPath();
      let started = false;
      rows.forEach((r, i) => {
        if (r.corb == null) return;
        if (!started) { ctx.moveTo(x(i), yLow(r.corb)); started = true; } else ctx.lineTo(x(i), yLow(r.corb));
      });
      ctx.stroke();
    } else {
      const bw = Math.max(2, cw * 3 * 0.7);
      ch11Q.forEach(q => {
        const p = rows[q.i]?.p;
        ctx.fillStyle = p == null ? '#b5aea2' : '#7d766a';
        ctx.fillRect(x(q.i) - bw / 2, yLow(q.v), bw, low1 - yLow(q.v));
      });
      if (ch11Q.length) {
        ctx.font = `11px ${FONT_SANS}`; ctx.fillStyle = SOFT; ctx.textAlign = 'right';
        if (!dims.isNarrow) ctx.fillText('Our EDGAR record starts in 2012', x(ch11Q[0].i) - 8, yLow(lowMax * 0.5));
      }
    }

    // Crosshair.
    if (hover != null) {
      ctx.strokeStyle = 'rgba(26,26,26,0.45)'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(x(hover), top0); ctx.lineTo(x(hover), low1); ctx.stroke();
      const r = rows[hover];
      if (r.baa != null && r.p != null) {
        ctx.fillStyle = BAND_COLORS[bandOf(r.p, cuts)];
        ctx.beginPath(); ctx.arc(x(hover), yTop(r.baa), 4, 0, Math.PI * 2); ctx.fill();
      }
    }
  }, [geom, dims, rows, cuts, bandNames, lower, ch11Q, hover]);

  const onMove = (clientX: number) => {
    if (!geom || !cv.current) return;
    const b = cv.current.getBoundingClientRect();
    const i = Math.round(((clientX - b.left - geom.PAD.l) / (geom.W - geom.PAD.l - geom.PAD.r)) * (rows.length - 1));
    setHover(i >= 0 && i < rows.length ? i : null);
  };

  const hr = hover != null ? rows[hover] : null;
  const tipLeft = geom && hover != null ? Math.min(geom.x(hover) + 12, geom.W - 230) : 0;
  const q = hr && hover != null ? ch11Q.find(c => Math.abs(c.i - hover) <= 1) : undefined;

  return (
    <div ref={ref} className="relative" style={{ width: '100%' }}>
      <canvas
        ref={cv}
        onMouseMove={e => onMove(e.clientX)}
        onMouseLeave={() => setHover(null)}
        onTouchStart={e => onMove(e.touches[0].clientX)}
        onTouchMove={e => onMove(e.touches[0].clientX)}
        role="img"
        aria-label="BAA-Treasury spread since 2000 colored by the credit-cycle risk gauge, with the bond risk premium and charge-offs below"
        style={{ display: 'block', cursor: 'crosshair', touchAction: 'pan-y' }}
      />
      {hr && geom && (
        <div
          className="absolute pointer-events-none t-caption"
          style={{
            left: tipLeft, top: geom.top0 + 8, width: 218, padding: '8px 10px',
            background: 'var(--paper-raised)', border: '1px solid var(--rule)', color: 'var(--ink)', lineHeight: 1.45,
          }}
        >
          <div style={{ fontWeight: 600 }}>{monthLabel(hr.m)}</div>
          {hr.p != null && (
            <div>
              Gauge: <b style={{ color: BAND_COLORS[bandOf(hr.p, cuts)] }}>{bandNames[bandOf(hr.p, cuts)]}</b>, {Math.round(hr.p * 100)}% odds
            </div>
          )}
          {hr.baa != null && <div>Spread: {hr.baa} bps</div>}
          {hr.ebp != null && <div>Bond premium: {Math.round(hr.ebp * 100)}th pctl</div>}
          {hr.corb != null && <div>Charge-offs: {hr.corb.toFixed(2)}%</div>}
          {q && <div>Public Ch11s that quarter: {q.v}</div>}
        </div>
      )}
    </div>
  );
};
