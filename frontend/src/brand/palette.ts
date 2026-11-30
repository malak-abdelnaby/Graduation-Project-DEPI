/**
 * Brand colours for places where CSS variables can't reach (static SVG files, the PNG app
 * icon). They are the SAME values as the design tokens in src/app/globals.css (the
 * MarkeTrax palette) — a unit test fails if the two ever differ. In the app itself the
 * logo uses the CSS variables directly, so it follows the theme automatically.
 */

export const TOKENS = {
  light: {
    primary: "oklch(0.5828 0.1624 40.7667)",
    foreground: "oklch(0.2332 0.0151 166.1795)",
    background: "oklch(0.9745 0.0041 121.5602)",
    card: "oklch(1 0 0)",
  },
  dark: {
    primary: "oklch(0.68 0.16 40.8)",
    foreground: "oklch(0.9423 0.0097 72.6595)",
    background: "oklch(0.2683 0.0279 150.7681)",
    card: "oklch(0.3327 0.0271 146.9867)",
  },
} as const;

export type Theme = keyof typeof TOKENS;
export type TokenName = keyof (typeof TOKENS)["light"];

function parse(value: string): [number, number, number] {
  const m = value.match(/oklch\(\s*([\d.]+)\s+([\d.]+)\s+([\d.]+)\s*\)/);
  if (!m) throw new Error(`not an oklch() colour: ${value}`);
  return [Number(m[1]), Number(m[2]), Number(m[3])];
}

/** OKLCH → linear sRGB (Björn Ottosson's OKLab matrices), clamped to the sRGB gamut. */
function toLinear(value: string): [number, number, number] {
  const [L, C, h] = parse(value);
  const a = C * Math.cos((h * Math.PI) / 180);
  const b = C * Math.sin((h * Math.PI) / 180);
  const l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3;
  const m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3;
  const s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3;
  const rgb: [number, number, number] = [
    4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
  ];
  return rgb.map((v) => Math.min(1, Math.max(0, v))) as [number, number, number];
}

export function toHex(value: string): string {
  return (
    "#" +
    toLinear(value)
      .map((v) => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055))
      .map((v) => Math.round(v * 255).toString(16).padStart(2, "0"))
      .join("")
  );
}

export function hex(theme: Theme, name: TokenName): string {
  return toHex(TOKENS[theme][name]);
}

/** WCAG contrast ratio between two token colours. */
export function contrast(a: string, b: string): number {
  const lum = (v: string) => {
    const [r, g, bl] = toLinear(v);
    return 0.2126 * r + 0.7152 * g + 0.0722 * bl;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}
