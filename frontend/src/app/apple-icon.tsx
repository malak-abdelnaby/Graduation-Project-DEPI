import { ImageResponse } from "next/og";

import { MARK_PARTS, MARK_VIEWBOX } from "@/brand/mark";
import { hex } from "@/brand/palette";

// The home-screen / app icon, rendered from the mark at build time: the light-theme colours
// on the light-theme card surface (iOS doesn't allow transparency).
export const size = { width: 180, height: 180 };
export const contentType = "image/png";

export default function AppleIcon() {
  const ink = hex("light", "foreground");
  const accent = hex("light", "primary");
  return new ImageResponse(
    (
      <div style={{ width: "100%", height: "100%", display: "flex", alignItems: "center", justifyContent: "center", background: hex("light", "card") }}>
        <svg width={128} height={128} viewBox={MARK_VIEWBOX}>
          {MARK_PARTS.map((p) => {
            const fill = p.tone === "ink" ? ink : accent;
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
      </div>
    ),
    size,
  );
}
