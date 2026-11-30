"use client";

import { ArrowRight, Mic, MicOff, Plus, Send, Trash2, Volume2, VolumeX } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";

import { Avatar, LevelMeter, type AvatarState } from "@/components/avatar";
import { useCapabilities } from "@/components/providers";
import { Alert, Button, ConfirmDialog, LoadingState, PageHeader, Panel, SelectField, cn, useToast } from "@/components/ui";
import { localeFor, useI18n, type MessageKey } from "@/i18n";
import { api, ApiError, type AiLanguage, type AssistantAction, type AssistantMessage, type Conversation, type ConversationSummary } from "@/lib/api";
import { useRecorder, useSpeaker, voiceInputSupported } from "@/lib/voice";

const SUGGESTIONS: MessageKey[] = ["assistant.suggestions.report", "assistant.suggestions.gaps", "assistant.suggestions.jobs", "assistant.suggestions.roadmap", "assistant.suggestions.start"];

export function AssistantView() {
  const { t, locale, formatRelative, dir } = useI18n();
  const { notify } = useToast();
  const caps = useCapabilities();
  const router = useRouter();
  const speaker = useSpeaker();
  const [conversations, setConversations] = useState<ConversationSummary[] | null>(null);
  const [active, setActive] = useState<Conversation | null>(null);
  const [language, setLanguage] = useState<AiLanguage>(locale === "ar" ? "ar" : "en");
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [speak, setSpeak] = useState(false);
  const [pending, setPending] = useState<AssistantAction | null>(null);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const localCounter = useRef(0);
  const sttAvailable = (caps?.speech.stt.available ?? true) && voiceInputSupported();

  const openConversation = useCallback(
    (id: string) =>
      api
        .getConversation(id)
        .then((c) => {
          setActive(c);
          setLanguage(c.language);
        })
        .catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric"))),
    [t],
  );

  useEffect(() => {
    api
      .listConversations()
      .then((list) => {
        setConversations(list);
        if (list[0]) void openConversation(list[0].id);
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
    api.getProfile().then((p) => p.preferred_language && setLanguage(p.preferred_language)).catch(() => undefined);
  }, [openConversation, t]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [active?.messages.length]);

  async function ensureConversation(): Promise<Conversation> {
    if (active) return active;
    const created = await api.createConversation(language);
    setActive(created);
    setConversations((list) => [created, ...(list ?? [])]);
    return created;
  }

  async function send(text: string) {
    const content = text.trim();
    if (!content || sending) return;
    setSending(true);
    setError(null);
    setDraft("");
    try {
      const conv = await ensureConversation();
      localCounter.current += 1;
      const optimistic: AssistantMessage = { id: `local-${localCounter.current}`, role: "user", content, actions: [], provider: null, created_at: "" };
      setActive((c) => (c ? { ...c, messages: [...c.messages, optimistic] } : c));
      const { user_message, assistant_message } = await api.sendMessage(conv.id, { content, page: "/assistant", language });
      setActive((c) => (c ? { ...c, messages: [...c.messages.filter((m) => m.id !== optimistic.id), user_message, assistant_message] } : c));
      setConversations((list) => (list ?? []).map((s) => (s.id === conv.id ? { ...s, title: s.title === t("assistant.newConversation") || s.title === "New conversation" ? content.slice(0, 80) : s.title, updated_at: assistant_message.created_at } : s)));
      if (speak) speaker.speak(assistant_message.content, { language });
    } catch (e) {
      setDraft(content);
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setSending(false);
    }
  }

  const recorder = useRecorder({
    onComplete: async (audio) => {
      setTranscribing(true);
      try {
        const result = await api.transcribe(audio, language);
        if (result.text.trim()) await send(result.text);
      } catch (e) {
        notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
      } finally {
        setTranscribing(false);
      }
    },
  });

  function runAction(action: AssistantAction) {
    if (action.confirm) setPending(action);
    else router.push(action.href);
  }

  async function remove(id: string) {
    try {
      await api.deleteConversation(id);
      setConversations((list) => (list ?? []).filter((c) => c.id !== id));
      if (active?.id === id) setActive(null);
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    }
  }

  function onSubmit(event: FormEvent) {
    event.preventDefault();
    void send(draft);
  }

  const state: AvatarState = speaker.speaking ? "speaking" : recorder.state === "recording" ? "listening" : transcribing ? "transcribing" : sending ? "thinking" : "idle";
  const basic = caps && !caps.ai.generative;

  return (
    <div className="flex flex-col gap-6">
      <PageHeader eyebrow={t("assistant.eyebrow")} title={t("assistant.title")} description={t("assistant.subtitle")} />
      {basic && <Alert tone="info">{t("assistant.basicMode")}</Alert>}
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-6 lg:grid-cols-[16rem_minmax(0,1fr)]">
        <Panel className="h-fit p-3">
          <Button className="w-full" variant="outline" size="sm" onClick={() => setActive(null)}>
            <Plus size={14} aria-hidden /> {t("assistant.newConversation")}
          </Button>
          <p className="mt-4 px-1 font-mono text-[10px] font-bold uppercase text-muted-foreground">{t("assistant.conversations")}</p>
          {conversations === null ? (
            <LoadingState label={t("common.loading")} className="py-6" />
          ) : conversations.length === 0 ? (
            <p className="px-1 py-3 text-xs text-muted-foreground">{t("assistant.noConversations")}</p>
          ) : (
            <ul className="mt-2 space-y-1">
              {conversations.map((c) => (
                <li key={c.id} className={cn("group flex items-center gap-1 rounded-md", active?.id === c.id ? "bg-primary-soft" : "hover:bg-accent")}>
                  <button type="button" onClick={() => openConversation(c.id)} className="min-w-0 flex-1 px-2 py-2 text-start">
                    <span className={cn("block truncate text-sm", active?.id === c.id && "font-semibold text-primary")} dir="auto">{c.title}</span>
                    <span className="block text-[11px] text-muted-foreground">{formatRelative(c.updated_at)}</span>
                  </button>
                  <button type="button" aria-label={t("assistant.deleteConversation")} onClick={() => remove(c.id)} className="me-1 rounded-sm p-1 text-muted-foreground opacity-60 hover:text-destructive group-hover:opacity-100">
                    <Trash2 size={13} aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Panel>

        <Panel className="flex min-h-[32rem] flex-col p-0">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-3">
            <div className="flex items-center gap-3">
              <Avatar state={state} level={state === "speaking" ? speaker.level : recorder.level} size={64} />
            </div>
            <div className="flex items-center gap-2">
              <SelectField
                label={<span className="sr-only">{t("assistant.language")}</span>}
                value={language}
                onChange={(e) => setLanguage(e.target.value as AiLanguage)}
                options={(["en", "ar", "ar-EG"] as const).map((l) => ({ value: l, label: t(`options.languages.${l}` as MessageKey) }))}
                className="w-44"
              />
              <Button variant={speak ? "default" : "outline"} size="icon" onClick={() => { setSpeak((s) => !s); speaker.cancel(); }} aria-pressed={speak} aria-label={t("assistant.speakReplies")} title={t("assistant.speakReplies")}>
                {speak ? <Volume2 size={16} aria-hidden /> : <VolumeX size={16} aria-hidden />}
              </Button>
            </div>
          </div>

          <div className="flex-1 space-y-4 overflow-y-auto px-5 py-5" aria-live="polite">
            {(!active || active.messages.length === 0) && (
              <div className="flex flex-col items-center gap-4 py-8 text-center">
                <p className="text-sm text-muted-foreground">{t("assistant.subtitle")}</p>
                <ul className="flex max-w-xl flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((key) => (
                    <li key={key}>
                      <button type="button" onClick={() => send(t(key))} className="rounded-full border border-border bg-card px-3 py-1.5 text-xs hover:border-primary hover:bg-primary-soft">
                        {t(key)}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {active?.messages.map((m) => (
              <div key={m.id} className={cn("flex", m.role === "user" ? "justify-end" : "justify-start")}>
                <div className={cn("max-w-[85%] rounded-lg px-4 py-3 text-sm", m.role === "user" ? "bg-primary text-primary-foreground" : "border border-border bg-muted/50")}>
                  <p className="prose-intervo" dir="auto">{m.content}</p>
                  {m.actions.length > 0 && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {m.actions.map((a, i) => (
                        <Button key={i} size="sm" variant="outline" onClick={() => runAction(a)}>
                          {a.label} <ArrowRight size={13} aria-hidden className={dir === "rtl" ? "-scale-x-100" : ""} />
                        </Button>
                      ))}
                    </div>
                  )}
                  {m.role === "assistant" && m.provider && (
                    <p className="mt-2 font-mono text-[10px] uppercase text-muted-foreground">{m.provider === "rules" ? t("common.rulesMode") : m.provider.replace(/^ollama:/, "")}</p>
                  )}
                </div>
              </div>
            ))}
            {sending && (
              <div className="flex justify-start">
                <div className="rounded-lg border border-border bg-muted/50 px-4 py-3 text-sm text-muted-foreground">{t("assistant.sending")}</div>
              </div>
            )}
            <div ref={endRef} />
          </div>

          <form onSubmit={onSubmit} className="flex items-end gap-2 border-t border-border p-4">
            <label className="sr-only" htmlFor="assistant-input">{t("assistant.placeholder")}</label>
            <textarea
              id="assistant-input"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void send(draft);
                }
              }}
              rows={2}
              maxLength={2000}
              dir="auto"
              placeholder={t("assistant.placeholder")}
              lang={localeFor(language)}
              className="min-h-11 flex-1 resize-none rounded-md border border-input bg-card px-3 py-2 text-sm"
            />
            {sttAvailable && (
              <Button
                variant={recorder.state === "recording" ? "destructive" : "outline"}
                size="icon"
                onClick={() => (recorder.state === "recording" ? recorder.stop() : (speaker.cancel(), void recorder.start()))}
                aria-label={recorder.state === "recording" ? t("assistant.stopVoice") : t("assistant.voiceInput")}
                title={recorder.state === "recording" ? t("assistant.stopVoice") : t("assistant.voiceInput")}
                loading={transcribing}
              >
                {recorder.state === "recording" ? <MicOff size={16} aria-hidden /> : <Mic size={16} aria-hidden />}
              </Button>
            )}
            {recorder.state === "recording" && <LevelMeter level={recorder.level} active />}
            <Button type="submit" loading={sending} disabled={!draft.trim()}>
              <Send size={15} aria-hidden className={dir === "rtl" ? "-scale-x-100" : ""} /> {t("assistant.send")}
            </Button>
          </form>
        </Panel>
      </div>

      <ConfirmDialog
        open={!!pending}
        title={t("assistant.confirmTitle")}
        message={t("assistant.confirmText", { label: pending?.label ?? "" })}
        confirmLabel={t("common.continue")}
        cancelLabel={t("common.cancel")}
        onCancel={() => setPending(null)}
        onConfirm={() => {
          const href = pending?.href;
          setPending(null);
          if (href) router.push(href);
        }}
      />
    </div>
  );
}
