"use client";

/**
 * Page anatomy from MarkeTrax: mono eyebrow + serif title, sections with an info left rule,
 * white panels, metric strips with mono numbers, dense tables, dashed empty states, and a
 * native <dialog> for confirmations (focus-trapped and Escape-closable by the browser).
 */
import { X } from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

import { Button, cn } from "@/components/ui/primitives";

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow?: ReactNode;
  title: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 border-b border-border pb-5">
      <div className="min-w-0 max-w-3xl">
        {eyebrow && <p className="mb-1 font-mono text-[11px] font-bold uppercase tracking-[0.08em] text-primary">{eyebrow}</p>}
        <h1 className="font-serif text-3xl font-medium leading-tight max-md:text-2xl">{title}</h1>
        {description && <p className="mt-2 text-sm text-muted-foreground">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2 pt-1">{actions}</div>}
    </header>
  );
}

export function Section({ title, description, action, children, className = "", id }: { title: ReactNode; description?: ReactNode; action?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section className={cn("min-w-0", className)} aria-labelledby={id}>
      <header className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={id} className="border-s-4 border-info ps-3 text-base font-semibold">
            {title}
          </h2>
          {description && <p className="mt-1 ps-4 text-xs text-muted-foreground">{description}</p>}
        </div>
        {action}
      </header>
      <div className="mt-4">{children}</div>
    </section>
  );
}

export function Panel({ children, className = "", as: Tag = "section" }: { children: ReactNode; className?: string; as?: "section" | "div" | "article" | "li" }) {
  return <Tag className={cn("min-w-0 rounded-lg border border-border bg-card p-5 shadow-sm", className)}>{children}</Tag>;
}

/** Older screens use <Card>; same as Panel. */
export const Card = Panel;

export function PanelTitle({ children, icon, action }: { children: ReactNode; icon?: ReactNode; action?: ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between gap-2">
      <h3 className="flex min-w-0 items-center gap-2 font-mono text-[11px] font-bold uppercase tracking-wide text-muted-foreground">
        {icon && <span className="text-primary">{icon}</span>}
        <span className="truncate">{children}</span>
      </h3>
      {action}
    </div>
  );
}

export function MetricStrip({ items }: { items: { label: ReactNode; value: ReactNode; detail?: ReactNode; icon?: ReactNode }[] }) {
  return (
    <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      {items.map((item, i) => (
        <div key={i} className="min-w-0 rounded-lg border border-border bg-card p-4 shadow-md">
          <dt className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase tracking-wide text-muted-foreground">
            {item.icon && <span className="text-primary">{item.icon}</span>}
            {item.label}
          </dt>
          <dd className="mt-2 text-xl font-semibold tabular-nums">{item.value}</dd>
          {item.detail && <dd className="mt-1 text-xs text-muted-foreground">{item.detail}</dd>}
        </div>
      ))}
    </dl>
  );
}

export function EmptyState({ title, children, action, icon }: { title: ReactNode; children?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-muted/30 px-6 py-10 text-center">
      {icon && <div className="mb-3 text-primary">{icon}</div>}
      <h2 className="font-serif text-xl font-medium">{title}</h2>
      {children && <div className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-5 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  );
}

export function DataTable({ caption, children, summary }: { caption: string; children: ReactNode; summary?: ReactNode }) {
  return (
    <div className="min-w-0 overflow-hidden rounded-lg border border-border bg-card shadow-sm">
      {summary && <div className="flex min-h-10 flex-wrap items-center gap-3 border-b border-border bg-muted px-3 py-2 text-xs text-muted-foreground">{summary}</div>}
      <div className="max-h-[65vh] overflow-auto">
        <table
          className={cn(
            "w-full border-collapse text-start text-xs",
            "[&_th]:sticky [&_th]:top-0 [&_th]:border-b [&_th]:border-border [&_th]:bg-table-header [&_th]:px-3 [&_th]:py-3 [&_th]:text-start [&_th]:font-semibold",
            "[&_td]:border-b [&_td]:border-border [&_td]:px-3 [&_td]:py-2.5 [&_td]:align-middle",
            "[&_tbody_tr:nth-child(even)]:bg-table-stripe [&_tbody_tr:hover]:bg-primary-soft",
          )}
        >
          <caption className="sr-only">{caption}</caption>
          {children}
        </table>
      </div>
    </div>
  );
}

export function Dialog({
  open,
  onClose,
  title,
  children,
  footer,
  wide = false,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal?.();
    if (!open && dialog.open) dialog.close?.();
  }, [open]);
  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className={cn(
        "m-auto w-[calc(100%-2rem)] rounded-xl border border-border bg-background p-0 text-foreground shadow-md backdrop:bg-foreground/20 backdrop:backdrop-blur-[2px]",
        wide ? "max-w-3xl" : "max-w-lg",
      )}
    >
      {open && (
        <div className="max-h-[85vh] overflow-y-auto p-6">
          <div className="mb-3 flex items-start justify-between gap-4">
            <h2 className="font-serif text-xl font-medium">{title}</h2>
            <button type="button" onClick={onClose} aria-label="Close" className="rounded-md p-1 text-muted-foreground hover:bg-accent">
              <X size={18} aria-hidden />
            </button>
          </div>
          <div className="text-sm">{children}</div>
          {footer && <div className="mt-5 flex flex-wrap justify-end gap-2">{footer}</div>}
        </div>
      )}
    </dialog>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  destructive = false,
  loading = false,
}: {
  open: boolean;
  title: ReactNode;
  message: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  destructive?: boolean;
  loading?: boolean;
}) {
  return (
    <Dialog
      open={open}
      onClose={onCancel}
      title={title}
      footer={
        <>
          <Button variant="outline" onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button variant={destructive ? "destructive" : "default"} onClick={onConfirm} loading={loading}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <p className="text-muted-foreground">{message}</p>
    </Dialog>
  );
}

/** Small "how this was produced" label, used on every value in reports. */
export function LayerLabel({ tone, children, hint }: { tone: "measured" | "nlp" | "ml" | "ai" | "generated" | "template" | "audio"; children: ReactNode; hint?: string }) {
  const styles = {
    measured: "border-info/30 bg-info-soft text-info",
    audio: "border-info/30 bg-info-soft text-info",
    nlp: "border-success/30 bg-success-soft text-success",
    ml: "border-warning/30 bg-warning-soft text-warning",
    ai: "border-primary/30 bg-primary-soft text-primary",
    generated: "border-primary/30 bg-primary-soft text-primary",
    template: "border-border bg-muted text-muted-foreground",
  }[tone];
  return (
    <span title={hint} className={cn("inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wide", styles)}>
      {children}
    </span>
  );
}
