"use client";

import { Check, Mic, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { Alert, Badge, Button, ConfirmDialog, EmptyState, LinkButton, LoadingState, PageHeader, Panel, PanelTitle, ProgressBar, TextArea, TextField, cn } from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Job, type JobDetail, type Role, type SkillMatch } from "@/lib/api";

const MIN_DESCRIPTION = 100;
const MAX_DESCRIPTION = 20_000;

function NewJobForm() {
  const { t, formatNumber } = useI18n();
  const router = useRouter();
  const [mode, setMode] = useState<"role" | "paste">("role");
  const [roles, setRoles] = useState<Role[]>([]);
  const [roleKey, setRoleKey] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api.listRoles().then(setRoles).catch(() => setError(t("common.errorGeneric")));
  }, [t]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    if (mode === "role" && !roleKey) return setError(t("targets.predefined"));
    if (mode === "paste" && description.trim().length < MIN_DESCRIPTION) return setError(t("targets.descriptionHint"));
    setSaving(true);
    try {
      const job = mode === "role" ? await api.createJobFromRole(roleKey) : await api.createJobFromText(title, description);
      router.push(`/jobs/${job.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      setSaving(false);
    }
  }

  const tab = (active: boolean) => cn("rounded-md px-3 py-1.5 text-xs font-semibold transition-colors", active ? "bg-primary text-primary-foreground" : "text-muted-foreground hover:text-foreground");
  return (
    <Panel>
      <div role="tablist" aria-label={t("targets.title")} className="inline-flex gap-1 rounded-lg border border-border bg-muted/40 p-1">
        <button type="button" role="tab" aria-selected={mode === "role"} className={tab(mode === "role")} onClick={() => setMode("role")}>
          {t("targets.predefined")}
        </button>
        <button type="button" role="tab" aria-selected={mode === "paste"} className={tab(mode === "paste")} onClick={() => setMode("paste")}>
          {t("targets.paste")}
        </button>
      </div>
      <form onSubmit={onSubmit} noValidate className="mt-5 flex flex-col gap-4">
        {mode === "role" ? (
          <fieldset className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <legend className="sr-only">{t("targets.predefined")}</legend>
            {roles.map((role) => (
              <label key={role.key} className={cn("flex cursor-pointer gap-3 rounded-lg border p-4 transition-colors", roleKey === role.key ? "border-primary bg-primary-soft" : "border-border hover:bg-accent/60")}>
                <input type="radio" name="role" value={role.key} checked={roleKey === role.key} onChange={() => setRoleKey(role.key)} className="mt-1 size-4" />
                <span>
                  <span className="block text-sm font-semibold">{role.title}</span>
                  <span className="mt-1 block text-xs text-muted-foreground">{role.summary}</span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : (
          <>
            <TextField label={t("targets.jobTitle")} maxLength={200} value={title} onChange={(e) => setTitle(e.target.value)} />
            <TextArea
              label={t("targets.description")}
              rows={12}
              maxLength={MAX_DESCRIPTION}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              dir="auto"
              hint={`${formatNumber(description.length)} / ${formatNumber(MAX_DESCRIPTION)} · ${t("targets.descriptionHint")}`}
            />
          </>
        )}
        {error && <Alert>{error}</Alert>}
        <div>
          <Button type="submit" loading={saving}>
            {mode === "role" ? t("targets.useRole") : saving ? t("targets.analysing") : t("targets.analyse")}
          </Button>
        </div>
      </form>
    </Panel>
  );
}

export function JobsPage() {
  const { t, formatDate } = useI18n();
  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.listJobs().then(setJobs).catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [t]);
  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("targets.eyebrow")} title={t("targets.title")} description={t("targets.subtitle")} />
      <NewJobForm />
      <section>
        <h2 className="mb-3 border-s-4 border-info ps-3 text-base font-semibold">{t("targets.yourTargets")}</h2>
        {error && <Alert>{error}</Alert>}
        {!jobs && !error && <LoadingState label={t("common.loading")} />}
        {jobs && jobs.length === 0 && <EmptyState title={t("targets.none")} />}
        {jobs && jobs.length > 0 && (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {jobs.map((job) => (
              <li key={job.id}>
                <Link href={`/jobs/${job.id}`} className="block h-full rounded-lg border border-border bg-card p-4 shadow-sm transition-colors hover:border-primary">
                  <span className="block font-semibold">{job.title}</span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    {job.analysis.required_skills.slice(0, 4).join(" · ")} · {formatDate(job.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function SkillGroup({ title, matches, hasCv }: { title: string; matches: SkillMatch[]; hasCv: boolean }) {
  const { t } = useI18n();
  if (!matches.length) return null;
  return (
    <div>
      <p className="text-xs font-semibold">{title}</p>
      <ul className="mt-2 flex flex-wrap gap-1.5">
        {matches.map((m) => (
          <li key={m.skill}>
            <Badge mono={false} tone={!hasCv ? "neutral" : m.found_in_cv ? "success" : "warning"}>
              {hasCv && (m.found_in_cv ? <Check size={11} aria-label={t("targets.inCv")} /> : <X size={11} aria-label={t("targets.notInCv")} />)}
              {m.skill}
            </Badge>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function JobDetailView() {
  const { t, tx } = useI18n();
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [job, setJob] = useState<JobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [deleting, setDeleting] = useState(false);

  useEffect(() => {
    api.getJob(params.id).then(setJob).catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [params.id, t]);

  async function remove() {
    setDeleting(true);
    try {
      await api.deleteJob(params.id);
      router.push("/jobs");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      setDeleting(false);
    }
  }

  if (error) return <Alert>{error}</Alert>;
  if (!job) return <LoadingState label={t("common.loading")} />;
  const c = job.comparison;
  const by = (level: SkillMatch["importance"]) => c.matches.filter((m) => m.importance === level);
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("targets.eyebrow")}
        title={job.title}
        actions={
          <>
            <LinkButton href={`/interviews/new?job=${job.id}`}>
              <Mic size={15} aria-hidden /> {t("targets.practise")}
            </LinkButton>
            <Button variant="outline" className="text-destructive" onClick={() => setConfirm(true)}>
              <Trash2 size={15} aria-hidden /> {t("targets.delete")}
            </Button>
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Panel>
          {c.has_cv ? (
            <>
              <p className="text-sm font-semibold">{t("targets.requiredFound", { found: c.required_found, total: c.required_total })}</p>
              <ProgressBar className="mt-2" value={c.required_found} max={Math.max(1, c.required_total)} label={t("targets.required")} tone="success" />
            </>
          ) : (
            <Alert tone="info">
              {t("targets.noCvCompare")} <Link href="/cv" className="font-semibold text-info underline">{t("nav.profile")}</Link>
            </Alert>
          )}
          <div className="mt-5 space-y-4">
            <SkillGroup title={t("targets.required")} matches={by("required")} hasCv={c.has_cv} />
            <SkillGroup title={t("targets.preferred")} matches={by("preferred")} hasCv={c.has_cv} />
            <SkillGroup title={t("targets.mentioned")} matches={by("mentioned")} hasCv={c.has_cv} />
          </div>
        </Panel>
        <div className="flex flex-col gap-6">
          <Panel>
            <PanelTitle>{t("targets.seniority")}</PanelTitle>
            <p className="text-sm">{job.analysis.seniority ? tx(`options.seniority.${job.analysis.seniority}`) : "—"}</p>
            {job.analysis.seniority_evidence && <p className="mt-1 text-xs text-muted-foreground">{job.analysis.seniority_evidence}</p>}
          </Panel>
          <Panel>
            <PanelTitle>{t("targets.competencies")}</PanelTitle>
            <ul className="flex flex-wrap gap-1.5">
              {job.analysis.competencies.map((k) => (
                <li key={k}>
                  <Badge mono={false}>{tx(`competencies.${k}`, undefined, k)}</Badge>
                </li>
              ))}
            </ul>
          </Panel>
          {job.analysis.responsibilities.length > 0 && (
            <Panel>
              <PanelTitle>{t("targets.responsibilities")}</PanelTitle>
              <ul className="list-disc space-y-1 ps-5 text-sm">{job.analysis.responsibilities.map((r) => <li key={r} dir="auto">{r}</li>)}</ul>
            </Panel>
          )}
        </div>
      </div>
      <ConfirmDialog open={confirm} title={t("targets.delete")} message={job.title} confirmLabel={t("common.delete")} cancelLabel={t("common.cancel")} destructive loading={deleting} onConfirm={remove} onCancel={() => setConfirm(false)} />
    </div>
  );
}
