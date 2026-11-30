import { readFileSync } from "node:fs";
import { join } from "node:path";

import { cleanup, render } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { MARK_PARTS, markSvg } from "@/brand/mark";
import { TOKENS, contrast, hex } from "@/brand/palette";
import { Logo, LogoMark } from "@/components/logo";

const css = readFileSync(join(__dirname, "..", "..", "app", "globals.css"), "utf8");

function tokenFromCss(block: ":root" | ".dark", name: string): string {
  const start = css.indexOf(`${block} {`);
  const body = css.slice(start, css.indexOf("}", start));
  const match = body.match(new RegExp(`--${name}:\\s*([^;]+);`));
  if (!match) throw new Error(`--${name} not found in ${block}`);
  return match[1].trim();
}

afterEach(cleanup);

describe("brand palette", () => {
  it("uses exactly the design tokens from globals.css (light and dark)", () => {
    for (const name of ["primary", "foreground", "background", "card"] as const) {
      expect(TOKENS.light[name]).toBe(tokenFromCss(":root", name));
      expect(TOKENS.dark[name]).toBe(tokenFromCss(".dark", name));
    }
  });

  it("keeps the mark readable on every app surface (WCAG 1.4.11, 3:1 for graphics)", () => {
    for (const theme of ["light", "dark"] as const) {
      const t = TOKENS[theme];
      expect(contrast(t.primary, t.background)).toBeGreaterThanOrEqual(3);
      expect(contrast(t.primary, t.card)).toBeGreaterThanOrEqual(3);
      expect(contrast(t.foreground, t.background)).toBeGreaterThanOrEqual(7);
    }
  });

  it("converts tokens to the hex used in static files", () => {
    expect(hex("light", "card")).toBe("#ffffff");
    expect(hex("light", "primary")).toMatch(/^#[0-9a-f]{6}$/);
  });
});

describe("Talk & tie mark", () => {
  it("is drawn in exactly two colours: ink (bubble, collar) and accent (tie)", () => {
    expect(new Set(MARK_PARTS.map((p) => p.tone))).toEqual(new Set(["ink", "accent"]));
    const svg = markSvg("#111111", "#ee5500");
    expect(svg.match(/fill="#[0-9a-f]{6}"/g)?.every((m) => m === 'fill="#111111"' || m === 'fill="#ee5500"')).toBe(true);
  });

  it("keeps the ink readable on every app surface", () => {
    for (const theme of ["light", "dark"] as const) {
      const t = TOKENS[theme];
      expect(contrast(t.foreground, t.card)).toBeGreaterThanOrEqual(7);
    }
  });

  it("renders with theme tokens so it follows light/dark mode", () => {
    const { container } = render(<Logo />);
    const fills = new Set([...container.querySelectorAll("path")].map((p) => p.getAttribute("fill")));
    expect(fills).toEqual(new Set(["var(--foreground)", "var(--primary)"]));
    expect(container.textContent).toBe("Intervo");
  });

  it("has a monochrome variant and is hidden from screen readers unless titled", () => {
    const { container } = render(<LogoMark tone="mono" />);
    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
    expect([...container.querySelectorAll("path")].every((p) => p.getAttribute("fill") === "currentColor")).toBe(true);
    const titled = render(<LogoMark title="Intervo" />).container.querySelector("svg");
    expect(titled?.getAttribute("role")).toBe("img");
    expect(titled?.getAttribute("aria-label")).toBe("Intervo");
  });
});
