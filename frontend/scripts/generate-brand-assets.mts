/**
 * Generate the static logo files from the mark (src/brand/mark.ts) and the design tokens
 * (src/brand/palette.ts, kept identical to globals.css by a unit test).
 *
 *   node scripts/generate-brand-assets.mts
 *
 * Writes:
 *   src/app/icon.svg                     favicon; follows the browser's light/dark scheme
 *   public/brand/intervo-mark.svg        symbol for light backgrounds
 *   public/brand/intervo-mark-dark.svg   symbol for dark backgrounds
 *   public/brand/intervo-mark-mono.svg   symbol in currentColor (monochrome)
 *   public/brand/intervo-logo-light.svg  lockup for light backgrounds
 *   public/brand/intervo-logo-dark.svg   lockup for dark backgrounds
 *   public/brand/intervo-logo-mono.svg   lockup in currentColor
 */
import { writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { MARK_PARTS, MARK_VIEWBOX, markSvg } from "../src/brand/mark.ts";
import { hex } from "../src/brand/palette.ts";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const write = (path: string, svg: string) => {
  writeFileSync(join(root, path), `${svg}\n`, "utf8");
  console.log("wrote", path);
};

const open = (viewBox: string, w: number, h: number) =>
  `<svg xmlns="http://www.w3.org/2000/svg" viewBox="${viewBox}" width="${w}" height="${h}" role="img" aria-label="Intervo"><title>Intervo</title>`;

const mark = (ink: string, accent: string) => `${open(MARK_VIEWBOX, 128, 128)}${markSvg(ink, accent)}</svg>`;

// Lockup: the mark (88 units square), then the wordmark in the UI typeface (system sans fallback).
const lockup = (ink: string, accent: string) =>
  `${open("6 8 340 88", 340, 88)}${markSvg(ink, accent)}` +
  `<text x="114" y="71" font-family="'IBM Plex Sans', 'Segoe UI', Arial, sans-serif" font-weight="700" font-size="62" letter-spacing="-1" fill="${ink}">Intervo</text></svg>`;

const light = { ink: hex("light", "foreground"), accent: hex("light", "primary") };
const dark = { ink: hex("dark", "foreground"), accent: hex("dark", "primary") };

// Favicon: one file whose colours switch with the browser's scheme (tab bars are light or dark).
const faviconPaths = MARK_PARTS.map((p) => {
  const cls = p.tone === "ink" ? "i" : "a";
  const extra = p.round ? ` stroke-width="${p.round}" stroke-linejoin="round"` : ' style="stroke:none"';
  return `<path d="${p.d}" class="${cls}"${p.evenOdd ? ' fill-rule="evenodd"' : ""}${extra}/>`;
}).join("");
write(
  "src/app/icon.svg",
  `${open(MARK_VIEWBOX, 128, 128)}<style>.i{fill:${light.ink};stroke:${light.ink}}.a{fill:${light.accent};stroke:${light.accent}}` +
    `@media (prefers-color-scheme: dark){.i{fill:${dark.ink};stroke:${dark.ink}}.a{fill:${dark.accent};stroke:${dark.accent}}}</style>` +
    `${faviconPaths}</svg>`,
);
write("public/brand/intervo-mark.svg", mark(light.ink, light.accent));
write("public/brand/intervo-mark-dark.svg", mark(dark.ink, dark.accent));
write("public/brand/intervo-mark-mono.svg", mark("currentColor", "currentColor"));
write("public/brand/intervo-logo-light.svg", lockup(light.ink, light.accent));
write("public/brand/intervo-logo-dark.svg", lockup(dark.ink, dark.accent));
write("public/brand/intervo-logo-mono.svg", lockup("currentColor", "currentColor"));
