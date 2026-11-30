"use client";

import {
  ArrowUpRight,
  BriefcaseBusiness,
  CircleCheck,
  FileText,
  Gauge,
  Lightbulb,
  Map as MapIcon,
  MessagesSquare,
  Mic,
  Sparkles,
  Target,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { RequireAuth } from "@/components/auth";
import { TrendChart } from "@/components/trend-chart";
import {
  Alert,
  Badge,
  EmptyState,
  LinkButton,
  LoadingState,
  MetricStrip,
  PageHeader,
  Panel,
  PanelTitle,
  ProgressBar,
  ScoreBar,
  Section,
} from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Dashboard, type DashboardInsight, type User } from "@/lib/api";

function InsightList({ insights }: { insights: DashboardInsight[] }) {
  const { t, tx } = useI18n();
  if (!insights.length) return <p className="text-sm text-muted-foreground">{t("dashboard.insightsNone")}</p>;
  return (
    <ul className="grid gap-2 md:grid-cols-2">
      {insights.map((insight, i) => {
        const params: Record<string, string | number> = {};
        for (const [k, v] of Object.entries(insight)) {
          if (k === "code" || k === "tone") continue;
          if (Array.isArray(v)) params[k] = v.join(", ");
          else if (typeof v === "string" || typeof v === "number") params[k] = v;
        }
        if (typeof insight.competency === "string") params.competency = tx(`competencies.${insight.competency}`);
        if (typeof insight.dimension === "string") params.dimension = tx(`report.dimensions.${insight.dimension}`);
        if (typeof insight.pace === "string") params.pace = tx(`report.paceValues.${insight.pace}`);
        if (typeof insight.delta === "number") params.delta = Math.abs(insight.delta);
        return (
          <li key={`${insight.code}-${i}`}>
            <Alert tone={insight.tone === "warning" ? "warning" : insight.tone === "success" ? "success" : "info"}>
              {tx(`dashboard.insights.${insight.code}`, params)}
            </Alert>
          </li>
        );
      })}
    </ul>
  );
}

function DashboardView({ user }: { user: User }) {
  const { t, tx, formatDate } = useI18n();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getDashboard()
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
    return () => {
      cancelled = true;
    };
  }, [t]);

  const name = data?.profile.display_name || user.display_name;
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={t("dashboard.eyebrow")}
        title={t("dashboard.welcome", { name })}
        description={t("dashboard.subtitle")}
        actions={
          <>
            <LinkButton href="/interviews/new">
              <Mic size={16} aria-hidden /> {t("dashboard.actions.startInterview")}
            </LinkButton>
            <LinkButton href="/assistant" variant="outline">
              <Sparkles size={16} aria-hidden /> {t("dashboard.actions.askAssistant")}
            </LinkButton>
          </>
        }
      />
      {error && <Alert>{error}</Alert>}
      {!data && !error && <LoadingState label={t("common.loading")} />}
      {data && <DashboardBody data={data} />}
    </div>
  );

  function DashboardBody({ data }: { data: Dashboard }) {
    const latest = data.interviews.recent.find((r) => r.ai_overall !== null || r.rubric_coverage !== null);
    const tracked = Object.values(data.jobs.applications).reduce((a, b) => a + (b ?? 0), 0);
    const trend = data.interviews.ai_trend.length ? data.interviews.ai_trend : data.interviews.coverage_trend;
    const aiTrend = data.interviews.ai_trend.length > 0;
    return (
      <>
        <Section title={t("dashboard.insightsTitle")} id="insights">
          <InsightList insights={data.insights} />
        </Section>

        <MetricStrip
          items={[
            {
              label: t("dashboard.readiness"),
              icon: <Gauge size={13} />,
              value: data.readiness ? t("common.outOf100", { value: data.readiness.score }) : "—",
              detail: data.readiness ? tx(`roadmap.levels.${data.readiness.level}`) : t("dashboard.readinessNone"),
            },
            {
              label: t("dashboard.completeness"),
              icon: <FileText size={13} />,
              value: t("common.percent", { value: data.profile.completeness }),
              detail: data.profile.has_cv ? undefined : t("dashboard.noCv"),
            },
            {
              label: t("dashboard.completed"),
              icon: <MessagesSquare size={13} />,
              value: data.interviews.counts.completed ?? 0,
              detail:
                latest?.ai_overall != null
                  ? `${t("report.overall")}: ${latest.ai_overall}/100`
                  : latest?.rubric_coverage != null
                    ? `${t("report.keyPoints")}: ${Math.round(latest.rubric_coverage * 100)}%`
                    : undefined,
            },
            {
              label: t("dashboard.applicationsTitle"),
              icon: <BriefcaseBusiness size={13} />,
              value: tracked,
              detail: data.jobs.total_matches ? t("dashboard.totalMatches", { count: data.jobs.total_matches }) : undefined,
            },
          ]}
        />

        <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div className="flex min-w-0 flex-col gap-6">
            <Panel>
              <PanelTitle icon={<Target size={14} />} action={<Link href="/cv" className="text-xs font-semibold text-info hover:underline">{t("common.edit")}</Link>}>
                {t("dashboard.profileTitle")}
              </PanelTitle>
              {data.profile.has_cv ? (
                <div className="grid gap-4 sm:grid-cols-2">
                  <dl className="space-y-3 text-sm">
                    <div>
                      <dt className="text-xs text-muted-foreground">{t("dashboard.targetRole")}</dt>
                      <dd className="font-semibold">{data.profile.target_roles[0] ?? data.readiness?.target_role ?? "—"}</dd>
                    </div>
                    <div>
                      <dt className="text-xs text-muted-foreground">{t("dashboard.experience")}</dt>
                      <dd>
                        {data.profile.years_experience != null ? t("dashboard.years", { count: data.profile.years_experience }) : "—"}
                        {data.profile.seniority && <Badge className="ms-2">{tx(`options.seniority.${data.profile.seniority}`)}</Badge>}
                      </dd>
                    </div>
                    {data.profile.education.length > 0 && (
                      <div>
                        <dt className="text-xs text-muted-foreground">{t("profile.fields.education")}</dt>
                        <dd>{data.profile.education.join(" · ")}</dd>
                      </div>
                    )}
                  </dl>
                  <div>
                    <p className="text-xs text-muted-foreground">
                      {t("dashboard.skills")} ({data.profile.skills_total})
                    </p>
                    <ul className="mt-2 flex flex-wrap gap-1.5">
                      {data.profile.skills.map((s) => (
                        <li key={s}>
                          <Badge mono={false}>{s}</Badge>
                        </li>
                      ))}
                    </ul>
                    <ProgressBar className="mt-4" value={data.profile.completeness} label={t("dashboard.completeness")} showValue />
                  </div>
                </div>
              ) : (
                <EmptyState title={t("dashboard.noCv")} action={<LinkButton href="/cv">{t("dashboard.actions.uploadCv")}</LinkButton>} />
              )}
            </Panel>

            <Panel>
              <PanelTitle icon={<MessagesSquare size={14} />} action={<Link href="/progress" className="text-xs font-semibold text-info hover:underline">{t("common.viewAll")}</Link>}>
                {t("dashboard.interviewsTitle")}
              </PanelTitle>
              {data.interviews.pending_reports > 0 && (
                <p className="mb-3 text-xs text-muted-foreground">{t("dashboard.pendingReports", { count: data.interviews.pending_reports })}</p>
              )}
              {trend.length > 0 ? (
                <TrendChart
                  title={aiTrend ? t("progress.aiTrend") : t("progress.coverageTrend")}
                  description={aiTrend ? t("report.aiScoresHint") : t("report.layerHints.measured")}
                  data={trend.map((p, i) => ({ id: `${p.interview_id}-${i}`, label: formatDate(p.date, { day: "numeric", month: "short" }), detail: p.job_title, value: p.value }))}
                  max={aiTrend ? 100 : 1}
                  format={aiTrend ? (v) => `${Math.round(v)}` : undefined}
                />
              ) : (
                <EmptyState title={t("dashboard.noInterviews")} action={<LinkButton href="/interviews/new">{t("dashboard.actions.startInterview")}</LinkButton>} />
              )}
              {data.interviews.ai_dimensions.length > 0 && (
                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  {data.interviews.ai_dimensions.slice(0, 6).map((d) => (
                    <ScoreBar key={d.key} score={d.score} label={tx(`report.dimensions.${d.key}`)} />
                  ))}
                </div>
              )}
              {data.interviews.ai_dimensions.length === 0 && data.interviews.competencies.length > 0 && (
                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  {data.interviews.competencies.slice(0, 6).map((c) => (
                    <ScoreBar key={c.key} score={Math.round(c.average * 100)} label={tx(`competencies.${c.key}`, undefined, c.label)} />
                  ))}
                </div>
              )}
              {data.interviews.recent.length > 0 && (
                <ul className="mt-5 divide-y divide-border rounded-md border border-border">
                  {data.interviews.recent.slice(0, 4).map((r) => (
                    <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2.5 text-sm">
                      <span className="min-w-0">
                        <span className="font-medium">{r.job_title}</span>
                        <span className="ms-2 text-xs text-muted-foreground">
                          {tx(`interview.type.${r.interview_type}`)} · {tx(`interview.mode.${r.mode}`)} · {formatDate(r.created_at)}
                        </span>
                      </span>
                      <span className="flex items-center gap-2">
                        {r.ai_overall != null && <Badge tone="primary">{r.ai_overall}/100</Badge>}
                        <Badge tone={r.status === "completed" ? "success" : r.status === "in_progress" ? "info" : "neutral"}>{tx(`interview.status.${r.status}`)}</Badge>
                        <Link
                          href={r.has_report ? `/interviews/${r.id}/report` : `/interviews/${r.id}`}
                          className="inline-flex items-center gap-1 text-xs font-semibold text-info hover:underline"
                        >
                          {t("common.open")} <ArrowUpRight size={12} aria-hidden className="rtl:-scale-x-100" />
                        </Link>
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          </div>

          <div className="flex min-w-0 flex-col gap-6">
            <Panel>
              <PanelTitle icon={<Gauge size={14} />}>{t("dashboard.readiness")}</PanelTitle>
              {data.readiness ? (
                <div>
                  <p className="text-xs text-muted-foreground">{data.readiness.target_role}</p>
                  <p className="mt-1 font-mono text-3xl font-semibold tabular-nums">
                    {data.readiness.score}
                    <span className="text-base text-muted-foreground">/100</span>
                  </p>
                  <Badge tone="info" className="mt-1">{tx(`roadmap.levels.${data.readiness.level}`)}</Badge>
                  {data.roadmap && data.roadmap.gaps.length > 0 && (
                    <div className="mt-4">
                      <p className="text-xs text-muted-foreground">{t("dashboard.gaps")}</p>
                      <ul className="mt-1.5 flex flex-wrap gap-1.5">
                        {data.roadmap.gaps.map((g) => (
                          <li key={g}>
                            <Badge tone="warning" mono={false}>{tx(`competencies.${g}`, undefined, g)}</Badge>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              ) : (
                <EmptyState title={t("dashboard.readinessNone")} action={<LinkButton href="/roadmap">{t("dashboard.actions.createRoadmap")}</LinkButton>} />
              )}
            </Panel>

            <Panel>
              <PanelTitle icon={<MapIcon size={14} />} action={<Link href="/roadmap" className="text-xs font-semibold text-info hover:underline">{t("common.open")}</Link>}>
                {t("dashboard.roadmapTitle")}
              </PanelTitle>
              {data.roadmap ? (
                <>
                  <ProgressBar value={data.roadmap.progress.done} max={Math.max(1, data.roadmap.progress.total)} label={t("roadmap.milestones")} tone="success" showValue />
                  <p className="mt-3 text-xs text-muted-foreground">{t("dashboard.nextMilestones")}</p>
                  <ul className="mt-2 space-y-2">
                    {data.roadmap.next.map((m) => (
                      <li key={m.id} className="flex items-start gap-2 text-sm">
                        <CircleCheck size={15} aria-hidden className="mt-0.5 shrink-0 text-muted-foreground" />
                        <span className="min-w-0">
                          {m.title} <Badge className="ms-1">{tx(`roadmap.kinds.${m.kind}`)}</Badge>
                        </span>
                      </li>
                    ))}
                  </ul>
                </>
              ) : (
                <p className="text-sm text-muted-foreground">{t("dashboard.noRoadmap")}</p>
              )}
            </Panel>

            <Panel>
              <PanelTitle icon={<BriefcaseBusiness size={14} />} action={<Link href="/opportunities" className="text-xs font-semibold text-info hover:underline">{t("common.viewAll")}</Link>}>
                {t("dashboard.jobsTitle")}
              </PanelTitle>
              {data.jobs.needs_profile ? (
                <p className="text-sm text-muted-foreground">{t("dashboard.jobsEmpty")}</p>
              ) : data.jobs.top.length === 0 ? (
                <p className="text-sm text-muted-foreground">{data.jobs.refreshing ? t("dashboard.jobsSearching") : t("opportunities.empty")}</p>
              ) : (
                <ul className="space-y-3">
                  {data.jobs.top.map((job) => (
                    <li key={job.id} className="rounded-md border border-border p-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold">{job.title}</p>
                          <p className="truncate text-xs text-muted-foreground">
                            {job.company} · {job.location || tx(`options.remote.${job.remote_type}`)}
                          </p>
                        </div>
                        <Badge tone={job.match.band === "strong" ? "success" : job.match.band === "good" ? "info" : "neutral"}>{job.match.score}%</Badge>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              {Object.keys(data.jobs.applications).length > 0 && (
                <ul className="mt-4 flex flex-wrap gap-1.5">
                  {Object.entries(data.jobs.applications).map(([status, count]) => (
                    <li key={status}>
                      <Badge>
                        {tx(`applications.statuses.${status}`)}: {count}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>

            <Panel className="bg-primary-soft">
              <PanelTitle icon={<Lightbulb size={14} />}>{t("assistant.title")}</PanelTitle>
              <p className="text-sm text-muted-foreground">{t("assistant.subtitle")}</p>
              <LinkButton href="/assistant" variant="outline" size="sm" className="mt-3">
                <Sparkles size={14} aria-hidden /> {t("dashboard.actions.askAssistant")}
              </LinkButton>
            </Panel>
          </div>
        </div>
      </>
    );
  }
}

export function CareerDashboard() {
  return <RequireAuth>{(user) => <DashboardView user={user} />}</RequireAuth>;
}
