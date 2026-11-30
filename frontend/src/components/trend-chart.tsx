"use client";

/**
 * A single-series line chart in plain SVG (no chart library needed).
 *
 * Following the project's data-viz rules (docs/SCORING_AND_FEEDBACK.md, section 7):
 * - one series, one y-axis (0-100%); the title names the series, so no legend box;
 * - 2px line, 8px markers with a 2px surface-coloured ring, hairline solid gridlines;
 * - text uses text colours, never the series colour;
 * - a tooltip on hover AND keyboard focus (every point is focusable);
 * - the same values are always available in a table ("Show as table").
 */
import { useI18n } from "@/i18n";
import { useEffect, useId, useRef, useState } from "react";

export type TrendDatum = { id: string; label: string; detail: string; value: number };

const HEIGHT = 220;
const PAD = { top: 16, right: 20, bottom: 32, left: 44 };
const TICKS = [0, 0.25, 0.5, 0.75, 1];

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    const element = ref.current;
    if (!element || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(260, entry.contentRect.width)));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);
  return [ref, width];
}

export function TrendChart({
  title,
  description,
  data,
  format = (v: number) => `${Math.round(v * 100)}%`,
  max = 1,
}: {
  title: string;
  description: string;
  data: TrendDatum[];
  format?: (value: number) => string;
  /** 1 for ratios (0–1), 100 for 0–100 scores. */
  max?: number;
}) {
  const { t } = useI18n();
  const [containerRef, width] = useWidth<HTMLElement>();
  const [active, setActive] = useState<number | null>(null);
  const [showTable, setShowTable] = useState(false);
  const titleId = useId();
  const descId = useId();

  const plotW = width - PAD.left - PAD.right;
  const plotH = HEIGHT - PAD.top - PAD.bottom;
  const x = (i: number) => PAD.left + (data.length === 1 ? plotW / 2 : (i * plotW) / (data.length - 1));
  const y = (v: number) => PAD.top + (1 - Math.min(Math.max(v / max, 0), 1)) * plotH;
  const path = data.map((d, i) => `${i === 0 ? "M" : "L"}${x(i).toFixed(1)},${y(d.value).toFixed(1)}`).join(" ");
  const last = data.length - 1;
  // Show at most ~6 x-axis labels so they never collide.
  const labelEvery = Math.max(1, Math.ceil(data.length / Math.max(2, Math.floor(plotW / 90))));

  function nearest(clientX: number, svg: SVGSVGElement) {
    const box = svg.getBoundingClientRect();
    const px = clientX - box.left;
    let best = 0;
    data.forEach((_, i) => {
      if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i;
    });
    setActive(best);
  }

  const tip = active !== null ? data[active] : null;

  return (
    <figure ref={containerRef} className="flex flex-col gap-3">
      <figcaption>
        <h3 id={titleId} className="text-sm font-semibold">
          {title}
        </h3>
        <p id={descId} className="text-sm text-muted-foreground">
          {description}
        </p>
      </figcaption>

      {!showTable && (
        <div className="relative w-full">
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-labelledby={titleId}
            aria-describedby={descId}
            className="block max-w-full overflow-visible"
            onPointerMove={(e) => nearest(e.clientX, e.currentTarget)}
            onPointerLeave={() => setActive(null)}
          >
            {TICKS.map((tick) => (
              <g key={tick}>
                <line x1={PAD.left} x2={width - PAD.right} y1={y(tick * max)} y2={y(tick * max)} stroke="var(--border)" strokeWidth={1} />
                <text x={PAD.left - 8} y={y(tick * max)} dy="0.32em" textAnchor="end" className="fill-muted-foreground text-[11px]">
                  {max === 1 ? `${Math.round(tick * 100)}%` : Math.round(tick * max)}
                </text>
              </g>
            ))}
            {data.map((d, i) =>
              i % labelEvery === 0 || i === last ? (
                <text key={d.id} x={x(i)} y={HEIGHT - 10} textAnchor="middle" className="fill-muted-foreground text-[11px]">
                  {d.label}
                </text>
              ) : null,
            )}
            {active !== null && (
              <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={PAD.top + plotH} stroke="var(--muted-foreground)" strokeWidth={1} />
            )}
            {data.length > 1 && (
              <path d={path} fill="none" stroke="var(--series-1)" strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
            )}
            {data.map((d, i) => (
              <circle
                key={d.id}
                cx={x(i)}
                cy={y(d.value)}
                r={active === i ? 6 : 4}
                fill="var(--series-1)"
                stroke="var(--card)"
                strokeWidth={2}
                tabIndex={0}
                role="graphics-symbol"
                aria-label={`${d.label}, ${d.detail}: ${format(d.value)}`}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                className="outline-none focus-visible:stroke-[var(--ring)]"
              />
            ))}
            {/* Direct label on the most recent point only (selective labelling). */}
            {data.length > 0 && active === null && (
              <text x={x(last)} y={y(data[last].value) - 12} textAnchor="middle" className="fill-foreground text-[12px] font-semibold">
                {format(data[last].value)}
              </text>
            )}
          </svg>
          {tip && active !== null && (
            <div
              role="status"
              className="pointer-events-none absolute z-10 w-max max-w-[220px] -translate-x-1/2 rounded-lg border border-border bg-card px-3 py-2 text-sm shadow-lg"
              style={{ left: Math.min(Math.max(x(active), 110), width - 110), top: Math.max(y(tip.value) - 72, 0) }}
            >
              <div className="flex items-center gap-2">
                <span aria-hidden="true" className="inline-block h-0.5 w-3 rounded bg-series-1" />
                <strong className="tabular-nums">{format(tip.value)}</strong>
              </div>
              <div className="text-muted-foreground">{tip.detail}</div>
              <div className="text-xs text-muted-foreground">{tip.label}</div>
            </div>
          )}
        </div>
      )}

      {showTable && (
        <div className="overflow-x-auto">
          <table className="w-full text-start text-sm">
            <caption className="sr-only">{title}</caption>
            <thead>
              <tr className="border-b border-border text-muted-foreground">
                <th scope="col" className="py-2 pe-4 font-medium">#</th>
                <th scope="col" className="py-2 pe-4 font-medium">{t("nav.interviews")}</th>
                <th scope="col" className="py-2 text-end font-medium">{t("progress.value")}</th>
              </tr>
            </thead>
            <tbody>
              {data.map((d) => (
                <tr key={d.id} className="border-b border-border last:border-0">
                  <td className="py-2 pe-4">{d.label}</td>
                  <td className="py-2 pe-4">{d.detail}</td>
                  <td className="py-2 text-end tabular-nums">{format(d.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div>
        <button
          type="button"
          onClick={() => setShowTable((v) => !v)}
          className="text-xs font-semibold text-primary underline"
          aria-pressed={showTable}
        >
          {showTable ? t("progress.chart") : t("progress.table")}
        </button>
      </div>
    </figure>
  );
}
