"use client";

import { ArrowDownRight, ArrowUpRight, BookOpen, Dumbbell, Gauge, Mic, Quote, Target } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import {
  Alert,
  Badge,
  LayerLabel,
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
import { api, ApiError, type QuestionReport, type Report, type ReportProcessing } from "@/lib/api";

function isProcessing(r: Report | ReportProcessing): r is ReportProcessing {
  return (r as ReportProcessing).status === "processing";
}

function pct(v: number | null | undefined): string {
  return v == null ? "—" : `${Math.round(v * 100)}%`;
}

function QuestionCard({ q, templateFeedback }: { q: QuestionReport; templateFeedback: boolean }) {
  const { t, tx } = useI18n();
  const e = q.evaluation;
  const rubric = e?.metrics.rubric as (typeof e extends null ? never : NonNullable<typeof e>["metrics"]["rubric"]) & { applicable?: boolean } | undefined;
  const ai = e?.ai_assessment;
  return (
    <li className="rounded-lg border border-border bg-card p-5 shadow-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-[11px] font-bold uppercase text-primary">{t("interview.live.question", { number: q.number })}</span>
        <Badge tone={q.kind === "follow_up" ? "warning" : "primary"}>{q.kind === "follow_up" ? t("interview.live.followUp") : tx(`questionTypes.${q.question_type}`, undefined, q.question_type)}</Badge>
        {q.input_mode === "voice" && (
          <Badge tone="info">
            <Mic size={11} aria-hidden /> {t("report.voiceAnswer")}
          </Badge>
        )}
        {ai && ai.verdict !== "not_applicable" && <Badge tone={ai.verdict === "correct" ? "success" : ai.verdict === "incorrect" ? "danger" : "warning"}>{tx(`report.verdict.${ai.verdict}`)}</Badge>}
      </div>
      <h3 className="mt-2 font-semibold">{q.text}</h3>
      <div className="mt-3 rounded-md bg-muted/50 p-3 text-sm">
        <p className="text-xs font-medium text-muted-foreground">{t("report.yourAnswer")}</p>
        <p className="mt-1 whitespace-pre-wrap" dir="auto">{q.answer}</p>
      </div>

      {e && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="space-y-1.5 text-sm">
            <LayerLabel tone="measured" hint={t("report.layerHints.measured")}>{t("report.layers.measured")}</LayerLabel>
            {rubric && rubric.applicable === false ? (
              <p className="text-xs text-muted-foreground">{t("report.rubricNa")}</p>
            ) : (
              rubric && (
                <>
                  <p>{t("report.coverage", { covered: rubric.covered, total: rubric.total })}</p>
                  <ul className="space-y-0.5 text-xs">
                    {rubric.points.map((p) => (
                      <li key={p.id} className={p.covered ? "text-success" : "text-muted-foreground"}>
                        {p.covered ? "✓" : "○"} {p.text}
                      </li>
                    ))}
                  </ul>
                </>
              )
            )}
          </div>
          <div className="space-y-1.5 text-sm">
            <LayerLabel tone="nlp" hint={t("report.layerHints.nlp")}>{t("report.layers.nlp")}</LayerLabel>
            <p>
              {t("report.relevance")}: <strong>{tx(`report.relevanceLevels.${e.nlp.relevance_to_question.level}`)}</strong>
            </p>
            {e.ml && (
              <div className="pt-2">
                <LayerLabel tone="ml" hint={t("report.layerHints.ml")}>{t("report.layers.ml")}</LayerLabel>
                <p className="mt-1">{tx(`report.mlLabels.${e.ml.label}`)}</p>
              </div>
            )}
            {q.audio_metrics && (
              <div className="pt-2">
                <LayerLabel tone="audio" hint={t("report.voiceHint")}>{t("report.layers.audio")}</LayerLabel>
                <p className="mt-1 text-xs">
                  {t("report.pace")}: {t("report.wpm", { value: q.audio_metrics.words_per_minute })} ({tx(`report.paceValues.${q.audio_metrics.pace}`)}) · {t("report.fillers")}: {q.audio_metrics.filler_count} · {t("report.pauses")}: {q.audio_metrics.long_pauses}
                </p>
              </div>
            )}
          </div>
        </div>
      )}

      {ai && (
        <div className="mt-4 rounded-md border border-primary/20 bg-primary-soft/50 p-4 text-sm">
          <LayerLabel tone="ai" hint={t("report.layerHints.ai")}>{t("report.layers.ai")}</LayerLabel>
          {ai.scores.length > 0 && (
            <ul className="mt-3 grid gap-3 sm:grid-cols-2">
              {ai.scores.map((s) => (
                <li key={s.dimension}>
                  <ScoreBar score={(s.score - 1) * 25} label={`${tx(`report.dimensions.${s.dimension}`)} (${s.score}/5)`} />
                  <p className="mt-1 flex gap-1 text-xs text-muted-foreground">
                    <Quote size={12} aria-hidden className="mt-0.5 shrink-0" /> <q dir="auto">{s.evidence}</q>
                  </p>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3 grid gap-3 sm:grid-cols-3">
            {[
              { key: "report.strengths" as const, items: ai.strengths },
              { key: "report.improvements" as const, items: ai.weaknesses },
              { key: "report.missingPoints" as const, items: ai.missing_points },
            ].map(({ key, items }) =>
              items.length ? (
                <div key={key}>
                  <p className="text-xs font-semibold">{t(key)}</p>
                  <ul className="mt-1 list-disc space-y-0.5 ps-4 text-xs">
                    {items.map((i) => (
                      <li key={i}>{i}</li>
                    ))}
                  </ul>
                </div>
              ) : null,
            )}
          </div>
          {ai.improved_answer && (
            <details className="mt-3">
              <summary className="cursor-pointer text-xs font-semibold text-primary">{t("report.improvedAnswer")}</summary>
              <p className="prose-intervo mt-2 text-sm" dir="auto">{ai.improved_answer}</p>
            </details>
          )}
        </div>
      )}

      {e?.feedback && (
        <div className="mt-4 text-sm">
          <LayerLabel tone={templateFeedback ? "template" : "generated"} hint={templateFeedback ? t("report.layerHints.template") : t("report.layerHints.generated")}>
            {templateFeedback ? t("report.layers.template") : t("report.layers.generated")}
          </LayerLabel>
          <p className="mt-2">{e.feedback.assessment}</p>
          <div className="mt-2 grid gap-3 sm:grid-cols-2">
            {e.feedback.strengths.length > 0 && (
              <div>
                <p className="text-xs font-semibold">{t("report.strengths")}</p>
                <ul className="mt-1 list-disc ps-4 text-xs">{e.feedback.strengths.map((s) => <li key={s}>{s}</li>)}</ul>
              </div>
            )}
            {e.feedback.improvements.length > 0 && (
              <div>
                <p className="text-xs font-semibold">{t("report.improvements")}</p>
                <ul className="mt-1 list-disc ps-4 text-xs">{e.feedback.improvements.map((s) => <li key={s}>{s}</li>)}</ul>
              </div>
            )}
          </div>
          {e.feedback.example_answer && (
            <details className="mt-2">
              <summary className="cursor-pointer text-xs font-semibold text-info">{e.feedback.example_answer_source === "reference_answer" ? t("report.referenceAnswer") : t("report.improvedAnswer")}</summary>
              <p className="prose-intervo mt-2 text-xs">{e.feedback.example_answer}</p>
            </details>
          )}
        </div>
      )}
    </li>
  );
}

function ReportView({ report }: { report: Report }) {
  const { t, tx, formatDate } = useI18n();
  const c = report.content;
  const ai = c.ai_scores;
  const templateFeedback = c.methodology.llm_provider.includes("mock");
  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={t("report.eyebrow")}
        title={t("report.title", { job: c.job_title })}
        description={[
          formatDate(report.created_at),
          tx(`interview.type.${c.interview_type}`),
          c.mode && tx(`interview.mode.${c.mode}`),
          c.language && tx(`options.languages.${c.language}`),
          c.ended_reason && tx(`report.ended.${c.ended_reason}`),
        ]
          .filter(Boolean)
          .join(" · ")}
        actions={
          <>
            <LinkButton href="/interviews/new">{t("report.practiceAgain")}</LinkButton>
            <LinkButton href="/progress" variant="outline">{t("nav.progress")}</LinkButton>
          </>
        }
      />

      <MetricStrip
        items={[
          { label: t("report.overall"), icon: <Gauge size={13} />, value: ai?.overall != null ? `${ai.overall}/100` : "—", detail: ai?.available ? <LayerLabel tone="ai">{t("report.layers.ai")}</LayerLabel> : undefined },
          {
            label: t("report.readiness"),
            icon: <Target size={13} />,
            value: c.readiness ? tx(`report.readinessLevels.${c.readiness.level}`) : "—",
            detail: c.readiness ? tx(`report.readinessBasis.${c.readiness.basis}`) : undefined,
          },
          { label: t("report.keyPoints"), value: pct(c.overview.rubric_coverage), detail: <LayerLabel tone="measured">{t("report.layers.measured")}</LayerLabel> },
          { label: t("report.answered"), value: c.overview.main_questions_answered, detail: `${t("report.followUps")}: ${c.overview.follow_ups_answered}` },
        ]}
      />

      <div className="grid gap-6 xl:grid-cols-2">
        <Panel>
          <PanelTitle icon={<Gauge size={14} />}>{t("report.aiScores")}</PanelTitle>
          {ai?.available ? (
            <>
              <p className="mb-4 text-xs text-muted-foreground">{t("report.aiScoresHint")}</p>
              <ul className="space-y-4">
                {ai.dimensions.map((d) => (
                  <li key={d.key}>
                    <ScoreBar score={d.score} label={tx(`report.dimensions.${d.key}`)} />
                    {d.evidence.length > 0 && (
                      <details className="mt-1 text-xs text-muted-foreground">
                        <summary className="cursor-pointer">{t("report.evidence")}</summary>
                        <ul className="mt-1 space-y-1">
                          {d.evidence.map((ev, i) => (
                            <li key={i}>
                              <span className="font-mono">Q{ev.question_number}</span> <q dir="auto">{ev.quote}</q>
                            </li>
                          ))}
                        </ul>
                      </details>
                    )}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <Alert tone="info">{tx(`report.aiUnavailable.${ai?.reason_unavailable ?? "no_model"}`)}</Alert>
          )}
        </Panel>

        <div className="flex flex-col gap-6">
          {c.comparison && (
            <Panel>
              <PanelTitle>{t("report.comparison")}</PanelTitle>
              <p className="text-sm text-muted-foreground">{tx(`report.comparisonMetric.${c.comparison.metric}`)}</p>
              <p className="mt-1 flex items-center gap-2 font-mono text-2xl font-semibold tabular-nums">
                {c.comparison.metric === "ai_overall" ? c.comparison.current : pct(c.comparison.current)}
                <span className={c.comparison.delta >= 0 ? "text-success" : "text-destructive"}>
                  {c.comparison.delta >= 0 ? <ArrowUpRight size={18} aria-hidden className="inline" /> : <ArrowDownRight size={18} aria-hidden className="inline" />}
                  {c.comparison.metric === "ai_overall" ? Math.abs(c.comparison.delta) : `${Math.abs(Math.round(c.comparison.delta * 100))}%`}
                </span>
              </p>
              <Link href={`/interviews/${c.comparison.previous_interview_id}/report`} className="text-xs text-info hover:underline">
                {formatDate(c.comparison.previous_date)}
              </Link>
            </Panel>
          )}
          {c.voice && (
            <Panel>
              <PanelTitle icon={<Mic size={14} />}>{t("report.voiceTitle")}</PanelTitle>
              <p className="mb-3 text-xs text-muted-foreground">{t("report.voiceHint")}</p>
              <dl className="grid grid-cols-2 gap-3 text-sm">
                <div>
                  <dt className="text-xs text-muted-foreground">{t("report.pace")}</dt>
                  <dd className="font-mono">{c.voice.words_per_minute != null ? t("report.wpm", { value: c.voice.words_per_minute }) : "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("report.fillers")}</dt>
                  <dd className="font-mono">{c.voice.fillers_per_100_words != null ? t("report.fillersValue", { value: c.voice.fillers_per_100_words }) : "—"}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted-foreground">{t("report.pauses")}</dt>
                  <dd className="font-mono">{c.voice.long_pauses}</dd>
                </div>
                {c.voice.repeated_phrases.length > 0 && (
                  <div>
                    <dt className="text-xs text-muted-foreground">{t("report.repeated")}</dt>
                    <dd>{c.voice.repeated_phrases.join(", ")}</dd>
                  </div>
                )}
              </dl>
            </Panel>
          )}
          {c.summary && (
            <Panel>
              <PanelTitle action={<LayerLabel tone={templateFeedback ? "template" : "generated"}>{templateFeedback ? t("report.layers.template") : t("report.layers.generated")}</LayerLabel>}>{t("report.summary")}</PanelTitle>
              <p className="text-sm">{c.summary.summary}</p>
              {c.summary.learning_priorities.length > 0 && (
                <>
                  <p className="mt-3 text-xs font-semibold">{t("report.priorities")}</p>
                  <ul className="mt-1 list-disc ps-5 text-sm">{c.summary.learning_priorities.map((p) => <li key={p}>{p}</li>)}</ul>
                </>
              )}
            </Panel>
          )}
        </div>
      </div>

      {((c.skill_gaps?.length ?? 0) > 0 || (c.resources?.length ?? 0) > 0) && (
        <Section title={t("report.gapsTitle")} id="gaps">
          <div className="grid gap-6 lg:grid-cols-3">
            <Panel>
              <ul className="space-y-2 text-sm">
                {c.skill_gaps?.map((g) => (
                  <li key={g.skill} className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-medium">{tx(`competencies.${g.skill}`, undefined, g.skill)}</span>
                    <Badge tone={g.source === "ai_assessment" ? "primary" : g.source === "weak_competency" ? "warning" : "neutral"} mono={false}>
                      {tx(`report.gapSource.${g.source}`)}
                    </Badge>
                  </li>
                ))}
              </ul>
            </Panel>
            <Panel>
              <PanelTitle icon={<BookOpen size={14} />}>{t("report.resources")}</PanelTitle>
              <ul className="space-y-2 text-sm">
                {c.resources?.map((r) => (
                  <li key={r.url}>
                    <a href={r.url} target="_blank" rel="noopener noreferrer" className="font-medium text-info hover:underline">{r.title}</a>
                    <span className="ms-1 text-xs text-muted-foreground">· {r.skill}</span>
                  </li>
                ))}
              </ul>
            </Panel>
            <Panel>
              <PanelTitle icon={<Dumbbell size={14} />}>{t("report.exercises")}</PanelTitle>
              <ul className="list-disc space-y-1.5 ps-5 text-sm">{c.practice_exercises?.map((e) => <li key={e}>{e}</li>)}</ul>
            </Panel>
          </div>
        </Section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel>
          <PanelTitle action={<LayerLabel tone="measured">{t("report.layers.measured")}</LayerLabel>}>{t("progress.competencies")}</PanelTitle>
          <ul className="space-y-3">
            {c.competencies.map((comp) => (
              <li key={comp.key}>
                <div className="flex justify-between text-sm">
                  <span>{tx(`competencies.${comp.key}`, undefined, comp.label)}</span>
                  <span className="font-mono text-xs">{pct(comp.rubric_coverage)}</span>
                </div>
                <ProgressBar value={Math.round(comp.rubric_coverage * 100)} label={comp.label} tone="info" className="mt-1" />
              </li>
            ))}
          </ul>
        </Panel>
        <Panel>
          {c.strongest.length > 0 && <p className="text-sm"><strong>{t("report.strongest")}:</strong> {c.strongest.join(", ")}</p>}
          {c.weakest.length > 0 && <p className="mt-2 text-sm"><strong>{t("report.weakest")}:</strong> {c.weakest.join(", ")}</p>}
          {c.recurring_gaps.length > 0 && (
            <>
              <p className="mt-3 text-xs font-semibold">{t("report.recurringGaps")}</p>
              <ul className="mt-1 list-disc ps-5 text-sm">{c.recurring_gaps.map((g) => <li key={g}>{g}</li>)}</ul>
            </>
          )}
          {(c.incorrect_answers?.length ?? 0) > 0 && <p className="mt-3 text-sm text-destructive">{t("report.incorrect")}: {t("report.questionNumbers", { list: c.incorrect_answers!.join(", ") })}</p>}
          {(c.incomplete_answers?.length ?? 0) > 0 && <p className="mt-1 text-sm text-warning">{t("report.incomplete")}: {t("report.questionNumbers", { list: c.incomplete_answers!.join(", ") })}</p>}
        </Panel>
      </div>

      <Section title={t("report.byQuestion")} id="by-question">
        <ol className="space-y-4">
          {c.questions.map((q) => (
            <QuestionCard key={q.question_id} q={q} templateFeedback={templateFeedback} />
          ))}
        </ol>
      </Section>

      <details className="rounded-lg border border-border p-4 text-sm">
        <summary className="cursor-pointer font-semibold">{t("report.methodology")}</summary>
        <p className="mt-2 font-mono text-xs text-muted-foreground">
          {c.methodology.methodology_version} · {c.methodology.llm_provider}
          {c.methodology.model_versions.length ? ` · ${c.methodology.model_versions.join(", ")}` : ""}
        </p>
        <p className="mt-3 text-xs font-semibold">{t("report.limitations")}</p>
        <ul className="mt-1 list-disc space-y-1 ps-5 text-xs text-muted-foreground">{c.methodology.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </details>
    </div>
  );
}

export function InterviewReport() {
  const { id } = useParams<{ id: string }>();
  const { t } = useI18n();
  const [report, setReport] = useState<Report | null>(null);
  const [processing, setProcessing] = useState<ReportProcessing | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let timer: number | undefined;
    const poll = () =>
      api
        .getReportOrStatus(id)
        .then((r) => {
          if (cancelled) return;
          if (isProcessing(r)) {
            setProcessing(r);
            timer = window.setTimeout(poll, 3000);
          } else {
            setProcessing(null);
            setReport(r);
          }
        })
        .catch((e) => !cancelled && setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
    poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [id, t]);

  if (error) return <Alert>{error}</Alert>;
  if (report) return <ReportView report={report} />;
  if (processing)
    return (
      <Panel className="mx-auto max-w-xl p-8 text-center">
        <LoadingState label={t("report.processingTitle")} className="py-6" />
        <p className="text-sm text-muted-foreground">{t("report.processingText", { done: processing.evaluated, total: processing.total })}</p>
        <ProgressBar className="mt-4" value={processing.evaluated} max={Math.max(processing.total, 1)} label={t("report.processingTitle")} />
      </Panel>
    );
  return <LoadingState label={t("common.loading")} />;
}
