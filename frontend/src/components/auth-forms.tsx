"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth";
import { Logo } from "@/components/logo";
import { Alert, Button, Panel, TextField } from "@/components/ui";
import { useI18n, type MessageKey } from "@/i18n";
import { api, ApiError } from "@/lib/api";
import { validateEmail, validateRegistration, type FieldErrors } from "@/lib/validation";

function useRedirectIfLoggedIn() {
  const { user, loading } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading && user) router.replace("/dashboard");
  }, [loading, user, router]);
}

/** Validation messages are English (and tested); in Arabic, show the translated equivalent. */
function useLocalisedErrors() {
  const { locale, t } = useI18n();
  const keys: Record<string, MessageKey> = {
    display_name: "auth.errors.nameRequired",
    email: "auth.errors.emailInvalid",
    password: "auth.errors.passwordShort",
  };
  return (errors: FieldErrors): FieldErrors =>
    locale === "en" ? errors : Object.fromEntries(Object.entries(errors).map(([k, v]) => [k, keys[k] ? t(keys[k]) : v]));
}

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

function AuthCard({ title, subtitle, children, footer }: { title: string; subtitle: string; children: React.ReactNode; footer: React.ReactNode }) {
  return (
    <div className="mx-auto w-full max-w-md py-6">
      <Panel className="p-7 shadow-workspace">
        <Logo size={36} className="mb-6" />
        <h1 className="font-serif text-2xl font-medium">{title}</h1>
        <p className="mt-1 text-sm text-muted-foreground">{subtitle}</p>
        <div className="mt-6">{children}</div>
      </Panel>
      <p className="mt-4 text-center text-sm text-muted-foreground">{footer}</p>
    </div>
  );
}

export function LoginForm() {
  useRedirectIfLoggedIn();
  const router = useRouter();
  const { setUser } = useAuth();
  const { t } = useI18n();
  const localise = useLocalisedErrors();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next = localise(
      Object.fromEntries(
        Object.entries({ email: validateEmail(email), password: password ? undefined : t("auth.errors.passwordRequired") }).filter(([, v]) => v),
      ),
    );
    setErrors(next);
    setFormError(null);
    if (Object.keys(next).length) return;
    setSubmitting(true);
    try {
      setUser(await api.login(email.trim(), password));
      router.push("/dashboard");
    } catch (error) {
      setFormError(errorMessage(error, t("common.errorGeneric")));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title={t("auth.loginTitle")}
      subtitle={t("auth.loginSubtitle")}
      footer={
        <>
          {t("auth.noAccount")}{" "}
          <Link href="/register" className="font-semibold text-primary hover:underline">
            {t("nav.signup")}
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {formError && <Alert>{formError}</Alert>}
        <TextField label={t("auth.email")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} dir="ltr" />
        <TextField label={t("auth.password")} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} error={errors.password} />
        <Button type="submit" loading={submitting} size="lg">
          {submitting ? t("auth.loggingIn") : t("auth.logIn")}
        </Button>
      </form>
    </AuthCard>
  );
}

export function RegisterForm() {
  useRedirectIfLoggedIn();
  const router = useRouter();
  const { setUser } = useAuth();
  const { t } = useI18n();
  const localise = useLocalisedErrors();
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    const next = localise(validateRegistration({ email, password, displayName }));
    setErrors(next);
    setFormError(null);
    if (Object.keys(next).length) return;
    setSubmitting(true);
    try {
      setUser(await api.register(email.trim(), password, displayName.trim()));
      router.push("/dashboard");
    } catch (error) {
      if (error instanceof ApiError && Object.keys(error.fieldErrors).length) setErrors(error.fieldErrors);
      setFormError(errorMessage(error, t("common.errorGeneric")));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthCard
      title={t("auth.registerTitle")}
      subtitle={t("auth.registerSubtitle")}
      footer={
        <>
          {t("auth.haveAccount")}{" "}
          <Link href="/login" className="font-semibold text-primary hover:underline">
            {t("nav.login")}
          </Link>
        </>
      }
    >
      <form onSubmit={onSubmit} noValidate className="flex flex-col gap-4">
        {formError && <Alert>{formError}</Alert>}
        <TextField label={t("auth.name")} autoComplete="name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} error={errors.display_name} />
        <TextField label={t("auth.email")} type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} error={errors.email} dir="ltr" />
        <TextField
          label={t("auth.password")}
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          error={errors.password}
          hint={t("auth.passwordHint")}
        />
        <Button type="submit" loading={submitting} size="lg">
          {submitting ? t("auth.creating") : t("auth.createAccount")}
        </Button>
      </form>
    </AuthCard>
  );
}
