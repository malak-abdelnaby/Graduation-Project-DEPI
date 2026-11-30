"use client";

/** Form controls with labels, hints and errors wired for screen readers. */
import { Plus, X } from "lucide-react";
import { useId, useState, type InputHTMLAttributes, type KeyboardEvent, type ReactNode, type Ref, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";

import { cn } from "@/components/ui/primitives";

const CONTROL =
  "w-full min-w-0 rounded-md border bg-card px-3 py-2 text-sm text-foreground transition-colors placeholder:text-muted-foreground enabled:hover:border-ring focus-visible:border-ring focus-visible:outline-2 focus-visible:outline-offset-0 focus-visible:outline-ring/25 disabled:cursor-not-allowed disabled:bg-muted disabled:text-muted-foreground";

function useDescribedBy(id: string, hint?: ReactNode, error?: string) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  return { hintId, errorId, describedBy: [hintId, errorId].filter(Boolean).join(" ") || undefined };
}

function FieldShell({ id, label, hint, error, hintId, errorId, children, className = "" }: { id: string; label: ReactNode; hint?: ReactNode; error?: string; hintId?: string; errorId?: string; children: ReactNode; className?: string }) {
  return (
    <div className={cn("flex min-w-0 flex-col gap-1.5", className)}>
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </label>
      {children}
      {hint && (
        <p id={hintId} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} className="text-xs text-destructive">
          {error}
        </p>
      )}
    </div>
  );
}

type TextFieldProps = InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; error?: string; hint?: ReactNode };

export function TextField({ label, error, hint, id, className = "", ...rest }: TextFieldProps) {
  const generated = useId();
  const inputId = id ?? generated;
  const { hintId, errorId, describedBy } = useDescribedBy(inputId, hint, error);
  return (
    <FieldShell id={inputId} label={label} hint={hint} error={error} hintId={hintId} errorId={errorId} className={className}>
      <input
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(CONTROL, "h-10", error ? "border-destructive" : "border-input")}
        {...rest}
      />
    </FieldShell>
  );
}

type TextAreaProps = TextareaHTMLAttributes<HTMLTextAreaElement> & { label: ReactNode; error?: string; hint?: ReactNode; ref?: Ref<HTMLTextAreaElement> };

export function TextArea({ label, error, hint, id, className = "", ref, ...rest }: TextAreaProps) {
  const generated = useId();
  const inputId = id ?? generated;
  const { hintId, errorId, describedBy } = useDescribedBy(inputId, hint, error);
  return (
    <FieldShell id={inputId} label={label} hint={hint} error={error} hintId={hintId} errorId={errorId} className={className}>
      <textarea
        ref={ref}
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(CONTROL, "min-h-24 resize-y leading-relaxed", error ? "border-destructive" : "border-input")}
        {...rest}
      />
    </FieldShell>
  );
}

type SelectFieldProps = SelectHTMLAttributes<HTMLSelectElement> & {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  options: { value: string; label: string }[];
};

export function SelectField({ label, hint, error, options, id, className = "", ...rest }: SelectFieldProps) {
  const generated = useId();
  const inputId = id ?? generated;
  const { hintId, errorId, describedBy } = useDescribedBy(inputId, hint, error);
  return (
    <FieldShell id={inputId} label={label} hint={hint} error={error} hintId={hintId} errorId={errorId} className={className}>
      <select id={inputId} aria-describedby={describedBy} className={cn(CONTROL, "h-10 border-input pe-8 shadow-xs")} {...rest}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </FieldShell>
  );
}

export function Checkbox({ label, hint, className = "", ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode; hint?: ReactNode }) {
  const id = useId();
  return (
    <div className={cn("flex items-start gap-2", className)}>
      <input id={id} type="checkbox" className="mt-0.5 size-4" {...rest} />
      <label htmlFor={id} className="text-sm">
        {label}
        {hint && <span className="block text-xs text-muted-foreground">{hint}</span>}
      </label>
    </div>
  );
}

/** A group of large radio "cards" (interview type, mode, difficulty...). */
export function RadioCards<T extends string>({
  legend,
  name,
  value,
  onChange,
  options,
  columns = 2,
}: {
  legend: ReactNode;
  name: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string; help?: string; icon?: ReactNode }[];
  columns?: 2 | 3 | 4;
}) {
  return (
    <fieldset className="min-w-0">
      <legend className="mb-2 text-xs font-medium text-muted-foreground">{legend}</legend>
      <div className={cn("grid gap-2", { 2: "sm:grid-cols-2", 3: "sm:grid-cols-3", 4: "sm:grid-cols-2 lg:grid-cols-4" }[columns])}>
        {options.map((o) => {
          const checked = o.value === value;
          return (
            <label
              key={o.value}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors",
                checked ? "border-primary bg-primary-soft" : "border-border bg-card hover:bg-accent/60",
              )}
            >
              <input type="radio" name={name} value={o.value} checked={checked} onChange={() => onChange(o.value)} className="mt-1 size-4" />
              <span className="min-w-0">
                <span className="flex items-center gap-2 text-sm font-semibold">
                  {o.icon}
                  {o.label}
                </span>
                {o.help && <span className="mt-0.5 block text-xs text-muted-foreground">{o.help}</span>}
              </span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Free-text tags with add/remove (languages, certifications, locations...). */
export function TagInput({
  label,
  values,
  onChange,
  placeholder,
  addLabel,
  removeLabel,
  max = 20,
  suggestions,
}: {
  label: ReactNode;
  values: string[];
  onChange: (values: string[]) => void;
  placeholder?: string;
  addLabel: string;
  removeLabel: (item: string) => string;
  max?: number;
  suggestions?: string[];
}) {
  const id = useId();
  const listId = `${id}-list`;
  const [draft, setDraft] = useState("");
  function add() {
    const value = draft.trim();
    if (!value || values.some((v) => v.toLowerCase() === value.toLowerCase()) || values.length >= max) return;
    onChange([...values, value]);
    setDraft("");
  }
  function onKey(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "Enter") {
      event.preventDefault();
      add();
    }
  }
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="text-xs font-medium text-muted-foreground">
        {label}
      </label>
      {values.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5">
          {values.map((v) => (
            <li key={v} className="inline-flex items-center gap-1 rounded-md border border-border bg-muted px-2 py-1 text-xs">
              <bdi>{v}</bdi>
              <button type="button" aria-label={removeLabel(v)} onClick={() => onChange(values.filter((x) => x !== v))} className="rounded-sm text-muted-foreground hover:text-destructive">
                <X size={12} aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="mt-2 flex gap-2">
        <input
          id={id}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKey}
          placeholder={placeholder}
          list={suggestions ? listId : undefined}
          className={cn(CONTROL, "h-9 border-input")}
        />
        {suggestions && (
          <datalist id={listId}>
            {suggestions.map((s) => (
              <option key={s} value={s} />
            ))}
          </datalist>
        )}
        <button type="button" onClick={add} className="inline-flex h-9 shrink-0 items-center gap-1 rounded-md border border-border bg-card px-3 text-xs font-semibold hover:bg-accent">
          <Plus size={14} aria-hidden />
          {addLabel}
        </button>
      </div>
    </div>
  );
}
