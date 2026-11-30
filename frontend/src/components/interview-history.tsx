"use client";

import { FileBarChart, Mic, Play } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Alert, Badge, DataTable, EmptyState, LinkButton, LoadingState, PageHeader } from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type InterviewSummary } from "@/lib/api";

export function InterviewList({ limit }: { limit?: number }) {
  const { t, tx, formatDate } = useI18n();
  const [items, setItems] = useState<InterviewSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .listInterviews()
      .then(setItems)
      .catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [t]);

  if (error) return <Alert>{error}</Alert>;
  if (!items) return <LoadingState label={t("common.loading")} />;
  if (items.length === 0)
    return <EmptyState title={t("interview.none")} action={<LinkButton href="/interviews/new">{t("interview.new")}</LinkButton>} />;

  const shown = limit ? items.slice(0, limit) : items;
  return (
    <DataTable caption={t("interview.listTitle")}>
      <thead>
        <tr>
          <th scope="col">{t("interview.setup.job")}</th>
          <th scope="col">{t("interview.setup.type")}</th>
          <th scope="col">{t("progress.date")}</th>
          <th scope="col">{t("applications.status")}</th>
          <th scope="col">
            <span className="sr-only">{t("common.open")}</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {shown.map((item) => (
          <tr key={item.id}>
            <td className="font-semibold text-info">
              <Link href={item.status === "completed" ? `/interviews/${item.id}/report` : `/interviews/${item.id}`} className="hover:underline">
                {item.job_title}
              </Link>
            </td>
            <td>
              {tx(`interview.type.${item.interview_type}`)}
              {item.mode === "voice" && <Mic size={12} aria-label={t("interview.mode.voice")} className="ms-1 inline text-muted-foreground" />}
              {item.language && item.language !== "en" && <Badge className="ms-1">{item.language}</Badge>}
            </td>
            <td className="font-mono text-[11px] text-muted-foreground">{formatDate(item.created_at)}</td>
            <td>
              <Badge tone={item.status === "completed" ? "success" : item.status === "in_progress" ? "info" : "neutral"}>{tx(`interview.status.${item.status}`)}</Badge>
              <span className="ms-2 font-mono text-[11px] text-muted-foreground">
                {item.progress.main_answered}/{item.progress.main_total}
              </span>
            </td>
            <td className="text-end">
              {item.status === "completed" ? (
                <Link href={`/interviews/${item.id}/report`} className="inline-flex items-center gap-1 text-xs font-semibold text-info hover:underline">
                  <FileBarChart size={13} aria-hidden /> {t("interview.live.viewReport")}
                </Link>
              ) : item.status === "in_progress" || item.status === "draft" ? (
                <Link href={`/interviews/${item.id}`} className="inline-flex items-center gap-1 text-xs font-semibold text-info hover:underline">
                  <Play size={13} aria-hidden /> {t("interview.live.resume")}
                </Link>
              ) : null}
            </td>
          </tr>
        ))}
      </tbody>
    </DataTable>
  );
}

export function InterviewHistoryPage() {
  const { t } = useI18n();
  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("interview.eyebrow")} title={t("interview.listTitle")} description={t("interview.listSubtitle")} actions={<LinkButton href="/interviews/new">{t("interview.new")}</LinkButton>} />
      <InterviewList />
    </div>
  );
}
