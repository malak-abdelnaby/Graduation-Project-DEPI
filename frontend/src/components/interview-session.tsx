"use client";

import { Clock, Keyboard, Mic, MicOff, Pause, Play, Repeat, Send, Square, Volume2, VolumeX, Wifi, WifiOff } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import { Avatar, LevelMeter, type AvatarState } from "@/components/avatar";
import { readVoicePrefs } from "@/components/interview-setup";
import { useCapabilities } from "@/components/providers";
import { Alert, Badge, Button, ConfirmDialog, EmptyState, LinkButton, LoadingState, Panel, ProgressBar, TextArea, cn } from "@/components/ui";
import { useI18n } from "@/i18n";
import { api, ApiError, type Interview, type InterviewQuestion } from "@/lib/api";
import { useRecorder, useSpeaker, voiceInputSupported } from "@/lib/voice";

const MAX_ANSWER = 5000;

// ---- small browser-storage helpers (they must never break the page) ----

function readStorage(store: "local" | "session", key: string): string | null {
  try {
    return (store === "local" ? window.localStorage : window.sessionStorage).getItem(key);
  } catch {
    return null;
  }
}

function writeStorage(store: "local" | "session", key: string, value: string | null): void {
  try {
    const s = store === "local" ? window.localStorage : window.sessionStorage;
    if (value === null) s.removeItem(key);
    else s.setItem(key, value);
  } catch {
    // Storage can be unavailable (private mode, blocked). Drafts just won't be saved.
  }
}

function randomKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) return crypto.randomUUID();
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

/**
 * One idempotency key per question, kept until the answer is accepted. If the network
 * fails and the user presses Submit again, the same key is sent, so the server can tell
 * it's a retry and never stores the answer twice.
 */
function idempotencyKeyFor(questionId: string): string {
  const storageKey = `intervo:idem:${questionId}`;
  const existing = readStorage("session", storageKey);
  if (existing) return existing;
  const key = randomKey();
  writeStorage("session", storageKey, key);
  return key;
}

function useOnline(): boolean {
  const [online, setOnline] = useState(true);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => {
      window.removeEventListener("online", update);
      window.removeEventListener("offline", update);
    };
  }, []);
  return online;
}

function useClock(interview: Interview | null): { label: string; remainingMs: number | null } {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  if (!interview?.started_at) return { label: "0:00", remainingMs: null };
  const fmt = (ms: number) => {
    const s = Math.max(0, Math.floor(ms / 1000));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };
  if (interview.deadline) {
    const remaining = new Date(interview.deadline).getTime() - now;
    return { label: fmt(remaining), remainingMs: remaining };
  }
  return { label: fmt(now - new Date(interview.started_at).getTime()), remainingMs: null };
}

function QuestionHeader({ question }: { question: InterviewQuestion }) {
  const { t, tx } = useI18n();
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="font-mono text-[11px] font-bold uppercase tracking-wide text-primary">{t("interview.live.question", { number: question.number })}</span>
      <Badge tone={question.kind === "follow_up" ? "warning" : "primary"}>
        {question.kind === "follow_up" ? t("interview.live.followUp") : tx(`questionTypes.${question.question_type}`, undefined, question.question_type)}
      </Badge>
      {question.competencies.slice(0, 2).map((c) => (
        <Badge key={c}>{tx(`competencies.${c}`, undefined, c)}</Badge>
      ))}
    </div>
  );
}

function Transcript({ interview }: { interview: Interview }) {
  const { t } = useI18n();
  const intro = interview.conversation.find((c) => c.kind === "intro");
  const answered = interview.questions.filter((q) => q.answer);
  if (!intro && answered.length === 0) return null;
  return (
    <ol className="space-y-3" aria-label={t("interview.live.interviewer")}>
      {intro && (
        <li className="rounded-lg border border-border bg-muted/40 p-3 text-sm">
          <span className="font-mono text-[10px] font-bold uppercase text-primary">{t("interview.live.interviewer")}</span>
          <p className="mt-1">{intro.text}</p>
        </li>
      )}
      {answered.map((q) => (
        <li key={q.id} className="space-y-2">
          <div className="rounded-lg border border-border bg-muted/40 p-3 text-sm">
            <span className="font-mono text-[10px] font-bold uppercase text-primary">{t("interview.live.interviewer")}</span>
            {q.preface && <p className="mt-1 text-muted-foreground">{q.preface}</p>}
            <p className="mt-1 font-medium">{q.text}</p>
          </div>
          <div className="ms-6 rounded-lg border border-primary/20 bg-primary-soft p-3 text-sm">
            <span className="flex items-center gap-1.5 font-mono text-[10px] font-bold uppercase text-muted-foreground">
              {t("interview.live.you")} {q.answer?.input_mode === "voice" && <Mic size={11} aria-hidden />}
            </span>
            <p className="mt-1 whitespace-pre-wrap">{q.answer?.text}</p>
          </div>
        </li>
      ))}
    </ol>
  );
}

function CompletedView({ interview }: { interview: Interview }) {
  const { t } = useI18n();
  const closing = interview.conversation.find((c) => c.kind === "closing");
  return (
    <Panel className="mx-auto max-w-2xl p-8 text-center">
      <Avatar state="idle" size={120} />
      <h2 className="mt-4 font-serif text-2xl font-medium">{t("interview.live.completeTitle")}</h2>
      {closing && <p className="mt-2 text-sm text-muted-foreground">{closing.text}</p>}
      <p className="mt-2 text-sm text-muted-foreground">{t("interview.live.completeText")}</p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        <LinkButton href={`/interviews/${interview.id}/report`}>{t("interview.live.viewReport")}</LinkButton>
        <LinkButton href="/interviews" variant="outline">
          {t("interview.live.backToList")}
        </LinkButton>
      </div>
    </Panel>
  );
}

export function InterviewSession() {
  const { id } = useParams<{ id: string }>();
  const { t, tx, dir } = useI18n();
  const caps = useCapabilities();
  const online = useOnline();
  const speaker = useSpeaker();
  const [interview, setInterview] = useState<Interview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [answer, setAnswer] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [inputMode, setInputMode] = useState<"text" | "voice">("text");
  const [answerSource, setAnswerSource] = useState<"text" | "voice">("text");
  const [muted, setMuted] = useState(false);
  const [paused, setPaused] = useState(false);
  const [confirmEnd, setConfirmEnd] = useState(false);
  const [ending, setEnding] = useState(false);
  const spoken = useRef<Set<string>>(new Set());
  const voicePrefs = useRef(readVoicePrefs());
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const clock = useClock(interview);

  const current = interview?.current_question ?? null;
  const voiceMode = interview?.mode === "voice";
  const sttAvailable = caps ? caps.speech.stt.available : true;

  const load = useCallback(() => {
    api
      .getInterview(id)
      .then((data) => {
        setInterview(data);
        setInputMode(data.mode === "voice" && voiceInputSupported() ? "voice" : "text");
      })
      .catch((e) => setLoadError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [id, t]);
  useEffect(load, [load]);

  // Restore an unsent draft when a new question appears (state adjusted during render,
  // the React-recommended alternative to syncing in an effect).
  const [draftFor, setDraftFor] = useState<string | null>(null);
  if (current && current.id !== draftFor) {
    setDraftFor(current.id);
    setAnswer(readStorage("local", `intervo:draft:${current.id}`) ?? "");
    setAnswerSource("text");
  }

  useEffect(() => {
    if (current && answer) writeStorage("local", `intervo:draft:${current.id}`, answer);
  }, [answer, current]);

  const recorder = useRecorder({
    onComplete: async (audio) => {
      if (!interview || !current) return;
      setTranscribing(true);
      setError(null);
      try {
        const result = await api.transcribeAnswer(interview.id, current.id, audio);
        setAnswer((prev) => (prev.trim() ? `${prev.trim()} ${result.text}` : result.text));
        setAnswerSource("voice");
        window.setTimeout(() => textareaRef.current?.focus(), 0);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      } finally {
        setTranscribing(false);
      }
    },
  });

  // Speak the intro (first question only), the interviewer's preface and the question.
  const speakCurrent = useCallback(
    (force = false) => {
      if (!interview || !current || muted || paused) return;
      if (!force && spoken.current.has(current.id)) return;
      spoken.current.add(current.id);
      const intro = interview.progress.main_answered === 0 && current.number === 1 ? interview.conversation.find((c) => c.kind === "intro")?.text : null;
      const text = [intro, current.preface, current.text].filter(Boolean).join(" ");
      speaker.speak(text, {
        language: interview.language,
        voiceURI: voicePrefs.current.voiceURI,
        rate: voicePrefs.current.rate,
        onEnd: () => {
          // In voice mode, listening starts by itself once the interviewer has finished.
          if (inputMode === "voice" && sttAvailable && !answer.trim()) void recorder.start();
        },
      });
    },
    [interview, current, muted, paused, speaker, inputMode, sttAvailable, answer, recorder],
  );

  useEffect(() => {
    if (voiceMode && current) speakCurrent();
  }, [voiceMode, current?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!interview || !current || !answer.trim() || submitting) return;
    if (recorder.state === "recording") recorder.stop();
    setSubmitting(true);
    setError(null);
    try {
      const next = await api.submitAnswer(interview.id, current.id, answer.trim(), idempotencyKeyFor(current.id), answerSource);
      writeStorage("local", `intervo:draft:${current.id}`, null);
      writeStorage("session", `intervo:idem:${current.id}`, null);
      setAnswer("");
      setInterview(next);
    } catch (e) {
      if (e instanceof ApiError && e.code === "already_answered") load();
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setSubmitting(false);
    }
  }

  async function endInterview() {
    if (!interview) return;
    setEnding(true);
    speaker.cancel();
    if (recorder.state === "recording") recorder.stop();
    try {
      setInterview(await api.finishInterview(interview.id));
      setConfirmEnd(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setEnding(false);
    }
  }

  function togglePause() {
    if (paused) {
      setPaused(false);
      if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.resume();
    } else {
      setPaused(true);
      if (typeof window !== "undefined" && "speechSynthesis" in window) window.speechSynthesis.pause();
      if (recorder.state === "recording") recorder.stop();
    }
  }

  const avatarState: AvatarState = paused
    ? "paused"
    : speaker.speaking
      ? "speaking"
      : recorder.state === "recording"
        ? "listening"
        : transcribing
          ? "transcribing"
          : submitting
            ? "thinking"
            : "idle";
  const avatarLevel = avatarState === "speaking" ? speaker.level : recorder.level;

  const micMessage = useMemo(() => {
    if (recorder.state === "denied") return t("interview.live.micDenied");
    if (recorder.state === "unsupported") return t("interview.live.micUnavailable");
    if (!sttAvailable && voiceMode) return t("interview.live.sttUnavailable");
    return null;
  }, [recorder.state, sttAvailable, voiceMode, t]);

  if (loadError) return <Alert>{loadError}</Alert>;
  if (!interview) return <LoadingState label={t("common.loading")} />;
  if (interview.status === "completed") return <CompletedView interview={interview} />;
  if (interview.status === "abandoned")
    return <EmptyState title={t("interview.live.abandoned")} action={<LinkButton href="/interviews/new">{t("interview.new")}</LinkButton>} />;
  if (interview.status === "draft" || !current)
    return (
      <EmptyState
        title={interview.job_title}
        action={
          <Button
            onClick={() => api.startInterview(interview.id).then(setInterview).catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")))}
          >
            {t("interview.setup.start")}
          </Button>
        }
      >
        {error}
      </EmptyState>
    );

  const { main_answered, main_total } = interview.progress;
  const lowTime = clock.remainingMs !== null && clock.remainingMs < 60_000;
  return (
    <div className="flex flex-col gap-5">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="min-w-0">
          <p className="font-mono text-[11px] font-bold uppercase tracking-wide text-primary">
            {tx(`interview.type.${interview.interview_type}`)} · {tx(`interview.mode.${interview.mode}`)} · {tx(`options.languages.${interview.language}`)}
          </p>
          <h1 className="font-serif text-2xl font-medium">{interview.job_title}</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={interview.interviewer === "ai" ? "primary" : "neutral"}>
            {interview.interviewer === "ai" ? t("interview.live.aiInterviewer") : t("interview.live.rulesInterviewer")}
          </Badge>
          <span
            className={cn("inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 font-mono text-sm tabular-nums", lowTime ? "border-destructive/40 text-destructive" : "border-border")}
            aria-label={interview.deadline ? t("interview.live.timeLeft") : undefined}
            role="timer"
          >
            <Clock size={14} aria-hidden /> {clock.label}
          </span>
          <span className="inline-flex items-center gap-1 text-xs text-muted-foreground" role="status">
            {online ? <Wifi size={14} aria-hidden className="text-success" /> : <WifiOff size={14} aria-hidden className="text-destructive" />}
            {online ? t("interview.live.online") : t("interview.live.offline")}
          </span>
        </div>
      </header>

      <ProgressBar value={main_answered} max={Math.max(main_total, 1)} label={t("interview.live.progress", { answered: main_answered, total: main_total })} />
      <p className="-mt-3 text-xs text-muted-foreground">{t("interview.live.progress", { answered: main_answered, total: main_total })}</p>
      {interview.translation === "partial" && <Alert tone="info">{t("interview.live.translationPartial")}</Alert>}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <Panel className="flex flex-col items-center gap-4 lg:sticky lg:top-24 lg:self-start">
          <Avatar state={avatarState} level={avatarLevel} size={168} />
          <div className="flex flex-wrap justify-center gap-2">
            {voiceMode && (
              <>
                <Button variant="outline" size="icon" onClick={() => { setMuted((m) => !m); speaker.cancel(); }} aria-label={muted ? t("interview.live.unmute") : t("interview.live.mute")} title={muted ? t("interview.live.unmute") : t("interview.live.mute")}>
                  {muted ? <VolumeX size={17} aria-hidden /> : <Volume2 size={17} aria-hidden />}
                </Button>
                <Button variant="outline" size="icon" onClick={() => speakCurrent(true)} disabled={muted || paused} aria-label={t("interview.live.repeat")} title={t("interview.live.repeat")}>
                  <Repeat size={17} aria-hidden />
                </Button>
              </>
            )}
            <Button variant="outline" size="icon" onClick={togglePause} aria-label={paused ? t("interview.live.resume") : t("interview.live.pause")} title={paused ? t("interview.live.resume") : t("interview.live.pause")}>
              {paused ? <Play size={17} aria-hidden /> : <Pause size={17} aria-hidden />}
            </Button>
          </div>
          <Button variant="outline" className="w-full text-destructive" onClick={() => setConfirmEnd(true)}>
            <Square size={15} aria-hidden /> {t("interview.live.end")}
          </Button>
          <p className="text-center text-xs text-muted-foreground">{t("interview.live.resumeHint")}</p>
        </Panel>

        <div className="flex min-w-0 flex-col gap-5">
          <Panel>
            <QuestionHeader question={current} />
            {current.preface && <p className="mt-3 text-sm text-muted-foreground">{current.preface}</p>}
            <h2 className="mt-2 text-lg font-semibold leading-relaxed">{current.text}</h2>
            {current.text_en && (
              <details className="mt-2 text-xs text-muted-foreground">
                <summary className="cursor-pointer">{t("interview.live.translated")}</summary>
                <p className="mt-1" dir="ltr">{current.text_en}</p>
              </details>
            )}
            <details className="mt-2 text-xs text-muted-foreground">
              <summary className="cursor-pointer">{t("interview.live.whyQuestion")}</summary>
              <p className="mt-1">{current.selection_reason}</p>
            </details>
          </Panel>

          <Panel>
            <form onSubmit={submit} className="flex flex-col gap-3">
              {inputMode === "voice" && !micMessage && (
                <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-muted/40 p-3">
                  {recorder.state === "recording" ? (
                    <Button type="button" variant="destructive" onClick={recorder.stop}>
                      <MicOff size={16} aria-hidden /> {t("interview.live.stopRecording")}
                    </Button>
                  ) : (
                    <Button type="button" onClick={() => { speaker.cancel(); void recorder.start(); }} disabled={transcribing || submitting || paused} loading={recorder.state === "requesting" || transcribing}>
                      <Mic size={16} aria-hidden /> {answer.trim() ? t("interview.live.reRecord") : t("interview.live.record")}
                    </Button>
                  )}
                  <LevelMeter level={recorder.level} active={recorder.state === "recording"} />
                  {recorder.state === "recording" && <span className="font-mono text-xs tabular-nums text-muted-foreground">{Math.floor(recorder.elapsed / 1000)}s</span>}
                  <span className="text-xs text-muted-foreground">{transcribing ? t("interview.live.states.transcribing") : answer && answerSource === "voice" ? t("interview.live.transcriptHint") : null}</span>
                  <button type="button" onClick={() => setInputMode("text")} className="ms-auto inline-flex items-center gap-1 text-xs font-semibold text-info hover:underline">
                    <Keyboard size={13} aria-hidden /> {t("interview.live.typeInstead")}
                  </button>
                </div>
              )}
              {micMessage && voiceMode && <Alert tone="warning">{micMessage}</Alert>}
              <TextArea
                ref={textareaRef}
                label={t("interview.live.yourAnswer")}
                value={answer}
                onChange={(e) => setAnswer(e.target.value.slice(0, MAX_ANSWER))}
                rows={7}
                maxLength={MAX_ANSWER}
                dir="auto"
                hint={t("interview.live.chars", { count: answer.length, max: MAX_ANSWER })}
              />
              {error && <Alert>{error}</Alert>}
              <div className="flex flex-wrap items-center justify-between gap-2">
                {voiceMode && inputMode === "text" && voiceInputSupported() && sttAvailable ? (
                  <button type="button" onClick={() => setInputMode("voice")} className="inline-flex items-center gap-1 text-xs font-semibold text-info hover:underline">
                    <Mic size={13} aria-hidden /> {t("interview.live.speakInstead")}
                  </button>
                ) : (
                  <span className="text-xs text-muted-foreground">{answer ? t("interview.live.draftSaved") : ""}</span>
                )}
                <Button type="submit" loading={submitting} disabled={!answer.trim() || !online || transcribing}>
                  <Send size={15} aria-hidden className={dir === "rtl" ? "-scale-x-100" : ""} />
                  {submitting ? t("interview.live.submitting") : t("interview.live.submit")}
                </Button>
              </div>
            </form>
          </Panel>

          <Transcript interview={interview} />
        </div>
      </div>

      <ConfirmDialog
        open={confirmEnd}
        title={t("interview.live.end")}
        message={t("interview.live.endConfirm")}
        confirmLabel={t("interview.live.end")}
        cancelLabel={t("common.cancel")}
        destructive
        loading={ending}
        onConfirm={endInterview}
        onCancel={() => setConfirmEnd(false)}
      />
      <p className="text-center text-xs text-muted-foreground">
        <Link href="/interviews" className="hover:underline">{t("interview.live.backToList")}</Link>
      </p>
    </div>
  );
}
