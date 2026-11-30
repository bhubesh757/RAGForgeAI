import { useEffect, useRef, useState, type ReactNode } from "react";

import { bandIndex, labelIndices, scaleLinear, yTicks } from "@/features/monitoring/chartScale";

/**
 * Chart colors. Series slots 1 (blue) and 2 (orange) come from the validated reference palette
 * (light and dark steps); failures use the app's reserved danger token. Text and grid reuse
 * the app theme tokens so the chart follows the light/dark toggle.
 */
const CHART_CSS = `
.viz-root {
  --series-1: #257de0;
  --series-2: #f47230;
  --viz-fail: var(--danger);
  --viz-text: var(--muted-foreground);
  --viz-grid: var(--border);
  --viz-surface: var(--surface);
}
@media (prefers-color-scheme: dark) {
  :root:where(:not([data-theme="light"])) .viz-root { --series-1: #338ced; --series-2: #e76624; }
}
:root[data-theme="dark"] .viz-root { --series-1: #338ced; --series-2: #e76624; }
`;

const HEIGHT = 240;
const MARGIN = { top: 12, right: 16, bottom: 28, left: 48 };
const DEFAULT_WIDTH = 600;

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(DEFAULT_WIDTH);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => {
      const w = el.getBoundingClientRect().width;
      if (w > 0) setWidth(w);
    };
    update();
    const observer = new ResizeObserver(update);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return [ref, width] as const;
}

export interface Geometry {
  width: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
  band: number;
  /** Horizontal center of band `i`. */
  x: (i: number) => number;
  /** Vertical pixel for a data value. */
  y: (value: number) => number;
}

export interface LegendItem {
  label: string;
  color: string;
}

export interface TableColumn {
  header: string;
  cells: string[];
}

/** Shared axes, gridlines, hover crosshair + tooltip and data-table fallback for a chart. */
export function ChartFrame({
  title,
  ariaLabel,
  shortLabels,
  yTop,
  formatY,
  legend,
  tooltipTitle,
  tooltipRows,
  tableRowLabels,
  tableColumns,
  children,
}: {
  title: string;
  ariaLabel: string;
  shortLabels: string[];
  yTop: number;
  formatY: (value: number) => string;
  legend: LegendItem[];
  tooltipTitle: (index: number) => string;
  tooltipRows: (index: number) => { label: string; color: string; value: string }[];
  tableRowLabels: string[];
  tableColumns: TableColumn[];
  children: (geometry: Geometry) => ReactNode;
}) {
  const [containerRef, width] = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const count = shortLabels.length;

  const left = MARGIN.left;
  const right = width - MARGIN.right;
  const top = MARGIN.top;
  const bottom = HEIGHT - MARGIN.bottom;
  const band = count > 0 ? (right - left) / count : 0;
  const geometry: Geometry = {
    width,
    left,
    right,
    top,
    bottom,
    band,
    x: (i) => left + band * (i + 0.5),
    y: (v) => scaleLinear(v, [0, yTop], [bottom, top]),
  };
  const maxLabels = Math.max(2, Math.floor((right - left) / 64));

  const onMove = (event: React.PointerEvent<SVGRectElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    const scale = rect.width > 0 ? width / rect.width : 1;
    setActive(bandIndex((event.clientX - rect.left) * scale, left, right - left, count));
  };

  const tooltipLeft = active === null ? 0 : geometry.x(active);
  const flip = tooltipLeft > width / 2;

  return (
    <figure className="viz-root m-0 rounded-lg border border-border bg-surface p-4">
      <style>{CHART_CSS}</style>
      <figcaption className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        <ul className="flex flex-wrap gap-3 text-xs text-muted-foreground" aria-label="Legend">
          {legend.map((item) => (
            <li key={item.label} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className="inline-block size-2.5 rounded-sm"
                style={{ background: item.color }}
              />
              {item.label}
            </li>
          ))}
        </ul>
      </figcaption>
      <div ref={containerRef} className="relative">
        <svg
          role="img"
          aria-label={ariaLabel}
          viewBox={`0 0 ${width} ${HEIGHT}`}
          width="100%"
          height={HEIGHT}
          className="block overflow-visible"
        >
          {yTicks(yTop).map((tick) => (
            <g key={tick}>
              <line
                x1={left}
                x2={right}
                y1={geometry.y(tick)}
                y2={geometry.y(tick)}
                stroke="var(--viz-grid)"
                strokeWidth={1}
              />
              <text
                x={left - 8}
                y={geometry.y(tick)}
                textAnchor="end"
                dominantBaseline="middle"
                fontSize={11}
                fill="var(--viz-text)"
              >
                {formatY(tick)}
              </text>
            </g>
          ))}
          {labelIndices(count, maxLabels).map((i) => (
            <text
              key={i}
              x={geometry.x(i)}
              y={bottom + 18}
              textAnchor="middle"
              fontSize={11}
              fill="var(--viz-text)"
            >
              {shortLabels[i]}
            </text>
          ))}
          {active !== null ? (
            <line
              x1={geometry.x(active)}
              x2={geometry.x(active)}
              y1={top}
              y2={bottom}
              stroke="var(--viz-text)"
              strokeWidth={1}
              strokeDasharray="3 3"
            />
          ) : null}
          {children(geometry)}
          <rect
            data-testid="chart-hit-area"
            x={left}
            y={top}
            width={Math.max(0, right - left)}
            height={bottom - top}
            fill="transparent"
            onPointerMove={onMove}
            onPointerLeave={() => setActive(null)}
          />
        </svg>
        {active !== null && active >= 0 ? (
          <div
            role="presentation"
            className="pointer-events-none absolute z-10 min-w-36 rounded-md border border-border bg-surface px-3 py-2 text-xs shadow-md"
            style={{
              top: 8,
              left: tooltipLeft,
              transform: `translateX(${flip ? "calc(-100% - 12px)" : "12px"})`,
            }}
          >
            <p className="mb-1 font-medium text-foreground">{tooltipTitle(active)}</p>
            {tooltipRows(active).map((row) => (
              <p key={row.label} className="flex items-center justify-between gap-4">
                <span className="flex items-center gap-1.5 text-muted-foreground">
                  <span
                    aria-hidden
                    className="inline-block size-2 rounded-full"
                    style={{ background: row.color }}
                  />
                  {row.label}
                </span>
                <span className="font-medium tabular-nums text-foreground">{row.value}</span>
              </p>
            ))}
          </div>
        ) : null}
      </div>
      <details className="mt-2 text-xs text-muted-foreground">
        <summary className="cursor-pointer">View {title.toLowerCase()} as a table</summary>
        <div className="mt-2 max-h-56 overflow-auto">
          <table className="w-full text-left">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr>
                <th scope="col" className="py-1 pr-3 font-medium">
                  Time
                </th>
                {tableColumns.map((c) => (
                  <th key={c.header} scope="col" className="py-1 pr-3 font-medium">
                    {c.header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tableRowLabels.map((label, i) => (
                <tr key={label + i}>
                  <th scope="row" className="py-0.5 pr-3 font-normal">
                    {label}
                  </th>
                  {tableColumns.map((c) => (
                    <td key={c.header} className="py-0.5 pr-3 tabular-nums">
                      {c.cells[i]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </figure>
  );
}
