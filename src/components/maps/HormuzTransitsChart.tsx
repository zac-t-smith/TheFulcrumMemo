/**
 * Hormuz Transits Chart — ground truth for the "closed by insurance" thesis.
 *
 * Daily vessel transits through the Strait of Hormuz from IMF PortWatch
 * (AIS-derived), smoothed to a 7-day average. The 2025 daily mean is the
 * pre-war baseline. The shaded band starts at Day 1 (Feb 28, 2026).
 *
 * Every number on the chart (baseline, latest, % change) is computed from
 * the data file, so the readout moves with each weekly PortWatch refresh.
 * Data: src/data/hormuzTransitsHistory.ts, written by
 * quant/scripts/fetch_portwatch.py via .github/workflows/fetch-portwatch.yml.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { hormuzTransitsHistory } from '@/data/hormuzTransitsHistory';
import { useCanvasSize, FONT_SANS, FONT_SERIF, formatAsOf } from '@/components/fulcrum/chartUtils';

const WAR_START = '2026-02-28';
const BASELINE_YEAR = '2025';
const INK = '#1a1a1a';
const INK_SOFT = '#4a4a4a';
const RED = '#c8102e';
const NAVY = '#1f4a6b';

interface SmoothedPoint {
  date: string;
  t: number;
  total: number;   // 7-day trailing mean
  tanker: number;  // 7-day trailing mean
  rawTotal: number;
}

function smooth(): SmoothedPoint[] {
  const src = hormuzTransitsHistory;
  const out: SmoothedPoint[] = [];
  for (let i = 6; i < src.length; i++) {
    const win = src.slice(i - 6, i + 1);
    out.push({
      date: src[i].date,
      t: Date.parse(src[i].date),
      total: win.reduce((s, p) => s + p.total, 0) / 7,
      tanker: win.reduce((s, p) => s + (p.tanker ?? 0), 0) / 7,
      rawTotal: src[i].total,
    });
  }
  return out;
}

function mean(xs: number[]): number {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;
}

export const HormuzTransitsChart = () => {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const dims = useCanvasSize(containerRef, { aspectRatio: 360 / 1040, minHeightPx: 260 });
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const series = useMemo(smooth, []);
  const stats = useMemo(() => {
    const base = hormuzTransitsHistory.filter(p => p.date.startsWith(BASELINE_YEAR));
    const baseTotal = mean(base.map(p => p.total));
    const baseTanker = mean(base.map(p => p.tanker ?? 0));
    const last = series[series.length - 1];
    return {
      baseTotal,
      baseTanker,
      last,
      pct: last ? (last.total / baseTotal - 1) * 100 : 0,
    };
  }, [series]);

  // Geometry shared by draw() and the hover handler.
  const geom = useMemo(() => {
    if (series.length === 0 || dims.cssW === 0) return null;
    const PAD = { l: 44, r: dims.isNarrow ? 16 : 110, t: 44, b: 40 };
    const plotW = dims.cssW - PAD.l - PAD.r;
    const plotH = dims.cssH - PAD.t - PAD.b;
    const tMin = series[0].t;
    const tMax = series[series.length - 1].t;
    const rawMax = Math.max(...series.map(p => p.total), stats.baseTotal);
    const step = rawMax > 120 ? 40 : 20;
    const yMax = Math.ceil((rawMax * 1.08) / step) * step;
    const xOf = (t: number) => PAD.l + ((t - tMin) / (tMax - tMin)) * plotW;
    const yOf = (v: number) => PAD.t + plotH - (v / yMax) * plotH;
    return { PAD, plotW, plotH, tMin, tMax, yMax, step, xOf, yOf };
  }, [series, dims, stats.baseTotal]);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !geom) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const { cssW, cssH, dpr, isNarrow } = dims;
    canvas.style.width = `${cssW}px`;
    canvas.style.height = `${cssH}px`;
    canvas.width = Math.round(cssW * dpr);
    canvas.height = Math.round(cssH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, cssW, cssH);

    const { PAD, plotW, plotH, yMax, step, xOf, yOf } = geom;
    const plotX = PAD.l;
    const plotY = PAD.t;

    // Title.
    ctx.fillStyle = INK;
    ctx.font = `bold 13px ${FONT_SANS}`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(isNarrow ? 'Hormuz: ships per day' : 'Strait of Hormuz: ships through the strait per day', plotX, 6);
    ctx.font = `italic 11px ${FONT_SERIF}`;
    ctx.fillStyle = INK_SOFT;
    ctx.fillText(isNarrow ? '7-day average. IMF PortWatch (AIS).' : '7-day average, all vessels and tankers. IMF PortWatch, AIS-derived.', plotX, 24);

    // War shading.
    const xWar = xOf(Date.parse(WAR_START));
    ctx.fillStyle = 'rgba(200,16,46,0.06)';
    ctx.fillRect(xWar, plotY, plotX + plotW - xWar, plotH);
    ctx.fillStyle = RED;
    ctx.font = `bold 10px ${FONT_SANS}`;
    ctx.textAlign = 'left';
    ctx.fillText('WAR · DAY 1', xWar + 5, plotY + 5);

    // Grid + y ticks.
    ctx.strokeStyle = 'rgba(26,26,26,0.07)';
    ctx.lineWidth = 1;
    ctx.font = `11px ${FONT_SERIF}`;
    ctx.fillStyle = INK;
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    for (let v = 0; v <= yMax; v += step) {
      const y = yOf(v);
      ctx.beginPath();
      ctx.moveTo(plotX, y);
      ctx.lineTo(plotX + plotW, y);
      ctx.stroke();
      ctx.fillText(String(v), plotX - 6, y);
    }

    // X ticks: quarters (months if narrow window).
    ctx.fillStyle = INK_SOFT;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const d0 = new Date(series[0].t);
    const d1 = new Date(series[series.length - 1].t);
    const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    const every = isNarrow ? 6 : 3;
    for (let y = d0.getUTCFullYear(); y <= d1.getUTCFullYear(); y++) {
      for (let m = 0; m < 12; m += every) {
        const t = Date.UTC(y, m, 1);
        if (t < series[0].t || t > series[series.length - 1].t) continue;
        const x = xOf(t);
        ctx.strokeStyle = 'rgba(26,26,26,0.25)';
        ctx.beginPath();
        ctx.moveTo(x, plotY + plotH);
        ctx.lineTo(x, plotY + plotH + 4);
        ctx.stroke();
        ctx.fillText(m === 0 ? String(y) : MONTHS[m], x, plotY + plotH + 7);
      }
    }

    // Baseline.
    const yBase = yOf(stats.baseTotal);
    ctx.setLineDash([4, 4]);
    ctx.strokeStyle = 'rgba(26,26,26,0.5)';
    ctx.beginPath();
    ctx.moveTo(plotX, yBase);
    ctx.lineTo(plotX + plotW, yBase);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.font = `italic 11px ${FONT_SERIF}`;
    ctx.fillStyle = INK_SOFT;
    ctx.textBaseline = 'bottom';
    if (isNarrow) {
      ctx.textAlign = 'right';
      ctx.fillText(`2025 avg ${stats.baseTotal.toFixed(0)}/day`, plotX + plotW - 4, yBase - 2);
    } else {
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(`2025 avg ${stats.baseTotal.toFixed(0)}/day`, plotX + plotW + 6, yBase);
    }

    // Lines.
    const line = (key: 'total' | 'tanker', color: string, width: number) => {
      ctx.strokeStyle = color;
      ctx.lineWidth = width;
      ctx.lineJoin = 'round';
      ctx.beginPath();
      series.forEach((p, i) => {
        const x = xOf(p.t);
        const y = yOf(p[key]);
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
    };
    line('tanker', NAVY, 1.4);
    line('total', RED, 2);

    // Axis rule.
    ctx.strokeStyle = INK;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(plotX, plotY + plotH);
    ctx.lineTo(plotX + plotW, plotY + plotH);
    ctx.stroke();

    // Direct labels at the right edge (wide screens).
    const last = stats.last;
    if (last && !isNarrow) {
      ctx.font = `bold 11px ${FONT_SANS}`;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      const yT = yOf(last.total);
      const yK = yOf(last.tanker);
      const gap = Math.max(14, Math.abs(yK - yT));
      ctx.fillStyle = RED;
      ctx.fillText(`All ${last.total.toFixed(1)}`, plotX + plotW + 6, Math.min(yT, yK) - (gap === 14 ? 7 : 0));
      ctx.fillStyle = NAVY;
      ctx.fillText(`Tankers ${last.tanker.toFixed(1)}`, plotX + plotW + 6, Math.max(yT, yK) + (gap === 14 ? 7 : 0));
    }

    // Hover crosshair.
    if (hoverIdx !== null) {
      const p = series[hoverIdx];
      const x = xOf(p.t);
      ctx.strokeStyle = 'rgba(26,26,26,0.4)';
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(x, plotY);
      ctx.lineTo(x, plotY + plotH);
      ctx.stroke();
      for (const [v, c] of [[p.total, RED], [p.tanker, NAVY]] as const) {
        ctx.fillStyle = c;
        ctx.beginPath();
        ctx.arc(x, yOf(v), 3.5, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }, [geom, dims, series, stats, hoverIdx]);

  useEffect(() => { draw(); }, [draw]);

  const onMove = (e: React.MouseEvent<HTMLCanvasElement>) => {
    if (!geom) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    if (x < geom.PAD.l || x > geom.PAD.l + geom.plotW) { setHoverIdx(null); return; }
    const t = geom.tMin + ((x - geom.PAD.l) / geom.plotW) * (geom.tMax - geom.tMin);
    let lo = 0, hi = series.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (series[mid].t < t) lo = mid + 1; else hi = mid;
    }
    setHoverIdx(lo);
  };

  const hp = hoverIdx !== null ? series[hoverIdx] : null;
  const tipLeft = hp && geom ? Math.min(geom.xOf(hp.t) + 12, dims.cssW - 190) : 0;

  return (
    <div
      className="p-4 mb-4"
      style={{
        background: '#fbf9f3',
        border: '1px solid #d9d4c7',
        boxShadow: '0 1px 0 rgba(0,0,0,0.04), 0 8px 24px rgba(0,0,0,0.06)',
        color: INK,
      }}
    >
      <div ref={containerRef} style={{ position: 'relative' }}>
        <canvas ref={canvasRef} onMouseMove={onMove} onMouseLeave={() => setHoverIdx(null)} role="img" aria-label={`Ships through the Strait of Hormuz per day since 2025, 7-day average; latest ${stats.last ? stats.last.total.toFixed(1) : ""} a day against a 2025 average of ${Math.round(stats.baseTotal)}`} />
        {hp && geom && (
          <div
            style={{
              position: 'absolute', top: geom.PAD.t + 6, left: tipLeft, width: 178,
              background: '#fff', border: '1px solid #d9d4c7', padding: '6px 8px',
              fontFamily: FONT_SERIF, fontSize: 12, lineHeight: 1.45, pointerEvents: 'none',
              boxShadow: '0 4px 12px rgba(0,0,0,0.08)',
            }}
          >
            <div style={{ fontFamily: FONT_SANS, fontWeight: 700, fontSize: 11 }}>{formatAsOf(hp.date)}</div>
            <div><span style={{ color: RED }}>■</span> All vessels: <b>{hp.total.toFixed(1)}</b>/day</div>
            <div><span style={{ color: NAVY }}>■</span> Tankers: <b>{hp.tanker.toFixed(1)}</b>/day</div>
            <div style={{ color: INK_SOFT }}>
              {((hp.total / stats.baseTotal - 1) * 100).toFixed(0)}% vs 2025 avg · that day: {hp.rawTotal}
            </div>
          </div>
        )}
      </div>
      <div
        style={{ display: 'flex', flexWrap: 'wrap', gap: '6px 18px', marginTop: 8, fontFamily: FONT_SERIF, fontSize: 13 }}
      >
        <span>
          <b style={{ color: RED }}>{stats.pct.toFixed(0)}%</b> vs the 2025 average
          ({stats.last?.total.toFixed(1)} vs {stats.baseTotal.toFixed(0)} ships a day)
        </span>
        <span>
          Tankers: <b>{stats.last?.tanker.toFixed(1)}</b>/day vs {stats.baseTanker.toFixed(0)} in 2025
        </span>
      </div>
      <div style={{ marginTop: 6, fontFamily: FONT_SANS, fontSize: 11, color: INK_SOFT }}>
        Source: IMF PortWatch (portwatch.imf.org), Daily Chokepoints Data. Latest data {formatAsOf(stats.last?.date)}; PortWatch publishes weekly with about a one-week lag.
      </div>
    </div>
  );
};

export default HormuzTransitsChart;
