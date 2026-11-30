/**
 * The Intervo mark, "Talk & tie": a speech bubble framing a shirt collar and tie, i.e. a
 * professional conversation. Two colours only: the bubble and collar are "ink" (the theme's
 * --foreground) and the tie is "accent" (--primary).
 *
 * Plain geometry with no path aliases, so the React component, the build-time app icon and
 * the Node asset script (scripts/generate-brand-assets.mts) all draw the exact same shape.
 */

export const MARK_VIEWBOX = "6 8 88 88";

export type MarkPart = {
  d: string;
  tone: "ink" | "accent";
  /** Stroke width in the fill colour, used to round the corners of sharp shapes. */
  round?: number;
  evenOdd?: boolean;
};

export const MARK_PARTS: readonly MarkPart[] = [
  {
    // speech bubble with its tail (outer outline minus inner outline)
    d:
      "M26 10h48a18 18 0 0 1 18 18v28a18 18 0 0 1-18 18H40L20 92V73.2A18 18 0 0 1 8 56V28a18 18 0 0 1 18-18z" +
      "M27 18a10 10 0 0 0-10 10v28a10 10 0 0 0 10 10h2v8l9-8h36a10 10 0 0 0 10-10V28a10 10 0 0 0-10-10z",
    tone: "ink",
    evenOdd: true,
  },
  { d: "M50 27 33 24l8 17zM50 27l17-3-8 17z", tone: "ink", round: 2 }, // collar
  { d: "M45 28h10l-2.4 7h-5.2z", tone: "accent", round: 1.6 }, // tie knot
  { d: "M47.4 36.5h5.2l4.4 18-7 7-7-7z", tone: "accent", round: 1.6 }, // tie blade
];

/** The mark's shapes as SVG markup, for static files. */
export function markSvg(ink: string, accent: string): string {
  return MARK_PARTS.map((p) => {
    const fill = p.tone === "ink" ? ink : accent;
    const stroke = p.round ? ` stroke="${fill}" stroke-width="${p.round}" stroke-linejoin="round"` : "";
    return `<path d="${p.d}" fill="${fill}"${p.evenOdd ? ' fill-rule="evenodd"' : ""}${stroke}/>`;
  }).join("");
}
