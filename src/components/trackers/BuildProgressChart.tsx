/**
 * BuildProgressChart — cleared vs built hectares for one data-center site.
 *
 * Canvas, cream theme. Two cumulative lines (cleared, roofs/pads) on a fixed
 * Jan 2024 → latest monthly axis, dashed event markers, and optionally a
 * lower panel of new land cleared per month (bars turn red from `redFrom`).
 * Hover shows the month; click calls onPick(rowIndex) so the satellite
 * viewer can jump to that image.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useCanvasSize, FONT_SANS, FONT_SERIF } from '@/components/fulcrum/chartUtils';

export interface DcRow { m: string; date: string; cleared: number; built: number; scene: string }
export interface DcEvent { m: string; label: string; red?: boolean }

export const DC_RED = '#c8102e';
export const DC_NAVY = '#1f4a6b';
const INK = '#1a1a1a';
const SOFT = '#5a5650';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

export const monthName = (m: string) => `${MONTHS[+m.slice(5) - 1]} ${m.slice(0, 4)}`;

const mIndex = (m: string) => (+m.slice(0, 4) - 2024) * 12 + (+m.slice(5) - 1);

function niceStep(max: number): number {
  return [10, 20, 25, 50, 100, 200, 250, 500].find(v => v * 4 >= max) ?? 1000;
}

interface Props {
  rows: DcRow[];
  events: DcEvent[];
  bars?: boolean;
  redFrom?: string;
  height?: number;
  activeIdx?: number | null;
  onPick?: (i: number) => void;
}

export const BuildProgressChart = ({ rows, events, bars = false, redFrom, height, activeIdx, onPick }: Props) => {
  const ref = useRef<HTMLDivElement>(null);
  const cv = useRef<HTMLCanvasElement>(null);
  const dims = useCanvasSize(ref, {
    aspectRatio: bars ? 0.38 : 0.5,
    minHeightPx: height ?? (bars ? 340 : 220),
    maxHeightPx: bars ? 460 : 300,
  });
  const [hover, setHover] = useState<number | null>(null);

  const geom = useMemo(() => {
    if (!dims.cssW || rows.length === 0) return null;
    const W = dims.cssW, H = dims.cssH;
    const wideLabels = bars && !dims.isNarrow;
    const PAD = { l: 40, r: wideLabels ? 96 : 14, t: bars ? 34 : 14, b: 26 };
    const nM = Math.max(mIndex(rows[rows.length - 1].m), ...events.map(e => mIndex(e.m))) + 1;
    const top = bars ? H * 0.62 : H - PAD.b;
    const step = niceStep(Math.max(...rows.map(r => r.cleared)));
    const yMax = step * 4;
    const x = (i: number) => PAD.l + ((W - PAD.l - PAD.r) * i) / Math.max(1, nM - 1);
    const y = (v: number) => PAD.t + (top - PAD.t) * (1 - v / yMax);
    return { W, H, PAD, nM, top, yMax, x, y, wideLabels };
  }, [dims, rows, bars, events]);

  const draw = useCallback(() => {
    const c = cv.current;
    if (!c || !geom) return;
    const ctx = c.getContext('2d');
    if (!ctx) return;
    const { W, H, PAD, nM, top, yMax, x, y, wideLabels } = geom;
    c.style.width = `${W}px`;
    c.style.height = `${H}px`;
    c.width = Math.round(W * dims.dpr);
    c.height = Math.round(H * dims.dpr);
    ctx.setTransform(dims.dpr, 0, 0, dims.dpr, 0, 0);
    ctx.clearRect(0, 0, W, H);

    // Grid.
    ctx.font = `11px ${FONT_SERIF}`;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    for (let k = 0; k <= 4; k++) {
      const v = (yMax * k) / 4;
      ctx.strokeStyle = k === 0 ? INK : 'rgba(26,26,26,0.08)';
      ctx.beginPath(); ctx.moveTo(PAD.l, y(v)); ctx.lineTo(W - PAD.r, y(v)); ctx.stroke();
      ctx.fillStyle = SOFT;
      ctx.fillText(String(Math.round(v)), PAD.l - 6, y(v));
    }
    // X labels.
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    for (let i = 0; i < nM; i++) {
      const mo = i % 12;
      if (mo === 0) ctx.fillText(String(2024 + i / 12), x(i), H - 7);
      else if (mo === 6 && !dims.isNarrow) ctx.fillText('Jul', x(i), H - 7);
    }

    // Months on the axis past the last clear image (an event can sit there):
    // shade them so a marker there doesn't read as a forecast.
    const lastIdx = mIndex(rows[rows.length - 1].m);
    if (nM - 1 > lastIdx) {
      const x0 = x(lastIdx), x1 = Math.min(W - PAD.r, x(nM - 1) + 6);
      ctx.fillStyle = 'rgba(26,26,26,0.05)';
      ctx.fillRect(x0, PAD.t, x1 - x0, top - PAD.t);
    }

    // Events.
    events.forEach((ev, j) => {
      const xx = x(mIndex(ev.m));
      ctx.strokeStyle = ev.red ? DC_RED : 'rgba(26,26,26,0.35)';
      ctx.setLineDash([2, 3]);
      ctx.beginPath(); ctx.moveTo(xx, PAD.t); ctx.lineTo(xx, top); ctx.stroke();
      ctx.setLineDash([]);
      if (W < 420) return;
      ctx.font = `600 11px ${FONT_SANS}`;
      const tw = ctx.measureText(ev.label).width;
      const endA = ev.red || xx + tw + 6 > W - PAD.r;
      ctx.textAlign = endA ? 'right' : 'left';
      ctx.fillStyle = ev.red ? DC_RED : INK;
      ctx.fillText(ev.label, xx + (endA ? -4 : 4), PAD.t + 10 + (j % 2) * 14);
    });

    // Lines.
    const line = (key: 'cleared' | 'built', color: string, label: string) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = 2.4;
      ctx.lineJoin = 'round';
      ctx.beginPath();
      rows.forEach((r, i) => {
        const px = x(mIndex(r.m)), py = y(r[key]);
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      });
      ctx.stroke();
      ctx.lineWidth = 1;
      const L = rows[rows.length - 1];
      ctx.fillStyle = color;
      ctx.beginPath(); ctx.arc(x(mIndex(L.m)), y(L[key]), 3.5, 0, Math.PI * 2); ctx.fill();
      if (wideLabels) {
        ctx.font = `600 11px ${FONT_SANS}`;
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(`${label} ${Math.round(L[key])}`, x(mIndex(L.m)) + 8, y(L[key]));
        ctx.textBaseline = 'alphabetic';
      }
    };
    line('cleared', DC_RED, 'Cleared');
    line('built', DC_NAVY, 'Roofs, pads');

    // Per-month clearing bars.
    if (bars) {
      const inc = rows.map((r, i) => ({
        m: r.m,
        v: i ? Math.max(0, (r.cleared - rows[i - 1].cleared) / (mIndex(r.m) - mIndex(rows[i - 1].m))) : 0,
      }));
      const bmax = Math.max(1, ...inc.map(d => d.v));
      const by0 = H - PAD.b - 14;
      const bh = by0 - (top + 34);
      const bw = ((W - PAD.l - PAD.r) / nM) * 0.7;
      ctx.font = `600 11px ${FONT_SANS}`;
      ctx.textAlign = 'left';
      ctx.fillStyle = INK;
      ctx.fillText('New land cleared per month, hectares', PAD.l, top + 22);
      inc.forEach(d => {
        const h = (bh * d.v) / bmax;
        ctx.fillStyle = redFrom && d.m >= redFrom ? DC_RED : '#b5aea2';
        ctx.fillRect(x(mIndex(d.m)) - bw / 2, by0 - h, bw, h);
      });
      ctx.strokeStyle = SOFT;
      ctx.beginPath(); ctx.moveTo(PAD.l, by0); ctx.lineTo(W - PAD.r, by0); ctx.stroke();
    }

    // Cursor.
    const ci = hover ?? activeIdx;
    if (ci != null && rows[ci]) {
      const xx = x(mIndex(rows[ci].m));
      ctx.strokeStyle = hover != null ? INK : 'rgba(26,26,26,0.35)';
      ctx.beginPath(); ctx.moveTo(xx, PAD.t); ctx.lineTo(xx, H - PAD.b); ctx.stroke();
    }
  }, [geom, dims, rows, events, bars, redFrom, hover, activeIdx]);

  useEffect(() => { draw(); }, [draw]);

  const nearest = (clientX: number) => {
    if (!geom || !cv.current) return null;
    const b = cv.current.getBoundingClientRect();
    const i = Math.round(((clientX - b.left - geom.PAD.l) / (geom.W - geom.PAD.l - geom.PAD.r)) * (geom.nM - 1));
    let best = 0;
    rows.forEach((r, j) => { if (Math.abs(mIndex(r.m) - i) < Math.abs(mIndex(rows[best].m) - i)) best = j; });
    return best;
  };

  const hr = hover != null ? rows[hover] : null;
  const tipX = hr && geom ? Math.min(geom.x(mIndex(hr.m)) + 12, geom.W - 200) : 0;

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <canvas
        ref={cv}
        style={{ cursor: onPick ? 'pointer' : 'default', display: 'block' }}
        onMouseMove={e => setHover(nearest(e.clientX))}
        onMouseLeave={() => setHover(null)}
        onClick={e => { const i = nearest(e.clientX); if (i != null && onPick) onPick(i); }}
        role="img"
        aria-label="Hectares cleared and hectares of roofs and pads by month"
      />
      {hr && geom && (
        <div
          style={{
            position: 'absolute', top: geom.PAD.t + 20, left: tipX, width: 188, pointerEvents: 'none',
            background: '#fff', border: '1px solid #d9d4c7', padding: '6px 9px', fontFamily: FONT_SERIF,
            fontSize: 12.5, lineHeight: 1.45, boxShadow: '0 4px 12px rgba(0,0,0,0.08)', color: INK,
          }}
        >
          <div style={{ fontFamily: FONT_SANS, fontWeight: 700, fontSize: 11.5 }}>{monthName(hr.m)}</div>
          <div><span style={{ color: DC_RED }}>■</span> Cleared: <b>{Math.round(hr.cleared)}</b> ha</div>
          <div><span style={{ color: DC_NAVY }}>■</span> Roofs and pads: <b>{Math.round(hr.built)}</b> ha</div>
          {onPick && <div style={{ color: SOFT, fontStyle: 'italic' }}>Click to see this image</div>}
        </div>
      )}
    </div>
  );
};

export default BuildProgressChart;
