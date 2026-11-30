"use client";

import { ExternalLink, Mic, Trash2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert, Badge, Button, ConfirmDialog, EmptyState, ExternalButton, LinkButton, LoadingState, PageHeader, Panel, SelectField, TextArea, cn, useToast } from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Application, type ApplicationStatus } from "@/lib/api";

const STATUSES: ApplicationStatus[] = ["saved", "applied", "interviewing", "offer", "rejected", "archived", "recommended"];

function ApplicationCard({ app, onChange, onRemove }: { app: Application; onChange: (a: Application) => void; onRemove: (id: string) => void }) {
  const { t, tx, formatDate, formatRelative } = useI18n();
  const { notify } = useToast();
  const router = useRouter();
  const [notes, setNotes] = useState(app.notes ?? "");
  const [saving, setSaving] = useState(false);
  const [preparing, setPreparing] = useState(false);
  const [confirm, setConfirm] = useState(false);

  async function update(body: { status?: ApplicationStatus; notes?: string }) {
    setSaving(true);
    try {
      onChange(await api.updateApplication(app.id, body));
      notify(t("common.saved"));
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    } finally {
      setSaving(false);
    }
  }

  async function prepare() {
    setPreparing(true);
    try {
      const { job_id } = await api.prepareApplication(app.id);
      router.push(`/interviews/new?job=${job_id}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
      setPreparing(false);
    }
  }

  const s = app.snapshot;
  return (
    <li className="rounded-lg border border-border bg-card p-5 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-semibold">{s.title}</h2>
          <p className="text-sm text-muted-foreground">
            {s.company} · {s.location || tx(`options.remote.${s.remote_type}`, undefined, s.remote_type)}
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            {t("opportunities.source", { name: s.source_name })} · {t("applications.updated", { when: formatRelative(app.status_changed_at) })}
            {app.applied_at && ` · ${t("applications.appliedOn", { date: formatDate(app.applied_at) })}`}
          </p>
        </div>
        <div className="flex items-center gap-2">
          {app.match && <Badge tone="info">{t("applications.matchAtSave", { score: app.match.score })}</Badge>}
          <SelectField
            label={<span className="sr-only">{t("applications.status")}</span>}
            value={app.status}
            disabled={saving}
            onChange={(e) => update({ status: e.target.value as ApplicationStatus })}
            options={STATUSES.map((st) => ({ value: st, label: tx(`applications.statuses.${st}`) }))}
            className="w-44"
          />
        </div>
      </div>
      {app.match && app.match.missing_skills.length > 0 && (
        <p className="mt-3 text-xs">
          <span className="font-semibold">{t("opportunities.missing")}:</span> {app.match.missing_skills.join(", ")}
        </p>
      )}
      <details className="mt-3">
        <summary className="cursor-pointer text-xs font-semibold text-info">{t("applications.notes")}</summary>
        <TextArea className="mt-2" label={<span className="sr-only">{t("applications.notes")}</span>} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder={t("applications.notesPlaceholder")} rows={3} maxLength={5000} />
        <Button size="sm" variant="outline" className="mt-2" onClick={() => update({ notes })} loading={saving}>
          {t("applications.saveNotes")}
        </Button>
      </details>
      <div className="mt-4 flex flex-wrap gap-2 border-t border-border pt-4">
        <Button size="sm" onClick={prepare} loading={preparing}>
          <Mic size={14} aria-hidden /> {preparing ? t("applications.preparing") : t("applications.prepare")}
        </Button>
        <ExternalButton href={s.apply_url || s.url}>
          {t("applications.openPosting")} <ExternalLink size={13} aria-hidden />
        </ExternalButton>
        <Button size="sm" variant="ghost" className="text-destructive" onClick={() => setConfirm(true)}>
          <Trash2 size={14} aria-hidden /> {t("applications.remove")}
        </Button>
      </div>
      <ConfirmDialog
        open={confirm}
        title={t("applications.remove")}
        message={`${s.title} · ${s.company}`}
        confirmLabel={t("applications.remove")}
        cancelLabel={t("common.cancel")}
        destructive
        onCancel={() => setConfirm(false)}
        onConfirm={async () => {
          try {
            await api.deleteApplication(app.id);
            onRemove(app.id);
          } catch (e) {
            notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
          }
          setConfirm(false);
        }}
      />
    </li>
  );
}

export function Applications() {
  const { t, tx } = useI18n();
  const [items, setItems] = useState<Application[] | null>(null);
  const [filter, setFilter] = useState<ApplicationStatus | "all">("all");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listApplications()
      .then((r) => setItems(r.items))
      .catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [t]);

  const counts = (items ?? []).reduce<Record<string, number>>((acc, a) => ({ ...acc, [a.status]: (acc[a.status] ?? 0) + 1 }), {});
  const shown = (items ?? []).filter((a) => filter === "all" || a.status === filter);

  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("applications.eyebrow")} title={t("applications.title")} description={t("applications.subtitle")} actions={<LinkButton href="/opportunities" variant="outline">{t("applications.findJobs")}</LinkButton>} />
      {error && <Alert>{error}</Alert>}
      {items === null ? (
        <LoadingState label={t("common.loading")} />
      ) : items.length === 0 ? (
        <EmptyState title={t("applications.empty")} action={<LinkButton href="/opportunities">{t("applications.findJobs")}</LinkButton>} />
      ) : (
        <>
          <div role="tablist" aria-label={t("applications.status")} className="flex flex-wrap gap-1.5">
            {(["all", ...STATUSES] as const).map((st) =>
              st === "all" || counts[st] ? (
                <button
                  key={st}
                  role="tab"
                  aria-selected={filter === st}
                  onClick={() => setFilter(st)}
                  className={cn(
                    "rounded-md border px-3 py-1.5 text-xs font-semibold transition-colors",
                    filter === st ? "border-primary bg-primary-soft text-primary" : "border-border bg-card hover:bg-accent",
                  )}
                >
                  {st === "all" ? t("applications.all") : tx(`applications.statuses.${st}`)}{" "}
                  <span className="font-mono">{st === "all" ? items.length : counts[st]}</span>
                </button>
              ) : null,
            )}
          </div>
          <Panel className="border-none bg-transparent p-0 shadow-none">
            <ul className="grid gap-4 lg:grid-cols-2">
              {shown.map((app) => (
                <ApplicationCard
                  key={app.id}
                  app={app}
                  onChange={(next) => setItems((all) => (all ?? []).map((a) => (a.id === next.id ? next : a)))}
                  onRemove={(id) => setItems((all) => (all ?? []).filter((a) => a.id !== id))}
                />
              ))}
            </ul>
          </Panel>
        </>
      )}
    </div>
  );
}
