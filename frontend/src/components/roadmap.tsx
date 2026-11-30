"use client";

import { BookOpen, CheckCircle2, Circle, CircleDot, Dumbbell, Gauge, Hammer, Map as MapIcon, Mic, RefreshCw, RotateCcw, Sparkles } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { TrendChart } from "@/components/trend-chart";
import {
  Alert,
  Badge,
  Button,
  Dialog,
  LoadingState,
  PageHeader,
  Panel,
  PanelTitle,
  ProgressBar,
  ScoreBar,
  SelectField,
  TextField,
  cn,
  useToast,
} from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Milestone, type Role, type Roadmap } from "@/lib/api";

const KIND_ICON = { learn: BookOpen, practice: Dumbbell, project: Hammer, interview: Mic, reassess: RotateCcw };

function GenerateForm({ roles, onGenerated, compact = false }: { roles: Role[]; onGenerated: (r: Roadmap) => void; compact?: boolean }) {
  const { t } = useI18n();
  const [title, setTitle] = useState("");
  const [roleKey, setRoleKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onGenerated(await api.generateRoadmap({ target_role: title.trim() || undefined, role_key: roleKey || undefined }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form onSubmit={submit} className={cn("grid gap-3", compact ? "sm:grid-cols-[1fr_1fr_auto] sm:items-end" : "")}>
      <TextField label={t("roadmap.targetRole")} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Data Scientist" />
      <SelectField label={t("roadmap.predefinedRole")} value={roleKey} onChange={(e) => setRoleKey(e.target.value)} options={[{ value: "", label: "—" }, ...roles.map((r) => ({ value: r.key, label: r.title }))]} />
      {error && <Alert className="sm:col-span-3">{error}</Alert>}
      <Button type="submit" loading={busy}>
        <Sparkles size={15} aria-hidden /> {busy ? t("roadmap.generating") : t("roadmap.generate")}
      </Button>
    </form>
  );
}

function MilestoneItem({ m, onStatus, busy }: { m: Milestone; onStatus: (status: Milestone["status"]) => void; busy: boolean }) {
  const { t, tx } = useI18n();
  const Icon = KIND_ICON[m.kind];
  const done = m.status === "done";
  return (
    <li className={cn("relative rounded-lg border bg-card p-4 shadow-sm", done ? "border-success/30" : "border-border")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex min-w-0 items-start gap-3">
          <span className={cn("mt-0.5 grid size-8 shrink-0 place-items-center rounded-md", done ? "bg-success-soft text-success" : "bg-primary-soft text-primary")}>
            {done ? <CheckCircle2 size={16} aria-hidden /> : <Icon size={16} aria-hidden />}
          </span>
          <div className="min-w-0">
            <p className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-[10px] font-bold text-muted-foreground">{m.position / 10}</span>
              <span className={cn("font-semibold", done && "text-muted-foreground line-through")}>{m.title}</span>
              <Badge>{tx(`roadmap.kinds.${m.kind}`)}</Badge>
              {m.effort_hours ? <span className="text-xs text-muted-foreground">{t("roadmap.effort", { hours: m.effort_hours })}</span> : null}
            </p>
            <p className="mt-1 text-sm text-muted-foreground">{m.description}</p>
            {m.depends_on.length > 0 && <p className="mt-1 text-xs text-muted-foreground">{t("roadmap.dependsOn", { list: m.depends_on.map((d) => d / 10).join(", ") })}</p>}
          </div>
        </div>
        <SelectField
          label={<span className="sr-only">{m.title}</span>}
          value={m.status}
          disabled={busy}
          onChange={(e) => onStatus(e.target.value as Milestone["status"])}
          options={(["todo", "in_progress", "done", "skipped"] as const).map((s) => ({ value: s, label: tx(`roadmap.statuses.${s}`) }))}
          className="w-36"
        />
      </div>
      {(m.resources.length > 0 || m.exercises.length > 0) && (
        <details className="mt-3 ps-11">
          <summary className="cursor-pointer text-xs font-semibold text-info">
            {t("roadmap.resources")} · {t("roadmap.exercises")}
          </summary>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            {m.resources.length > 0 && (
              <ul className="space-y-1 text-sm">
                {m.resources.map((r) => (
                  <li key={r.url}>
                    <a href={r.url} target="_blank" rel="noopener noreferrer" className="text-info hover:underline">{r.title}</a>
                    <span className="ms-1 text-xs text-muted-foreground">· {r.type}</span>
                  </li>
                ))}
              </ul>
            )}
            {m.exercises.length > 0 && <ul className="list-disc space-y-1 ps-4 text-sm">{m.exercises.map((e) => <li key={e} dir="auto">{e}</li>)}</ul>}
          </div>
        </details>
      )}
    </li>
  );
}

export function RoadmapView() {
  const { t, tx, formatDate } = useI18n();
  const { notify } = useToast();
  const params = useSearchParams();
  const [roadmap, setRoadmap] = useState<Roadmap | null | undefined>(undefined);
  const [roles, setRoles] = useState<Role[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmNew, setConfirmNew] = useState(false);

  useEffect(() => {
    api.getRoadmap().then(setRoadmap).catch((e) => (e instanceof ApiError && e.status === 404 ? setRoadmap(null) : setError(e instanceof ApiError ? e.message : t("common.errorGeneric"))));
    api.listRoles().then(setRoles).catch(() => undefined);
  }, [t]);

  async function setStatus(id: string, status: Milestone["status"]) {
    setBusy(id);
    try {
      setRoadmap(await api.updateMilestone(id, status));
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    } finally {
      setBusy(null);
    }
  }

  async function refresh() {
    setBusy("refresh");
    try {
      setRoadmap(await api.refreshRoadmap());
      notify(t("common.saved"));
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    } finally {
      setBusy(null);
    }
  }

  if (error) return <Alert>{error}</Alert>;
  if (roadmap === undefined) return <LoadingState label={t("common.loading")} />;

  if (roadmap === null || params.get("generate")) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader eyebrow={t("roadmap.eyebrow")} title={t("roadmap.title")} description={t("roadmap.subtitle")} />
        <Panel className="max-w-2xl">
          <PanelTitle icon={<MapIcon size={14} />}>{t("roadmap.generateTitle")}</PanelTitle>
          <GenerateForm roles={roles} onGenerated={(r) => { setRoadmap(r); window.history.replaceState(null, "", "/roadmap"); }} />
        </Panel>
      </div>
    );
  }

  const r = roadmap;
  const ai = r.generated_by !== "rules";
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("roadmap.eyebrow")}
        title={r.goal}
        description={`${r.target_role} · ${ai ? t("roadmap.generatedBy.ai") : t("roadmap.generatedBy.rules")}`}
        actions={
          <>
            <Button variant="outline" onClick={refresh} loading={busy === "refresh"}>
              <RefreshCw size={15} aria-hidden /> {t("roadmap.refresh")}
            </Button>
            <Button variant="ghost" onClick={() => setConfirmNew(true)}>
              {t("roadmap.regenerate")}
            </Button>
          </>
        }
      />
      {r.summary && <p className="max-w-3xl text-sm text-muted-foreground">{r.summary}</p>}

      {r.suggestions.length > 0 && (
        <Panel className="border-info/30 bg-info-soft/40">
          <PanelTitle icon={<Sparkles size={14} />}>{t("roadmap.suggestionsTitle")}</PanelTitle>
          <ul className="space-y-2">
            {r.suggestions.map((s, i) => (
              <li key={i} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>{tx(`roadmap.suggestions.${s.code}`, { skill: s.skill ?? "" })}</span>
                {s.milestone_id ? (
                  <Button size="sm" variant="outline" onClick={() => setStatus(s.milestone_id!, "done")} loading={busy === s.milestone_id}>
                    {t("roadmap.markDone")}
                  </Button>
                ) : (
                  <Button size="sm" variant="outline" onClick={refresh}>
                    {t("roadmap.refresh")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
        <div className="flex min-w-0 flex-col gap-6">
          <Panel>
            <PanelTitle icon={<Gauge size={14} />}>{t("roadmap.readiness")}</PanelTitle>
            <p className="font-mono text-4xl font-semibold tabular-nums">
              {r.readiness.score}
              <span className="text-lg text-muted-foreground">/100</span>
            </p>
            <Badge tone="info" className="mt-1">{tx(`roadmap.levels.${r.readiness.level}`)}</Badge>
            <p className="mt-2 text-xs text-muted-foreground">{t("roadmap.readinessHint")}</p>
            <ul className="mt-4 space-y-3">
              {Object.entries(r.readiness.components).map(([key, value]) =>
                value == null ? null : <li key={key}><ScoreBar score={Math.round(value * 100)} label={tx(`roadmap.components.${key}`, undefined, key)} /></li>,
              )}
            </ul>
          </Panel>
          {r.history.length > 1 && (
            <Panel>
              <TrendChart
                title={t("roadmap.history")}
                description={t("roadmap.readinessHint")}
                data={r.history.map((h, i) => ({ id: String(i), label: formatDate(h.date, { day: "numeric", month: "short" }), detail: r.target_role, value: h.score }))}
                max={100}
                format={(v) => `${Math.round(v)}`}
              />
            </Panel>
          )}
          <Panel>
            <PanelTitle>{t("roadmap.gaps")}</PanelTitle>
            <ul className="space-y-1.5 text-sm">
              {r.gaps.slice(0, 12).map((g) => (
                <li key={g.skill} className="flex items-center justify-between gap-2">
                  <span>{tx(`competencies.${g.skill}`, undefined, g.skill)}</span>
                  <Badge tone={g.importance === "required" ? "warning" : "neutral"} mono={false}>
                    {tx(`roadmap.importance.${g.importance}`)}
                  </Badge>
                </li>
              ))}
            </ul>
          </Panel>
        </div>

        <div className="min-w-0">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h2 className="border-s-4 border-info ps-3 text-base font-semibold">{t("roadmap.milestones")}</h2>
            <span className="text-xs text-muted-foreground">{t("roadmap.progress", { done: r.progress.done, total: r.progress.total })}</span>
          </div>
          <ProgressBar value={r.progress.done} max={Math.max(1, r.progress.total)} label={t("roadmap.milestones")} tone="success" className="mb-4" />
          <ol className="space-y-3">
            {r.milestones.map((m) => (
              <MilestoneItem key={m.id} m={m} busy={busy === m.id} onStatus={(s) => setStatus(m.id, s)} />
            ))}
          </ol>
          <p className="mt-4 flex items-center gap-2 text-xs text-muted-foreground">
            <Circle size={12} aria-hidden /> {tx("roadmap.statuses.todo")} <CircleDot size={12} aria-hidden /> {tx("roadmap.statuses.in_progress")} <CheckCircle2 size={12} aria-hidden /> {tx("roadmap.statuses.done")}
          </p>
        </div>
      </div>

      <Dialog open={confirmNew} onClose={() => setConfirmNew(false)} title={t("roadmap.regenerate")}>
        <p className="mb-4 text-muted-foreground">{t("roadmap.regenerateConfirm")}</p>
        <GenerateForm roles={roles} onGenerated={(next) => { setRoadmap(next); setConfirmNew(false); }} />
      </Dialog>
    </div>
  );
}
