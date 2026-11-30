"use client";

import { useEffect, useState } from "react";

import { InterviewList } from "@/components/interview-history";
import { TrendChart, type TrendDatum } from "@/components/trend-chart";
import { Alert, EmptyState, LayerLabel, LinkButton, LoadingState, MetricStrip, PageHeader, Panel, PanelTitle, ProgressBar, ScoreBar, Section } from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type ProgressSummary, type TrendPoint } from "@/lib/api";

export function ProgressPage() {
  const { t, tx, formatDate } = useI18n();
  const [progress, setProgress] = useState<ProgressSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getProgress()
      .then(setProgress)
      .catch((e: unknown) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [t]);

  // Points are labelled by order (#1, #2...): several interviews on one day would otherwise
  // share a date label. The date, job and type are in the tooltip and the table.
  const toChart = (points: TrendPoint[]): TrendDatum[] =>
    points.map((p, i) => ({
      id: `${p.interview_id}-${i}`,
      label: `#${i + 1}`,
      detail: `${formatDate(p.date, { dateStyle: "medium", timeStyle: "short" })} · ${p.job_title} · ${tx(`interview.type.${p.interview_type}`)}`,
      value: p.value,
    }));

  const header = <PageHeader eyebrow={t("progress.eyebrow")} title={t("progress.title")} description={t("progress.subtitle")} actions={<LinkButton href="/interviews/new">{t("interview.new")}</LinkButton>} />;
  if (error)
    return (
      <div className="flex flex-col gap-6">
        {header}
        <Alert>{error}</Alert>
      </div>
    );
  if (!progress)
    return (
      <div className="flex flex-col gap-6">
        {header}
        <LoadingState label={t("common.loading")} />
      </div>
    );

  const latestCoverage = progress.coverage_trend.at(-1);
  const latestAi = progress.ai_trend?.at(-1);
  return (
    <div className="flex flex-col gap-6">
      {header}
      <MetricStrip
        items={[
          { label: t("progress.completed"), value: progress.completed },
          { label: t("dashboard.inProgress"), value: progress.counts.in_progress, detail: t("interview.live.resumeHint") },
          { label: t("report.keyPoints"), value: latestCoverage ? `${Math.round(latestCoverage.value * 100)}%` : "–", detail: <LayerLabel tone="measured">{t("report.layers.measured")}</LayerLabel> },
          { label: t("report.overall"), value: latestAi ? `${Math.round(latestAi.value)}/100` : "–", detail: <LayerLabel tone="ai">{t("report.layers.ai")}</LayerLabel> },
        ]}
      />
      {progress.completed === 0 ? (
        <EmptyState title={t("progress.none")} action={<LinkButton href="/interviews/new">{t("dashboard.actions.startInterview")}</LinkButton>} />
      ) : (
        <>
          {progress.excluded_sessions > 0 && <Alert tone="info">{t("progress.excluded", { count: progress.excluded_sessions })}</Alert>}
          {(progress.pending_reports ?? 0) > 0 && <Alert tone="info">{t("progress.pending", { count: progress.pending_reports ?? 0 })}</Alert>}
          <div className="grid gap-6 xl:grid-cols-2">
            {(progress.ai_trend?.length ?? 0) > 0 && (
              <Panel>
                <PanelTitle action={<LayerLabel tone="ai">{t("report.layers.ai")}</LayerLabel>}>{t("progress.aiTrend")}</PanelTitle>
                <TrendChart title={t("progress.aiTrend")} description={t("report.aiScoresHint")} data={toChart(progress.ai_trend ?? [])} max={100} format={(v) => `${Math.round(v)}`} />
              </Panel>
            )}
            <Panel>
              <PanelTitle action={<LayerLabel tone="measured">{t("report.layers.measured")}</LayerLabel>}>{t("progress.coverageTrend")}</PanelTitle>
              <TrendChart title={t("progress.coverageTrend")} description={t("report.layerHints.measured")} data={toChart(progress.coverage_trend)} />
            </Panel>
            {progress.ml_trend.length > 0 && (
              <Panel>
                <PanelTitle action={<LayerLabel tone="ml">{t("report.layers.ml")}</LayerLabel>}>{t("progress.mlTrend")}</PanelTitle>
                <TrendChart title={t("progress.mlTrend")} description={t("report.layerHints.ml")} data={toChart(progress.ml_trend)} />
              </Panel>
            )}
          </div>
          <div className="grid gap-6 xl:grid-cols-2">
            <Panel>
              <PanelTitle action={<LayerLabel tone="measured">{t("report.layers.measured")}</LayerLabel>}>{t("progress.competencies")}</PanelTitle>
              <ul className="space-y-3">
                {progress.competencies.map((c) => (
                  <li key={c.key}>
                    <div className="flex justify-between gap-2 text-sm">
                      <span>{tx(`competencies.${c.key}`, undefined, c.label)}</span>
                      <span className="font-mono text-xs text-muted-foreground">
                        {t("progress.average")} {Math.round(c.average * 100)}%{c.latest != null && ` · ${t("progress.latest")} ${Math.round(c.latest * 100)}%`}
                      </span>
                    </div>
                    <ProgressBar value={Math.round(c.average * 100)} label={tx(`competencies.${c.key}`, undefined, c.label)} tone="info" className="mt-1" />
                  </li>
                ))}
              </ul>
            </Panel>
            {(progress.ai_dimensions?.length ?? 0) > 0 && (
              <Panel>
                <PanelTitle action={<LayerLabel tone="ai">{t("report.layers.ai")}</LayerLabel>}>{t("report.aiScores")}</PanelTitle>
                <ul className="space-y-3">
                  {progress.ai_dimensions?.map((d) => (
                    <li key={d.key}>
                      <ScoreBar score={d.score} label={tx(`report.dimensions.${d.key}`)} />
                    </li>
                  ))}
                </ul>
              </Panel>
            )}
          </div>
        </>
      )}
      <Section title={t("interview.listTitle")} id="history">
        <InterviewList />
      </Section>
    </div>
  );
}
