"use client";

/**
 * The Intervo interviewer / companion avatar: a lightweight SVG character.
 *
 * States: idle (slow breathing, blinking), listening (pulsing ring driven by the
 * microphone level), thinking (animated dots), speaking (mouth opens with the speech
 * level from the speaker hook). No WebGL, no external assets, no licences to track; all
 * motion is transform/opacity and stops under prefers-reduced-motion.
 */
import { useI18n } from "@/i18n";
import { cn } from "@/components/ui";

export type AvatarState = "idle" | "listening" | "transcribing" | "thinking" | "speaking" | "paused";

export function Avatar({ state, level = 0, size = 160, label }: { state: AvatarState; level?: number; size?: number; label?: string }) {
  const { t } = useI18n();
  const mouthOpen = state === "speaking" ? 2 + level * 14 : state === "listening" ? 2 : 1.5;
  const ring = state === "listening" ? 1 + level * 0.25 : 1;
  const stateLabel = t(`interview.live.states.${state === "transcribing" ? "transcribing" : state}` as "interview.live.states.idle");
  return (
    <figure className="flex flex-col items-center gap-3" aria-label={label ?? stateLabel}>
      <div className="relative" style={{ width: size, height: size }}>
        {(state === "listening" || state === "speaking") && (
          <span
            aria-hidden
            className={cn("absolute inset-0 rounded-full", state === "listening" ? "bg-info/25" : "bg-primary/20")}
            style={{ animation: "intervo-pulse-ring 1.6s ease-out infinite", transform: `scale(${ring})` }}
          />
        )}
        <svg viewBox="0 0 160 160" width={size} height={size} role="img" aria-hidden className="relative">
          <defs>
            <linearGradient id="iv-face" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="var(--primary-soft)" />
              <stop offset="100%" stopColor="var(--card)" />
            </linearGradient>
          </defs>
          <g style={{ transformOrigin: "80px 80px", animation: state === "idle" ? "intervo-breathe 4s ease-in-out infinite" : undefined }}>
            {/* shoulders */}
            <path d="M28 158c4-30 26-44 52-44s48 14 52 44" fill="var(--secondary)" stroke="var(--border)" strokeWidth="2" />
            <path d="M66 116l14 16 14-16" fill="none" stroke="var(--primary)" strokeWidth="3" strokeLinecap="round" />
            {/* head */}
            <circle cx="80" cy="70" r="44" fill="url(#iv-face)" stroke="var(--border)" strokeWidth="2" />
            {/* hair */}
            <path d="M38 64c2-26 22-40 44-40 20 0 38 12 41 36-10-10-24-15-40-15-17 0-33 6-45 19z" fill="var(--foreground)" opacity="0.85" />
            {/* eyes */}
            <g style={{ transformOrigin: "80px 66px", animation: "intervo-blink 5s infinite" }}>
              <ellipse cx="64" cy="68" rx="4.5" ry={state === "thinking" ? 3 : 5} fill="var(--foreground)" />
              <ellipse cx="96" cy="68" rx="4.5" ry={state === "thinking" ? 3 : 5} fill="var(--foreground)" />
            </g>
            {/* brows: raised while listening */}
            <path d={state === "listening" ? "M56 56q8-5 16 0M88 56q8-5 16 0" : "M56 58q8-3 16 0M88 58q8-3 16 0"} stroke="var(--foreground)" strokeWidth="2.5" fill="none" strokeLinecap="round" />
            {/* mouth */}
            <ellipse cx="80" cy="92" rx={state === "speaking" ? 9 : 10} ry={mouthOpen} fill="var(--primary)" style={{ transition: "ry 90ms linear" }} />
            {/* cheeks */}
            <circle cx="56" cy="84" r="5" fill="var(--primary)" opacity="0.12" />
            <circle cx="104" cy="84" r="5" fill="var(--primary)" opacity="0.12" />
          </g>
          {state === "thinking" && (
            <g aria-hidden>
              {[0, 1, 2].map((i) => (
                <circle key={i} cx={118 + i * 10} cy="28" r="4" fill="var(--info)" style={{ animation: `intervo-dot 1.2s ${i * 0.2}s infinite` }} />
              ))}
            </g>
          )}
        </svg>
      </div>
      <figcaption role="status" className="flex items-center gap-2 font-mono text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
        <span
          aria-hidden
          className={cn(
            "size-2 rounded-full",
            { idle: "bg-muted-foreground", listening: "bg-info", transcribing: "bg-info", thinking: "bg-warning", speaking: "bg-primary", paused: "bg-muted-foreground" }[state],
          )}
        />
        {stateLabel}
      </figcaption>
    </figure>
  );
}

/** A compact microphone level meter (five bars). */
export function LevelMeter({ level, active }: { level: number; active: boolean }) {
  return (
    <span aria-hidden className="inline-flex h-4 items-end gap-0.5">
      {[0.2, 0.4, 0.6, 0.8, 1].map((threshold, i) => (
        <span
          key={i}
          className={cn("w-1 rounded-sm transition-all", active && level >= threshold * 0.8 ? "bg-info" : "bg-muted-foreground/30")}
          style={{ height: `${4 + i * 3}px` }}
        />
      ))}
    </span>
  );
}
