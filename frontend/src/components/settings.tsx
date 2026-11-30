"use client";

import { Cpu, Languages, Lock, Mic, TriangleAlert, UserRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { RequireAuth, useAuth } from "@/components/auth";
import { useCapabilities } from "@/components/providers";
import { Alert, Badge, Button, Checkbox, LoadingState, PageHeader, Panel, PanelTitle, SelectField, StatusDot, TextField, useToast } from "@/components/ui";
import { LOCALES, localeFor, useI18n, type Locale } from "@/i18n";
import { api, ApiError, type AiLanguage, type Profile, type Seniority } from "@/lib/api";
import { validateNewPassword } from "@/lib/validation";

function ProfilePanel() {
  const { t, tx } = useI18n();
  const { notify } = useToast();
  const { refresh } = useAuth();
  const [profile, setProfile] = useState<Profile | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.getProfile().then(setProfile).catch((e) => setError(e instanceof ApiError ? e.message : t("common.errorGeneric")));
  }, [t]);
  if (!profile) return error ? <Alert>{error}</Alert> : <LoadingState label={t("common.loading")} />;

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!profile) return;
    setSaving(true);
    setError(null);
    try {
      setProfile(await api.updateProfile({ display_name: profile.display_name, target_role: profile.target_role || null, seniority: profile.seniority }));
      await refresh();
      notify(t("common.saved"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Panel>
      <PanelTitle icon={<UserRound size={14} />}>{t("settings.profileTitle")}</PanelTitle>
      <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
        <TextField label={t("settings.displayName")} value={profile.display_name} maxLength={100} onChange={(e) => setProfile({ ...profile, display_name: e.target.value })} />
        <TextField label={t("settings.targetRole")} value={profile.target_role ?? ""} maxLength={150} onChange={(e) => setProfile({ ...profile, target_role: e.target.value })} />
        <SelectField
          label={t("settings.seniority")}
          value={profile.seniority ?? ""}
          onChange={(e) => setProfile({ ...profile, seniority: (e.target.value || null) as Seniority | null })}
          options={[{ value: "", label: "—" }, ...(["intern", "junior", "mid", "senior", "lead"] as const).map((s) => ({ value: s, label: tx(`options.seniority.${s}`) }))]}
        />
        {error && <Alert className="sm:col-span-2">{error}</Alert>}
        <div className="sm:col-span-2">
          <Button type="submit" loading={saving}>{t("common.save")}</Button>
        </div>
      </form>
    </Panel>
  );
}

function LanguagePanel() {
  const { t, tx, locale, setLocale } = useI18n();
  const { notify } = useToast();
  const [aiLanguage, setAiLanguage] = useState<AiLanguage>("en");
  useEffect(() => {
    api.getProfile().then((p) => p.preferred_language && setAiLanguage(p.preferred_language)).catch(() => undefined);
  }, []);
  async function saveAi(next: AiLanguage) {
    setAiLanguage(next);
    try {
      await api.updateLanguage(next);
      notify(t("common.saved"));
    } catch (e) {
      notify(e instanceof ApiError ? e.message : t("common.errorGeneric"), "danger");
    }
  }
  return (
    <Panel>
      <PanelTitle icon={<Languages size={14} />}>{t("settings.languageTitle")}</PanelTitle>
      <p className="mb-4 text-sm text-muted-foreground">{t("settings.languageHint")}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <SelectField
          label={t("settings.interfaceLanguage")}
          value={locale}
          onChange={(e) => {
            const next = e.target.value as Locale;
            setLocale(next);
            if (localeFor(aiLanguage) !== next) void saveAi(next === "ar" ? "ar" : "en");
          }}
          options={LOCALES.map((l) => ({ value: l.code, label: l.label }))}
        />
        <SelectField
          label={t("settings.aiLanguage")}
          value={aiLanguage}
          onChange={(e) => saveAi(e.target.value as AiLanguage)}
          options={(["en", "ar", "ar-EG"] as const).map((l) => ({ value: l, label: tx(`options.languages.${l}`) }))}
        />
      </div>
    </Panel>
  );
}

function CapabilitiesPanel() {
  const { t } = useI18n();
  const caps = useCapabilities();
  if (!caps) return null;
  return (
    <Panel>
      <PanelTitle icon={<Cpu size={14} />}>{t("settings.aiStatus")}</PanelTitle>
      <ul className="space-y-2 text-sm">
        <li className="flex items-center justify-between gap-2">
          <StatusDot tone={caps.ai.generative ? "success" : "warning"} label={caps.ai.generative ? t("common.aiOn", { name: caps.ai.provider.replace(/^ollama:/, "") }) : t("common.aiOff")} />
        </li>
        <li className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
            <Mic size={13} aria-hidden /> STT
          </span>
          <Badge tone={caps.speech.stt.available ? "success" : "warning"}>{caps.speech.stt.available ? caps.speech.stt.engine : t("common.notAvailable")}</Badge>
        </li>
        <li className="flex items-center justify-between gap-2">
          <span className="text-xs text-muted-foreground">TTS</span>
          <Badge>{caps.speech.tts.provider}</Badge>
        </li>
      </ul>
    </Panel>
  );
}

function PasswordPanel() {
  const { t, locale } = useI18n();
  const { notify } = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const problem = validateNewPassword(next);
    if (problem) return setError(locale === "ar" ? t("auth.errors.passwordShort") : problem);
    setSaving(true);
    setError(null);
    try {
      await api.changePassword(current, next);
      setCurrent("");
      setNext("");
      notify(t("settings.passwordChanged"));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
    } finally {
      setSaving(false);
    }
  }
  return (
    <Panel>
      <PanelTitle icon={<Lock size={14} />}>{t("settings.passwordTitle")}</PanelTitle>
      <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
        <TextField label={t("settings.currentPassword")} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <TextField label={t("settings.newPassword")} type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} hint={t("auth.passwordHint")} />
        {error && <Alert className="sm:col-span-2">{error}</Alert>}
        <div className="sm:col-span-2">
          <Button type="submit" loading={saving} disabled={!current || !next}>{t("settings.changePassword")}</Button>
        </div>
      </form>
    </Panel>
  );
}

function DangerPanel() {
  const { t } = useI18n();
  const { signOutTo } = useAuth();
  const [password, setPassword] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setDeleting(true);
    setError(null);
    try {
      await api.deleteAccount(password);
      signOutTo("/");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t("common.errorGeneric"));
      setDeleting(false);
    }
  }
  return (
    <Panel className="border-destructive/30">
      <PanelTitle icon={<TriangleAlert size={14} />}>{t("settings.dangerTitle")}</PanelTitle>
      <p className="mb-4 text-sm text-muted-foreground">{t("settings.dangerText")}</p>
      <form onSubmit={onSubmit} className="grid gap-4 sm:grid-cols-2">
        <TextField label={t("settings.confirmPassword")} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <Checkbox className="self-end" label={t("settings.understand")} checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} />
        {error && <Alert className="sm:col-span-2">{error}</Alert>}
        <div className="sm:col-span-2">
          <Button type="submit" variant="destructive" disabled={!confirmed || !password} loading={deleting}>{t("settings.deleteAccount")}</Button>
        </div>
      </form>
    </Panel>
  );
}

export function SettingsView() {
  const { t } = useI18n();
  return (
    <RequireAuth>
      {() => (
        <div className="flex flex-col gap-6">
          <PageHeader eyebrow={t("settings.eyebrow")} title={t("settings.title")} />
          <div className="grid gap-6 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
            <div className="flex min-w-0 flex-col gap-6">
              <ProfilePanel />
              <LanguagePanel />
              <PasswordPanel />
              <DangerPanel />
            </div>
            <CapabilitiesPanel />
          </div>
        </div>
      )}
    </RequireAuth>
  );
}
