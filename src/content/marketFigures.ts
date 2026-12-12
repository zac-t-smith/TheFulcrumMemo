/**
 * Single source of truth for market figures referenced across pages.
 *
 * Any Brent spot, baseline price, day count, or snapshot date that appears
 * in prose, kickers, or stat blocks on more than one page should live here.
 * Charts continue to read from the full historical series files
 * (src/data/*.ts) — those are authoritative time-series data, not display
 * figures.
 *
 * If you update a number, bump the `asOf` field and re-check pages that
 * import it.
 */

export const SERIES_SNAPSHOT = {
  // The Iran series data is archived — this is the authoritative "as of" date
  // every page uses when labeling itself "data as of ...".
  asOf: 'Apr 26, 2026' as const,
};

// Archive snapshot figures are DERIVED from the FRED series files, taking the
// last published observation on or before the archive date. Apr 26, 2026 was
// a Sunday, so the "as of" date each tile shows is the real trading date
// (Apr 24). Earlier drafts hardcoded Brent 124.60 / WTI 113.90 for Apr 26
// from a hand-entered table; FRED/EIA has no print that day and its Apr 24
// close was 111.86. HY also used to read the series' LAST element, which the
// daily data bot kept moving past the archive date.
import { hyOasHistory } from '@/data/hyOasHistory';
import { brentSpotHistory } from '@/data/brentSpotHistory';
import { vixHistory } from '@/data/vixHistory';
import type { DailyDataPoint } from '@/data/types';

export const ARCHIVE_ISO = '2026-04-26';

/** Last point in a date-sorted series on or before `iso`. */
export function lastOnOrBefore(series: DailyDataPoint[], iso: string): DailyDataPoint | undefined {
  let hit: DailyDataPoint | undefined;
  for (const p of series) {
    if (p.date > iso) break;
    hit = p;
  }
  return hit;
}

export function prettyISO(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(Date.UTC(y, m - 1, d)).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
}

const _brentPre = brentSpotHistory.find((p) => p.date === '2026-02-27');
const _brentLast = lastOnOrBefore(brentSpotHistory, ARCHIVE_ISO);
const _hyPre = hyOasHistory.find((p) => p.date === '2026-02-27');
const _hyLast = lastOnOrBefore(hyOasHistory, ARCHIVE_ISO);
const _vixLast = lastOnOrBefore(vixHistory, ARCHIVE_ISO);

export const BRENT = {
  /** Pre-war Brent close (FRED DCOILBRENTEU, Feb 27, 2026). */
  preWar: _brentPre ? _brentPre.value : 71.32,
  preWarAsOf: 'Feb 27, 2026',
  /** Last EIA/FRED Brent spot on or before the archive date. */
  lastArchived: _brentLast ? _brentLast.value : 0,
  /** ISO date of that print (a trading day, not the Sunday archive date). */
  lastArchivedISO: _brentLast ? _brentLast.date : ARCHIVE_ISO,
  lastArchivedAsOf: _brentLast ? prettyISO(_brentLast.date) : 'Apr 26, 2026',
} as const;

/** Percentage change from pre-war Brent to the archive snapshot. */
export const BRENT_CHANGE_PCT = Math.round(
  ((BRENT.lastArchived - BRENT.preWar) / BRENT.preWar) * 100
);

export const HY_SPREAD = {
  /** Pre-war HY OAS (bps), FRED Feb 27 2026 close. */
  preWar: _hyPre ? Math.round(_hyPre.value) : 310,
  preWarAsOf: '2026-02-27',
  /** HY OAS on the last trading day on or before the archive date. */
  lastArchived: _hyLast ? Math.round(_hyLast.value) : 0,
  lastArchivedAsOf: _hyLast ? _hyLast.date : ARCHIVE_ISO, // ISO; render pretty where used
} as const;

export const VIX_ARCHIVE = {
  lastArchived: _vixLast ? _vixLast.value : 0,
  lastArchivedAsOf: _vixLast ? _vixLast.date : ARCHIVE_ISO,
} as const;

export const CONFLICT_DAYS = {
  /**
   * Final conflict-day count rendered in prose + headers.
   * The field notes series ran up to day 58 by the archive date.
   */
  finalArchivedDay: 58,
} as const;

export const FUEL_SHOCK = {
  /** Jet fuel price referenced in the Falcon strategy sim and Spirit case callouts. */
  plan: 2.24,
  shockPeak: 4.60,
  shockClose: 4.32,
} as const;

/**
 * Helper: format a value as a dollar figure with the given decimals.
 * `fmtUSD(71.32)` -> `"$71.32"`, `fmtUSD(100, 0)` -> `"$100"`.
 */
export function fmtUSD(value: number, decimals = 2): string {
  return `$${value.toFixed(decimals)}`;
}
