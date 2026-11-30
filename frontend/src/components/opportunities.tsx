"use client";

import { Bookmark, BookmarkCheck, ExternalLink, Info, MapPin, RefreshCw, Search, Target } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  Alert,
  Badge,
  Button,
  Dialog,
  EmptyState,
  ExternalButton,
  LinkButton,
  LoadingState,
  PageHeader,
  Panel,
  PanelTitle,
  ProgressBar,
  SelectField,
  TextField,
  useToast,
} from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Listing, type ListingDetail, type ProviderStatus, type Recommendations } from "@/lib/api";

type Filters = { q: string; remote: string; location: string; employment_type: string; seniority: string; posted_within_days: string; min_score: string; sort: string };
const EMPTY: Filters = { q: "", remote: "", location: "", employment_type: "", seniority: "", posted_within_days: "", min_score: "40", sort: "match" };
const PAGE_SIZE = 20;

function bandTone(band: string): "success" | "info" | "warning" | "neutral" {
  return band === "strong" ? "success" : band === "good" ? "info" : band === "fair" ? "warning" : "neutral";
}

function salaryText(s: Listing["salary"], format: (n: number) => string): string | null {
  if (!s || (!s.min && !s.max)) return null;
  const range = [s.min, s.max].filter(Boolean).map((n) => format(n as number)).join(" – ");
  return `${range} ${s.currency ?? ""}${s.period ? ` / ${s.period}` : ""}`.trim();
}

function SkillChips({ listing }: { listing: Listing }) {
  const matched = new Set(listing.match.matching_skills);
  const skills = [...listing.required_skills, ...listing.preferred_skills.filter((s) => !listing.required_skills.includes(s))].slice(0, 10);
  if (!skills.length) return null;
  return (
    <ul className="mt-3 flex flex-wrap gap-1.5">
      {skills.map((s) => (
        <li key={s}>
          <Badge mono={false} tone={matched.has(s) ? "success" : "neutral"}>
            {matched.has(s) ? "✓ " : ""}
            {s}
          </Badge>
        </li>
      ))}
    </ul>
  );
}

function MatchExplanation({ listing }: { listing: Listing | ListingDetail }) {
  const { t, tx } = useI18n();
  const m = listing.match;
  return (
    <div className="space-y-4">
      <div>
        <p className="text-xs font-semibold">{t("opportunities.whyThisMatch")}</p>
        <ul className="mt-2 grid gap-2 sm:grid-cols-2">
          {Object.entries(m.components).map(([key, value]) => (
            <li key={key}>
              <div className="flex justify-between text-xs">
                <span>{tx(`opportunities.components.${key}`, undefined, key)}</span>
                <span className="font-mono">{Math.round(value * 100)}</span>
              </div>
              <ProgressBar value={Math.round(value * 100)} label={key} tone="info" className="mt-1" />
            </li>
          ))}
        </ul>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <p className="text-xs font-semibold">{t("opportunities.matching")}</p>
          <p className="mt-1 text-sm">{m.matching_skills.join(", ") || "—"}</p>
        </div>
        <div>
          <p className="text-xs font-semibold">{t("opportunities.missing")}</p>
          <p className="mt-1 text-sm">{m.missing_skills.join(", ") || "—"}</p>
        </div>
      </div>
      {m.concerns.length > 0 && (
        <div>
          <p className="text-xs font-semibold">{t("opportunities.concernsTitle")}</p>
          <ul className="mt-1 list-disc ps-5 text-sm text-warning">{m.concerns.map((c) => <li key={c}>{tx(`opportunities.concerns.${c}`, undefined, c)}</li>)}</ul>
        </div>
      )}
      {m.cv_suggestions.length > 0 && (
        <div>
          <p className="text-xs font-semibold">{t("opportunities.cvTitle")}</p>
          <ul className="mt-1 list-disc ps-5 text-sm">{m.cv_suggestions.map((s, i) => <li key={i}>{tx(`opportunities.cv.${s.code}`, { skill: s.skill ?? "" })}</li>)}</ul>
        </div>
      )}
      {m.interview_prep.length > 0 && (
        <div>
          <p className="text-xs font-semibold">{t("opportunities.prepTitle")}</p>
          <ul className="mt-1 list-disc ps-5 text-sm">{m.interview_prep.map((s, i) => <li key={i}>{tx(`opportunities.prep.${s.code}`, { skill: s.skill ?? "", title: s.title ?? "" })}</li>)}</ul>
        </div>
      )}
    </div>
  );
}

export function Opportunities() {
  const { t, tx, formatRelative, formatNumber } = useI18n();
  const { notify } = useToast();
  const router = useRouter();
  const params = useSearchParams();
  const [filters, setFilters] = useState<Filters>(EMPTY);
  const [applied, setApplied] = useState<Filters>(EMPTY);
  const [data, setData] = useState<Recommendations | null>(null);
  const [items, setItems] = useState<Listing[]>([]);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [detail, setDetail] = useState<ListingDetail | null>(null);
  const [providers, setProviders] = useState<ProviderStatus[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const fetchPage = useCallback(
    async (p: number, f: Filters, append: boolean) => {
      try {
        const res = await api.getRecommendations({ ...f, page: p, page_size: PAGE_SIZE });
        setError(null);
        setData(res);
        setItems((prev) => (append ? [...prev, ...res.items] : res.items));
        setPage(p);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      } finally {
        setLoading(false);
      }
    },
    [t],
  );

  useEffect(() => {
    // Data fetching: state is only set after the request resolves.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void fetchPage(1, applied, false);
  }, [applied, fetchPage]);

  // While sources are being searched in the background, refresh the list periodically.
  useEffect(() => {
    if (!data?.refreshing) return;
    const timer = window.setTimeout(() => fetchPage(1, applied, false), 6000);
    return () => window.clearTimeout(timer);
  }, [data, applied, fetchPage]);

  useEffect(() => {
    const job = params.get("job");
    if (job) api.getListing(job).then(setDetail).catch(() => undefined);
    if (params.get("refresh")) void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function refresh() {
    try {
      await api.refreshRecommendations();
      notify(t("opportunities.searching"), "info");
      void fetchPage(1, applied, false);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    }
  }

  function updateItem(id: string, patch: Partial<Listing>) {
    setItems((all) => all.map((l) => (l.id === id ? { ...l, ...patch } : l)));
  }

  async function track(listing: Listing) {
    setBusy(listing.id);
    try {
      const app = await api.trackListing(listing.id, "saved");
      updateItem(listing.id, { application: { id: app.id, status: app.status } });
      notify(t("opportunities.saved"));
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    } finally {
      setBusy(null);
    }
  }

  async function prepare(listing: Listing) {
    setBusy(listing.id);
    try {
      const appId = listing.application?.id ?? (await api.trackListing(listing.id, "saved")).id;
      const { job_id } = await api.prepareApplication(appId);
      router.push(`/interviews/new?job=${job_id}`);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
      setBusy(null);
    }
  }

  const set = (key: keyof Filters, value: string) => setFilters((f) => ({ ...f, [key]: value }));
  const applyNow = (next: Filters) => {
    setLoading(true);
    setFilters(next);
    setApplied(next);
  };

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        eyebrow={t("opportunities.eyebrow")}
        title={t("opportunities.title")}
        description={t("opportunities.subtitle")}
        actions={
          <Button variant="outline" onClick={refresh} loading={data?.refreshing}>
            <RefreshCw size={15} aria-hidden /> {t("opportunities.refresh")}
          </Button>
        }
      />

      <Panel>
        <form
          className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4"
          onSubmit={(e) => {
            e.preventDefault();
            applyNow(filters);
          }}
        >
          <TextField label={t("opportunities.filters.keyword")} value={filters.q} onChange={(e) => set("q", e.target.value)} />
          <TextField label={t("opportunities.filters.location")} value={filters.location} onChange={(e) => set("location", e.target.value)} />
          <SelectField label={t("opportunities.filters.remote")} value={filters.remote} onChange={(e) => applyNow({ ...filters, remote: e.target.value })} options={[{ value: "", label: t("opportunities.filters.any") }, ...(["remote", "hybrid", "onsite"] as const).map((v) => ({ value: v, label: tx(`options.remote.${v}`) }))]} />
          <SelectField label={t("opportunities.filters.employment")} value={filters.employment_type} onChange={(e) => applyNow({ ...filters, employment_type: e.target.value })} options={[{ value: "", label: t("opportunities.filters.any") }, ...(["full_time", "part_time", "contract", "internship"] as const).map((v) => ({ value: v, label: tx(`options.employment.${v}`) }))]} />
          <SelectField label={t("opportunities.filters.seniority")} value={filters.seniority} onChange={(e) => applyNow({ ...filters, seniority: e.target.value })} options={[{ value: "", label: t("opportunities.filters.any") }, ...(["intern", "junior", "mid", "senior", "lead"] as const).map((v) => ({ value: v, label: tx(`options.seniority.${v}`) }))]} />
          <SelectField label={t("opportunities.filters.posted")} value={filters.posted_within_days} onChange={(e) => applyNow({ ...filters, posted_within_days: e.target.value })} options={[{ value: "", label: t("opportunities.filters.any") }, ...["7", "14", "30"].map((d) => ({ value: d, label: t("opportunities.filters.days", { count: d }) }))]} />
          <SelectField label={t("opportunities.filters.minScore")} value={filters.min_score} onChange={(e) => applyNow({ ...filters, min_score: e.target.value })} options={["75", "60", "40", "0"].map((v) => ({ value: v, label: v === "0" ? t("opportunities.filters.any") : `${v}+` }))} />
          <SelectField label={t("opportunities.sort.label")} value={filters.sort} onChange={(e) => applyNow({ ...filters, sort: e.target.value })} options={[{ value: "match", label: t("opportunities.sort.match") }, { value: "date", label: t("opportunities.sort.date") }]} />
          <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-4">
            <Button type="submit">
              <Search size={15} aria-hidden /> {t("common.search")}
            </Button>
            <Button variant="ghost" onClick={() => applyNow(EMPTY)}>
              {t("common.clear")}
            </Button>
          </div>
        </form>
      </Panel>

      {error && <Alert>{error}</Alert>}
      {data?.needs_profile ? (
        <EmptyState title={t("opportunities.needsProfile")} icon={<Target size={28} />} action={<LinkButton href="/cv">{t("opportunities.goToProfile")}</LinkButton>} />
      ) : (
        <>
          {data && (
            <div className="flex flex-wrap items-center gap-3 text-xs text-muted-foreground" role="status">
              <span className="font-semibold text-foreground">{t("opportunities.results", { count: data.total })}</span>
              {data.queries.length > 0 && <span>{t("opportunities.queries", { list: data.queries.join(" · ") })}</span>}
              {data.refreshing && (
                <span className="inline-flex items-center gap-1 text-info">
                  <RefreshCw size={12} aria-hidden className="animate-spin" /> {t("opportunities.searching")}
                </span>
              )}
            </div>
          )}
          {loading && items.length === 0 ? (
            <LoadingState label={t("common.loading")} />
          ) : items.length === 0 ? (
            <EmptyState title={data?.refreshing ? t("opportunities.searching") : t("opportunities.empty")} />
          ) : (
            <ul className="grid gap-4 lg:grid-cols-2">
              {items.map((listing) => {
                const salary = salaryText(listing.salary, (n) => formatNumber(n, { maximumFractionDigits: 0 }));
                return (
                  <li key={listing.id} className="flex min-w-0 flex-col rounded-lg border border-border bg-card p-5 shadow-sm">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h2 className="text-base font-semibold leading-snug">{listing.title}</h2>
                        <p className="mt-0.5 text-sm text-muted-foreground">{listing.company}</p>
                      </div>
                      <div className="shrink-0 text-end">
                        <span className="font-mono text-xl font-semibold tabular-nums">{listing.match.score}</span>
                        <span className="text-xs text-muted-foreground">/100</span>
                        <div>
                          <Badge tone={bandTone(listing.match.band)}>{tx(`opportunities.bands.${listing.match.band}`)}</Badge>
                        </div>
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1"><MapPin size={12} aria-hidden /> {listing.location || "—"}</span>
                      <Badge>{tx(`options.remote.${listing.remote_type}`)}</Badge>
                      {listing.employment_type && <Badge>{tx(`options.employment.${listing.employment_type}`, undefined, listing.employment_type)}</Badge>}
                      {listing.posted_at && <span>{t("opportunities.posted", { when: formatRelative(listing.posted_at) })}</span>}
                      {salary && <span className="font-mono">{salary}</span>}
                    </div>
                    <p className="mt-3 line-clamp-3 text-sm text-muted-foreground">{listing.description_excerpt}</p>
                    <SkillChips listing={listing} />
                    {listing.match.concerns.length > 0 && (
                      <p className="mt-3 flex items-start gap-1.5 text-xs text-warning">
                        <Info size={13} aria-hidden className="mt-0.5 shrink-0" />
                        {tx(`opportunities.concerns.${listing.match.concerns[0]}`)}
                      </p>
                    )}
                    <p className="mt-3 text-[11px] text-muted-foreground">
                      {t("opportunities.source", { name: listing.source_name })}
                      {listing.also_on.length > 0 && ` · ${t("opportunities.alsoOn", { list: listing.also_on.join(", ") })}`}
                    </p>
                    <div className="mt-4 flex flex-wrap gap-2 border-t border-border pt-4">
                      <ExternalButton href={listing.apply_url || listing.url} variant="default">
                        {t("opportunities.apply", { name: listing.source_name.split(" · ")[0] })} <ExternalLink size={13} aria-hidden />
                      </ExternalButton>
                      <Button size="sm" variant="outline" onClick={() => track(listing)} disabled={!!listing.application} loading={busy === listing.id && !listing.application}>
                        {listing.application ? <BookmarkCheck size={14} aria-hidden /> : <Bookmark size={14} aria-hidden />}
                        {listing.application ? tx(`applications.statuses.${listing.application.status}`) : t("opportunities.save")}
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => api.getListing(listing.id).then(setDetail).catch(() => undefined)}>
                        {t("opportunities.details")}
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => prepare(listing)} loading={busy === listing.id && !!listing.application}>
                        {t("opportunities.prepare")}
                      </Button>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
          {data && items.length < data.total && (
            <div className="flex justify-center">
              <Button variant="outline" onClick={() => { setLoading(true); void fetchPage(page + 1, applied, true); }} loading={loading}>
                {t("opportunities.loadMore")}
              </Button>
            </div>
          )}
        </>
      )}

      <details
        className="rounded-lg border border-border p-4 text-sm"
        onToggle={(e) => {
          if ((e.target as HTMLDetailsElement).open && !providers) api.getProviders().then(setProviders).catch(() => undefined);
        }}
      >
        <summary className="cursor-pointer font-semibold">{t("opportunities.providersTitle")}</summary>
        <p className="mt-2 text-xs text-muted-foreground">{t("opportunities.providersHint")}</p>
        {providers && (
          <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {providers.map((p) => (
              <li key={p.key} className="flex items-center justify-between gap-2 rounded-md border border-border px-3 py-2 text-xs">
                <span className="font-medium">{p.source_name}</span>
                <span className="text-muted-foreground">{p.enabled ? t("opportunities.providerListings", { count: p.listings }) : t("opportunities.providerDisabled")}</span>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-3 text-xs text-muted-foreground">{t("opportunities.linkedin")}</p>
      </details>

      <Dialog open={!!detail} onClose={() => setDetail(null)} title={detail?.title ?? ""} wide footer={detail && <ExternalButton href={detail.apply_url || detail.url} variant="default">{t("opportunities.apply", { name: detail.source_name.split(" · ")[0] })}</ExternalButton>}>
        {detail && (
          <div className="space-y-5">
            <p className="text-sm text-muted-foreground">
              {detail.company} · {detail.location} · {t("opportunities.source", { name: detail.source_name })}
            </p>
            <div className="flex items-center gap-3">
              <span className="font-mono text-3xl font-semibold">{detail.match.score}</span>
              <Badge tone={bandTone(detail.match.band)}>{tx(`opportunities.bands.${detail.match.band}`)}</Badge>
            </div>
            <PanelTitle>{t("opportunities.match")}</PanelTitle>
            <MatchExplanation listing={detail} />
            <div>
              <p className="text-xs font-semibold">{t("opportunities.details")}</p>
              <p className="prose-intervo mt-2 max-h-80 overflow-y-auto rounded-md border border-border p-3 text-xs" dir="auto">
                {detail.description}
              </p>
            </div>
          </div>
        )}
      </Dialog>
    </div>
  );
}
