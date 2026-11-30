/** Pure scale/bucket helpers for the hand-written SVG charts. */

/** Round `max` up to a "nice" 1/2/5 x 10^n ceiling (at least `minimum`). */
export function niceCeil(max: number, minimum = 1): number {
  const value = Math.max(max, minimum);
  const base = 10 ** Math.floor(Math.log10(value));
  const fraction = value / base;
  const nice = fraction <= 1 ? 1 : fraction <= 2 ? 2 : fraction <= 5 ? 5 : 10;
  return nice * base;
}

/**
 * Evenly spaced tick values from 0 to `top` inclusive. With no explicit `count`, picks 5, 4 or 2
 * intervals so every tick is a whole number (e.g. 10 → 0,2,4,6,8,10 rather than 0,2.5,…).
 */
export function yTicks(top: number, count?: number): number[] {
  const intervals = count ?? [5, 4, 2].find((n) => Number.isInteger(top / n)) ?? (top >= 1 ? 1 : 4);
  return Array.from({ length: intervals + 1 }, (_, i) => (top * i) / intervals);
}

/** Linear map of `value` from `domain` to `range`. */
export function scaleLinear(
  value: number,
  domain: readonly [number, number],
  range: readonly [number, number],
): number {
  const span = domain[1] - domain[0];
  if (span === 0) return range[0];
  return range[0] + ((value - domain[0]) / span) * (range[1] - range[0]);
}

/** Indices to label on the x axis so at most `maxLabels` appear, always including the first. */
export function labelIndices(count: number, maxLabels: number): number[] {
  if (count <= 0) return [];
  const step = Math.max(1, Math.ceil(count / Math.max(1, maxLabels)));
  const out: number[] = [];
  for (let i = 0; i < count; i += step) out.push(i);
  return out;
}

/** Band index under pointer x for a plot starting at `left` with `width`, clamped; -1 if empty. */
export function bandIndex(x: number, left: number, width: number, count: number): number {
  if (count <= 0 || width <= 0) return -1;
  const index = Math.floor(((x - left) / width) * count);
  return Math.min(count - 1, Math.max(0, index));
}

export interface LinePoint {
  index: number;
  value: number;
}

/** Split a series into runs of consecutive non-null points (null breaks the line). */
export function lineSegments(values: (number | null)[]): LinePoint[][] {
  const segments: LinePoint[][] = [];
  let current: LinePoint[] = [];
  values.forEach((value, index) => {
    if (value === null) {
      if (current.length) segments.push(current);
      current = [];
    } else {
      current.push({ index, value });
    }
  });
  if (current.length) segments.push(current);
  return segments;
}

/** SVG path for a rectangle with only the top corners rounded (radius clamped). */
export function roundedTopRect(x: number, y: number, w: number, h: number, radius: number): string {
  const r = Math.max(0, Math.min(radius, w / 2, h));
  return [
    `M${x},${y + h}`,
    `V${y + r}`,
    `Q${x},${y} ${x + r},${y}`,
    `H${x + w - r}`,
    `Q${x + w},${y} ${x + w},${y + r}`,
    `V${y + h}`,
    "Z",
  ].join(" ");
}
