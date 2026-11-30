/**
 * Core UI primitives in the MarkeTrax design language: buttons, badges, alerts, loading
 * states and progress. Tokens come from globals.css; spacing and radii follow MarkeTrax
 * (0.375rem controls, 0.5rem cards, mono uppercase badges, soft-tinted alerts).
 */
import { CircleAlert, CircleCheck, Info, Loader2, TriangleAlert } from "lucide-react";
import Link from "next/link";
import type { AnchorHTMLAttributes, ButtonHTMLAttributes, ComponentProps, ReactNode } from "react";

export function cn(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(" ");
}

type Variant = "default" | "primary" | "outline" | "secondary" | "ghost" | "destructive" | "danger";
type Size = "default" | "sm" | "icon" | "lg";

const VARIANTS: Record<Variant, string> = {
  default: "bg-primary text-primary-foreground shadow-sm hover:bg-primary/90",
  primary: "bg-primary text-primary-foreground shadow-sm hover:bg-primary/90",
  outline: "border border-border bg-card text-foreground shadow-xs hover:bg-accent hover:text-accent-foreground",
  secondary: "border border-border bg-card text-foreground shadow-xs hover:bg-accent hover:text-accent-foreground",
  ghost: "text-foreground hover:bg-accent hover:text-accent-foreground",
  destructive: "bg-destructive text-destructive-foreground shadow-sm hover:bg-destructive/90",
  danger: "bg-destructive text-destructive-foreground shadow-sm hover:bg-destructive/90",
};
const SIZES: Record<Size, string> = {
  default: "min-h-10 px-4 py-2 text-sm",
  sm: "min-h-8 px-3 py-1 text-xs",
  lg: "min-h-11 px-5 py-2.5 text-sm",
  icon: "size-9",
};

export function buttonClass(variant: Variant = "default", size: Size = "default", className = ""): string {
  return cn(
    "inline-flex shrink-0 items-center justify-center gap-2 rounded-md font-semibold transition-colors",
    "disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0",
    VARIANTS[variant],
    SIZES[size],
    className,
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
};

export function Button({ variant = "default", size = "default", loading = false, disabled, className = "", children, type = "button", ...rest }: ButtonProps) {
  return (
    <button
      {...rest}
      type={type}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={buttonClass(variant, size, className)}
    >
      {loading && <Loader2 aria-hidden size={16} className="animate-spin" />}
      {children}
    </button>
  );
}

export function LinkButton({
  href,
  variant = "default",
  size = "default",
  className = "",
  children,
  ...rest
}: Omit<ComponentProps<typeof Link>, "className"> & { variant?: Variant; size?: Size; className?: string }) {
  return (
    <Link href={href} className={buttonClass(variant, size, className)} {...rest}>
      {children}
    </Link>
  );
}

/** External link styled as a button; always opens safely in a new tab. */
export function ExternalButton({ href, variant = "outline", size = "sm", className = "", children, ...rest }: AnchorHTMLAttributes<HTMLAnchorElement> & { variant?: Variant; size?: Size }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow" className={buttonClass(variant, size, className)} {...rest}>
      {children}
    </a>
  );
}

/** Kept for older screens: a Link styled as a button. */
export function linkButtonClass(variant: "primary" | "secondary" = "primary"): string {
  return buttonClass(variant === "primary" ? "default" : "outline");
}

type Tone = "neutral" | "accent" | "primary" | "success" | "warning" | "info" | "danger" | "destructive";
const BADGE_TONES: Record<Tone, string> = {
  neutral: "border-border bg-muted text-muted-foreground",
  accent: "border-primary/25 bg-primary-soft text-primary",
  primary: "border-primary/25 bg-primary-soft text-primary",
  success: "border-success/30 bg-success-soft text-success",
  warning: "border-warning/30 bg-warning-soft text-warning",
  info: "border-info/30 bg-info-soft text-info",
  danger: "border-destructive/30 bg-destructive/10 text-destructive",
  destructive: "border-destructive/30 bg-destructive/10 text-destructive",
};

export function Badge({ tone = "neutral", children, className = "", mono = true }: { tone?: Tone; children: ReactNode; className?: string; mono?: boolean }) {
  return (
    <span
      className={cn(
        "inline-flex max-w-full items-center gap-1 rounded-sm border px-1.5 py-0.5 text-[11px] font-semibold leading-tight",
        mono && "font-mono uppercase tracking-wide",
        BADGE_TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const ALERT_TONES = {
  danger: { icon: CircleAlert, surface: "border-destructive/25 bg-destructive/5", accent: "text-destructive" },
  warning: { icon: TriangleAlert, surface: "border-warning/30 bg-warning-soft/60", accent: "text-warning" },
  info: { icon: Info, surface: "border-info/25 bg-info-soft/60", accent: "text-info" },
  success: { icon: CircleCheck, surface: "border-success/25 bg-success-soft/60", accent: "text-success" },
};

export function Alert({
  tone = "danger",
  title,
  children,
  actions,
  className = "",
}: {
  tone?: keyof typeof ALERT_TONES;
  title?: ReactNode;
  children?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  const { icon: Icon, surface, accent } = ALERT_TONES[tone];
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={cn("flex min-w-0 items-start gap-3 rounded-lg border px-4 py-3 text-sm leading-6 text-foreground", surface, className)}
    >
      <Icon size={18} aria-hidden className={cn("mt-0.5 shrink-0", accent)} />
      <div className="min-w-0 flex-1 space-y-1 break-words">
        {title && <div className={cn("font-semibold", accent)}>{title}</div>}
        {children && <div className="space-y-1">{children}</div>}
        {actions && <div className="flex flex-wrap items-center gap-2 pt-1">{actions}</div>}
      </div>
    </div>
  );
}

export function Spinner({ label = "Loading", className = "" }: { label?: string; className?: string }) {
  return (
    <div role="status" className={cn("flex items-center gap-3 text-sm text-muted-foreground", className)}>
      <Loader2 aria-hidden className="size-5 animate-spin text-primary" />
      <span>{label}</span>
    </div>
  );
}

export function LoadingState({ label, className = "" }: { label: string; className?: string }) {
  return (
    <div role="status" className={cn("flex flex-col items-center justify-center gap-3 py-16 text-sm text-muted-foreground", className)}>
      <Loader2 aria-hidden className="size-7 animate-spin text-primary" />
      <span>{label}</span>
    </div>
  );
}

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-md bg-muted", className)} />;
}

export function ProgressBar({
  value,
  max = 100,
  label,
  tone = "primary",
  className = "",
  showValue = false,
}: {
  value: number;
  max?: number;
  label: string;
  tone?: "primary" | "success" | "warning" | "info" | "destructive";
  className?: string;
  showValue?: boolean;
}) {
  const percent = Math.max(0, Math.min(100, Math.round((value / Math.max(max, 1)) * 100)));
  const fill = { primary: "bg-primary", success: "bg-success", warning: "bg-warning", info: "bg-info", destructive: "bg-destructive" }[tone];
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <div
        role="progressbar"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={max}
        aria-valuenow={value}
        className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-muted"
      >
        <div className={cn("h-full rounded-full transition-all", fill)} style={{ width: `${percent}%` }} />
      </div>
      {showValue && <span className="w-10 shrink-0 text-end font-mono text-xs tabular-nums text-muted-foreground">{percent}%</span>}
    </div>
  );
}

export function StatusDot({ tone = "neutral", label }: { tone?: "success" | "warning" | "info" | "neutral" | "danger"; label: string }) {
  const color = { success: "bg-success", warning: "bg-warning", info: "bg-info", neutral: "bg-muted-foreground", danger: "bg-destructive" }[tone];
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
      <span aria-hidden className={cn("size-2 rounded-full", color)} />
      {label}
    </span>
  );
}

/** A 0–100 score shown as a mono number with a thin bar (used for rubric and match scores). */
export function ScoreBar({ score, label, tone }: { score: number; label: string; tone?: "primary" | "success" | "warning" | "info" | "destructive" }) {
  const auto = score >= 75 ? "success" : score >= 50 ? "info" : score >= 35 ? "warning" : "destructive";
  return (
    <div className="min-w-0">
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="min-w-0 truncate">{label}</span>
        <span className="font-mono text-sm font-semibold tabular-nums">{score}</span>
      </div>
      <ProgressBar value={score} label={label} tone={tone ?? auto} className="mt-1" />
    </div>
  );
}
