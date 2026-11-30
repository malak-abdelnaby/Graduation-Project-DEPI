"use client";

import { Keyboard, Mic, Volume2 } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useState, type FormEvent } from "react";

import { useCapabilities } from "@/components/providers";
import { Alert, Button, Checkbox, EmptyState, LinkButton, LoadingState, PageHeader, Panel, RadioCards, SelectField, TextField } from "@/components/ui";
import { localeFor, useI18n } from "@/i18n";
import { api, ApiError, type AiLanguage, type Difficulty, type InterviewMode, type InterviewType, type Job, type Seniority } from "@/lib/api";
import { useSpeaker, useVoices, voiceInputSupported, voicesFor } from "@/lib/voice";

export const VOICE_PREFS_KEY = "intervo:voice";

export function readVoicePrefs(): { voiceURI?: string; rate: number } {
  try {
    const raw = window.localStorage.getItem(VOICE_PREFS_KEY);
    return raw ? { rate: 1, ...JSON.parse(raw) } : { rate: 1 };
  } catch {
    return { rate: 1 };
  }
}

export function InterviewSetup() {
  const router = useRouter();
  const params = useSearchParams();
  const caps = useCapabilities();
  const { t, tx, locale } = useI18n();
  const voices = useVoices();
  const speaker = useSpeaker();

  const [jobs, setJobs] = useState<Job[] | null>(null);
  const [jobId, setJobId] = useState(params.get("job") ?? "");
  const [type, setType] = useState<InterviewType>("mixed");
  const [mode, setMode] = useState<InterviewMode>("text");
  const [language, setLanguage] = useState<AiLanguage>(locale === "ar" ? "ar" : "en");
  const [difficulty, setDifficulty] = useState<Difficulty>("adaptive");
  const [lengthBy, setLengthBy] = useState<"questions" | "duration">("questions");
  const [numQuestions, setNumQuestions] = useState(5);
  const [duration, setDuration] = useState(15);
  const [seniority, setSeniority] = useState<Seniority | "">("");
  const [useCv, setUseCv] = useState(true);
  const [voiceURI, setVoiceURI] = useState<string>(() => (typeof window === "undefined" ? "" : (readVoicePrefs().voiceURI ?? "")));
  const [rate, setRate] = useState(() => (typeof window === "undefined" ? 1 : readVoicePrefs().rate));
  const [error, setError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);

  useEffect(() => {
    api.listJobs().then((list) => {
      setJobs(list);
      setJobId((current) => current || list[0]?.id || "");
    }).catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
    api.getProfile().then((p) => p.preferred_language && setLanguage(p.preferred_language)).catch(() => undefined);
  }, [t]);

  const languageVoices = useMemo(() => voicesFor(language, voices), [language, voices]);
  const voiceAvailable = voiceInputSupported() && (caps?.speech.stt.available ?? true);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!jobId) return;
    setStarting(true);
    setError(null);
    try {
      window.localStorage.setItem(VOICE_PREFS_KEY, JSON.stringify({ voiceURI: voiceURI || undefined, rate }));
    } catch {
      // Preferences just won't be remembered.
    }
    try {
      const draft = await api.createInterview({
        job_id: jobId,
        interview_type: type,
        num_questions: lengthBy === "questions" ? numQuestions : null,
        duration_minutes: lengthBy === "duration" ? duration : null,
        seniority: seniority || null,
        use_cv: useCv,
        mode,
        language,
        difficulty,
      });
      const started = await api.startInterview(draft.id);
      router.push(`/interviews/${started.id}`);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      setStarting(false);
    }
  }

  if (jobs === null) return error ? <Alert>{error}</Alert> : <LoadingState label={t("common.loading")} />;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("interview.eyebrow")} title={t("interview.setup.title")} />
      {jobs.length === 0 ? (
        <EmptyState title={t("interview.setup.noJobs")} action={<LinkButton href="/jobs">{t("nav.targets")}</LinkButton>} />
      ) : (
        <form onSubmit={onSubmit} className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
          <div className="flex min-w-0 flex-col gap-6">
            <Panel>
              <SelectField label={t("interview.setup.job")} value={jobId} onChange={(e) => setJobId(e.target.value)} options={jobs.map((j) => ({ value: j.id, label: j.title }))} />
              <p className="mt-2 text-xs text-muted-foreground">
                <Link href="/jobs" className="text-info hover:underline">{t("nav.targets")}</Link>
              </p>
            </Panel>
            <Panel>
              <RadioCards
                legend={t("interview.setup.type")}
                name="type"
                value={type}
                onChange={setType}
                columns={4}
                options={(["technical", "behavioral", "hr", "mixed"] as const).map((v) => ({ value: v, label: tx(`interview.type.${v}`), help: tx(`interview.typeHelp.${v}`) }))}
              />
            </Panel>
            <Panel>
              <RadioCards
                legend={t("interview.setup.mode")}
                name="mode"
                value={mode}
                onChange={setMode}
                options={[
                  { value: "text", label: t("interview.mode.text"), help: t("interview.modeHelp.text"), icon: <Keyboard size={15} aria-hidden /> },
                  { value: "voice", label: t("interview.mode.voice"), help: t("interview.modeHelp.voice"), icon: <Mic size={15} aria-hidden /> },
                ]}
              />
              {mode === "voice" && !voiceAvailable && <Alert tone="warning" className="mt-3">{caps && !caps.speech.stt.available ? t("interview.live.sttUnavailable") : t("interview.live.micUnavailable")}</Alert>}
              {mode === "voice" && voiceAvailable && <p className="mt-3 text-xs text-muted-foreground">{t("interview.setup.micNote")}</p>}
            </Panel>
            <Panel>
              <RadioCards
                legend={t("interview.setup.difficulty")}
                name="difficulty"
                value={difficulty}
                onChange={setDifficulty}
                columns={4}
                options={(["adaptive", "easy", "medium", "hard"] as const).map((v) => ({ value: v, label: tx(`interview.difficulty.${v}`), help: tx(`interview.difficultyHelp.${v}`) }))}
              />
            </Panel>
          </div>

          <div className="flex min-w-0 flex-col gap-6">
            <Panel>
              <SelectField
                label={t("interview.setup.language")}
                hint={t("interview.setup.languageHint")}
                value={language}
                onChange={(e) => setLanguage(e.target.value as AiLanguage)}
                options={(["en", "ar", "ar-EG"] as const).map((l) => ({ value: l, label: tx(`options.languages.${l}`) }))}
              />
              <fieldset className="mt-5">
                <legend className="mb-2 text-xs font-medium text-muted-foreground">{t("interview.setup.length")}</legend>
                <div className="flex gap-4 text-sm">
                  <label className="flex items-center gap-2">
                    <input type="radio" name="lengthBy" checked={lengthBy === "questions"} onChange={() => setLengthBy("questions")} />
                    {t("interview.setup.byQuestions")}
                  </label>
                  <label className="flex items-center gap-2">
                    <input type="radio" name="lengthBy" checked={lengthBy === "duration"} onChange={() => setLengthBy("duration")} />
                    {t("interview.setup.byDuration")}
                  </label>
                </div>
                {lengthBy === "questions" ? (
                  <TextField className="mt-3" label={t("interview.setup.byQuestions")} type="number" min={3} max={10} value={numQuestions} onChange={(e) => setNumQuestions(Math.max(3, Math.min(10, Number(e.target.value) || 5)))} dir="ltr" />
                ) : (
                  <TextField className="mt-3" label={t("interview.setup.byDuration")} type="number" min={5} max={90} step={5} value={duration} onChange={(e) => setDuration(Math.max(5, Math.min(90, Number(e.target.value) || 15)))} dir="ltr" />
                )}
              </fieldset>
              <SelectField
                className="mt-5"
                label={t("interview.setup.seniority")}
                value={seniority}
                onChange={(e) => setSeniority(e.target.value as Seniority | "")}
                options={[{ value: "", label: t("interview.setup.seniorityAuto") }, ...(["intern", "junior", "mid", "senior", "lead"] as const).map((s) => ({ value: s, label: tx(`options.seniority.${s}`) }))]}
              />
              <Checkbox className="mt-5" label={t("interview.setup.useCv")} checked={useCv} onChange={(e) => setUseCv(e.target.checked)} />
            </Panel>

            {mode === "voice" && (
              <Panel>
                <SelectField
                  label={t("interview.setup.voice")}
                  value={voiceURI}
                  onChange={(e) => setVoiceURI(e.target.value)}
                  options={[{ value: "", label: t("interview.setup.voiceDefault") }, ...languageVoices.map((v) => ({ value: v.voiceURI, label: `${v.name} (${v.lang})` }))]}
                />
                {languageVoices.length === 0 && <p className="mt-2 text-xs text-warning">{t("interview.setup.voiceNone")}</p>}
                <TextField className="mt-4" label={t("interview.setup.rate")} type="range" min={0.7} max={1.3} step={0.05} value={rate} onChange={(e) => setRate(Number(e.target.value))} />
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-3"
                  onClick={() => speaker.speak(t("landing.title"), { language: localeFor(language) === "ar" ? language : "en", voiceURI: voiceURI || undefined, rate })}
                  disabled={languageVoices.length === 0}
                >
                  <Volume2 size={14} aria-hidden /> {t("interview.live.repeat")}
                </Button>
              </Panel>
            )}

            {error && <Alert>{error}</Alert>}
            <Button type="submit" size="lg" loading={starting} disabled={!jobId}>
              {starting ? t("interview.setup.starting") : t("interview.setup.start")}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
