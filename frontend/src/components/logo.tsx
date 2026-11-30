/**
 * The Intervo logo, "Talk & tie" (shapes in src/brand/mark.ts).
 *
 * Colours are the design tokens themselves (var(--foreground) for the bubble, collar and
 * wordmark; var(--primary) for the tie), so the logo switches with the light/dark theme like
 * the rest of the UI. Variants:
 *   tone="brand"  ink + orange tie (default; any theme)
 *   tone="mono"   everything in currentColor (monochrome, inherits text colour)
 *   tone="onDark" / "onLight": fixed for a known background regardless of the app theme
 * Use <LogoMark/> for the symbol only.
 */
import { MARK_PARTS, MARK_VIEWBOX } from "@/brand/mark";

type Tone = "brand" | "mono" | "onDark" | "onLight";

const COLOURS: Record<Tone, { ink: string; accent: string }> = {
  brand: { ink: "var(--foreground)", accent: "var(--primary)" },
  mono: { ink: "currentColor", accent: "currentColor" },
  // dark-theme --foreground / --primary
  onDark: { ink: "oklch(0.9423 0.0097 72.6595)", accent: "oklch(0.68 0.16 40.8)" },
  // light-theme --foreground / --primary
  onLight: { ink: "oklch(0.2332 0.0151 166.1795)", accent: "oklch(0.5828 0.1624 40.7667)" },
};

export function LogoMark({ size = 32, tone = "brand", title, className }: { size?: number; tone?: Tone; title?: string; className?: string }) {
  const c = COLOURS[tone];
  return (
    <svg
      viewBox={MARK_VIEWBOX}
      width={size}
      height={size}
      role={title ? "img" : undefined}
      aria-hidden={title ? undefined : true}
      aria-label={title}
      className={className}
    >
      {MARK_PARTS.map((p) => {
        const fill = p.tone === "ink" ? c.ink : c.accent;
        return (
          <path
            key={p.d}
            d={p.d}
            fill={fill}
            fillRule={p.evenOdd ? "evenodd" : undefined}
            stroke={p.round ? fill : undefined}
            strokeWidth={p.round}
            strokeLinejoin={p.round ? "round" : undefined}
          />
        );
      })}
    </svg>
  );
}

/** Mark + "Intervo" wordmark (IBM Plex Sans, the UI typeface). */
export function Logo({ size = 32, tone = "brand", className }: { size?: number; tone?: Tone; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-[0.3em] ${className ?? ""}`} style={{ fontSize: size }} dir="ltr">
      <LogoMark size={size} tone={tone} />
      <span className="font-sans font-bold leading-none tracking-tight" style={{ color: COLOURS[tone].ink, fontSize: "0.66em" }}>
        Intervo
      </span>
    </span>
  );
}
