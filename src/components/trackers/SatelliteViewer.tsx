/**
 * SatelliteViewer — month-by-month Sentinel-2 view of one site with the
 * cleared / built pixels tinted. The change mask PNG stores, per pixel,
 * R = first-cleared row index + 1 and G = first-built row index + 1
 * (0 = never), so one image drives every month's overlay.
 */

import { useEffect, useRef, useState } from 'react';
import { FONT_SANS } from '@/components/fulcrum/chartUtils';
import type { DcRow } from './BuildProgressChart';

const BASE = `${import.meta.env.BASE_URL}trackers/datacenters/`;
export const OVERLAY_CLEARED: [number, number, number] = [255, 90, 110];
export const OVERLAY_BUILT: [number, number, number] = [110, 225, 240];

const imgCache = new Map<string, Promise<HTMLImageElement>>();
const maskCache = new Map<string, Promise<ImageData>>();

function loadImg(src: string) {
  if (!imgCache.has(src)) {
    imgCache.set(src, new Promise((res, rej) => {
      const i = new Image();
      i.onload = () => res(i);
      i.onerror = rej;
      i.src = src;
    }));
  }
  return imgCache.get(src)!;
}

function loadMask(site: string) {
  if (!maskCache.has(site)) {
    maskCache.set(site, loadImg(`${BASE}${site}-change.png`).then(im => {
      const c = document.createElement('canvas');
      c.width = im.width; c.height = im.height;
      const g = c.getContext('2d')!;
      g.drawImage(im, 0, 0);
      return g.getImageData(0, 0, im.width, im.height);
    }));
  }
  return maskCache.get(site)!;
}

interface Props { site: string; rows: DcRow[]; idx: number; px: number; km: number; overlay: boolean }

export const SatelliteViewer = ({ site, rows, idx, px, km, overlay }: Props) => {
  const cv = useRef<HTMLCanvasElement>(null);
  const [cssW, setCssW] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    const el = cv.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setCssW(el.clientWidth));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    let live = true;
    const r = rows[idx];
    if (!r) return;
    (async () => {
      try {
        const im = await loadImg(`${BASE}${site}-${r.m}.jpg`);
        const c = cv.current;
        if (!live || !c) return;
        c.width = px; c.height = px;
        const ctx = c.getContext('2d')!;
        ctx.drawImage(im, 0, 0, px, px);
        if (overlay) {
          const mask = await loadMask(site);
          if (!live) return;
          const o = ctx.getImageData(0, 0, px, px);
          const a = o.data, b = mask.data;
          for (let i = 0; i < a.length; i += 4) {
            const cl = b[i] - 1, br = b[i + 1] - 1;
            const col = br >= 0 && br <= idx ? OVERLAY_BUILT : cl >= 0 && cl <= idx ? OVERLAY_CLEARED : null;
            if (col) {
              a[i] = a[i] * 0.4 + col[0] * 0.6;
              a[i + 1] = a[i + 1] * 0.4 + col[1] * 0.6;
              a[i + 2] = a[i + 2] * 0.4 + col[2] * 0.6;
            }
          }
          ctx.putImageData(o, 0, 0);
        }
        setFailed(false);
      } catch {
        if (live) setFailed(true);
      }
    })();
    return () => { live = false; };
  }, [site, rows, idx, px, overlay]);

  const kmPx = cssW / km;

  return (
    <div style={{ position: 'relative', background: '#0d1a1f' }}>
      <canvas
        ref={cv}
        style={{ width: '100%', aspectRatio: '1', display: 'block' }}
        aria-label={`Satellite image of the site, ${rows[idx]?.m ?? ''}`}
      />
      {failed && (
        <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', color: '#fff', fontFamily: FONT_SANS }}>
          The image did not load.
        </div>
      )}
      {cssW > 0 && (
        <div style={{ position: 'absolute', left: 14, bottom: 12, color: '#fff', fontFamily: FONT_SANS, fontSize: 12, textShadow: '0 1px 2px #000' }}>
          <i style={{ display: 'block', height: 4, width: kmPx, background: '#fff', marginBottom: 3 }} />
          1 km
        </div>
      )}
    </div>
  );
};

export default SatelliteViewer;
