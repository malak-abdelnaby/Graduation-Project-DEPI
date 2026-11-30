"use client";

/**
 * The application shell in the MarkeTrax layout: a top bar (brand tile, primary navigation
 * with an active underline, language/theme/account controls) and a workspace surface.
 * On small screens the navigation moves to its own horizontally scrollable row.
 */
import {
  BriefcaseBusiness,
  ChevronDown,
  ClipboardList,
  Globe,
  LayoutDashboard,
  LineChart,
  LogOut,
  Map as MapIcon,
  MessagesSquare,
  Moon,
  Settings,
  Sparkles,
  Sun,
  Target,
  UserRound,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useState, type ReactNode } from "react";

import { useAuth } from "@/components/auth";
import { LogoMark } from "@/components/logo";
import { useCapabilities, useTheme } from "@/components/providers";
import { buttonClass, cn } from "@/components/ui";
import { LOCALES, useI18n, type Locale, type MessageKey } from "@/i18n";
import { api } from "@/lib/api";

const NAV: { href: string; key: MessageKey; icon: typeof LayoutDashboard }[] = [
  { href: "/dashboard", key: "nav.dashboard", icon: LayoutDashboard },
  { href: "/cv", key: "nav.profile", icon: UserRound },
  { href: "/interviews", key: "nav.interviews", icon: MessagesSquare },
  { href: "/opportunities", key: "nav.opportunities", icon: BriefcaseBusiness },
  { href: "/applications", key: "nav.applications", icon: ClipboardList },
  { href: "/roadmap", key: "nav.roadmap", icon: MapIcon },
  { href: "/progress", key: "nav.progress", icon: LineChart },
  { href: "/assistant", key: "nav.assistant", icon: Sparkles },
];

function Brand({ href }: { href: string }) {
  const { t } = useI18n();
  return (
    <Link href={href} aria-label={t("nav.home")} className="group flex shrink-0 items-center gap-3 rounded-md">
      <LogoMark size={32} className="shrink-0 transition-transform group-hover:-translate-y-0.5" />
      <span>
        <strong className="block text-sm transition-colors group-hover:text-primary">{t("common.appName")}</strong>
        <span className="block text-[11px] text-muted-foreground max-sm:hidden">{t("common.tagline")}</span>
      </span>
    </Link>
  );
}

function LanguageSwitcher() {
  const { locale, setLocale, t } = useI18n();
  const { user } = useAuth();
  function change(next: Locale) {
    setLocale(next);
    if (user) {
      // Keep Egyptian Arabic if it was the saved conversation language.
      api
        .getProfile()
        .then((p) => {
          const current = p.preferred_language ?? "en";
          const language = next === "ar" ? (current.startsWith("ar") ? current : "ar") : "en";
          return language !== current ? api.updateLanguage(language) : undefined;
        })
        .catch(() => undefined);
    }
  }
  return (
    <label className="relative inline-flex items-center">
      <span className="sr-only">{t("nav.language")}</span>
      <Globe size={15} aria-hidden className="pointer-events-none absolute start-2.5 text-muted-foreground" />
      <select
        value={locale}
        onChange={(e) => change(e.target.value as Locale)}
        className="h-9 rounded-md border border-border bg-card ps-8 pe-2 text-xs font-semibold shadow-xs hover:bg-accent"
      >
        {LOCALES.map((l) => (
          <option key={l.code} value={l.code}>
            {l.label}
          </option>
        ))}
      </select>
    </label>
  );
}

function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const { t } = useI18n();
  const label = theme === "dark" ? t("nav.themeLight") : t("nav.themeDark");
  return (
    <button type="button" onClick={toggle} aria-label={label} title={label} className={buttonClass("ghost", "icon")}>
      {theme === "dark" ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
    </button>
  );
}

function AiStatus() {
  const caps = useCapabilities();
  const { t } = useI18n();
  if (!caps) return null;
  const on = caps.ai.generative;
  const label = on ? t("common.aiOn", { name: caps.ai.provider.replace(/^ollama:/, "") }) : t("common.aiOff");
  return (
    <span
      title={label}
      className={cn(
        "hidden h-9 items-center gap-2 rounded-full border px-3 text-xs font-semibold xl:inline-flex",
        on ? "border-success/35 bg-success-soft text-success" : "border-warning/35 bg-warning-soft text-warning",
      )}
    >
      <span aria-hidden className={cn("size-2 rounded-full", on ? "bg-success" : "bg-warning")} />
      <span className="max-w-40 truncate">{on ? caps.ai.provider.replace(/^ollama:/, "") : t("common.rulesMode")}</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}

function AccountMenu() {
  const { user, signOutTo } = useAuth();
  const { t } = useI18n();
  const [busy, setBusy] = useState(false);
  async function logout() {
    setBusy(true);
    try {
      await api.logout();
    } finally {
      setBusy(false);
      signOutTo("/login");
    }
  }
  if (!user) return null;
  const initial = (user.display_name || user.email).trim().charAt(0).toUpperCase();
  return (
    <details className="relative">
      <summary
        aria-label={t("nav.account")}
        className="flex h-9 list-none items-center gap-1.5 rounded-md px-1.5 hover:bg-accent [&::-webkit-details-marker]:hidden"
      >
        <span className="grid size-7 place-items-center rounded-full bg-secondary font-mono text-xs font-bold text-secondary-foreground">{initial}</span>
        <ChevronDown size={14} aria-hidden className="text-muted-foreground" />
      </summary>
      <div className="absolute end-0 top-[calc(100%+6px)] z-40 flex min-w-52 flex-col rounded-md border border-border bg-popover p-1 shadow-md">
        <p className="truncate px-3 py-2 text-xs text-muted-foreground">{user.email}</p>
        <Link href="/jobs" className="flex items-center gap-2 rounded-sm px-3 py-2 text-sm hover:bg-primary-soft hover:text-primary">
          <Target size={15} aria-hidden /> {t("nav.targets")}
        </Link>
        <Link href="/settings" className="flex items-center gap-2 rounded-sm px-3 py-2 text-sm hover:bg-primary-soft hover:text-primary">
          <Settings size={15} aria-hidden /> {t("nav.settings")}
        </Link>
        <hr className="my-1 border-border" />
        <button type="button" onClick={logout} disabled={busy} className="flex items-center gap-2 rounded-sm px-3 py-2 text-start text-sm text-destructive hover:bg-destructive/10">
          <LogOut size={15} aria-hidden /> {busy ? t("nav.loggingOut") : t("nav.logout")}
        </button>
      </div>
    </details>
  );
}

function PrimaryNavigation() {
  const pathname = usePathname();
  const { t } = useI18n();
  return (
    <nav aria-label={t("nav.main")} className="flex min-w-0 items-stretch gap-1 overflow-x-auto max-lg:order-3 max-lg:w-full max-lg:border-t max-lg:border-border">
      {NAV.map(({ href, key, icon: Icon }) => {
        const active = pathname === href || (pathname?.startsWith(`${href}/`) ?? false);
        return (
          <Link
            key={href}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "inline-flex min-h-12 shrink-0 items-center gap-2 border-b-2 px-2.5 text-xs font-semibold transition-colors",
              active ? "border-primary text-primary" : "border-transparent text-muted-foreground hover:text-foreground",
            )}
          >
            <Icon size={15} aria-hidden />
            {t(key)}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const { t } = useI18n();
  // Public pages redirect logged-in users, so login state alone picks the frame (reading
  // the path here would block prerendering of every route).
  const publicPage = !user;
  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:start-4 focus:top-4 focus:z-50 focus:rounded-md focus:bg-card focus:px-3 focus:py-2">
        {t("nav.skip")}
      </a>
      <header className="sticky top-0 z-30 border-b border-border bg-card/95 shadow-sm backdrop-blur supports-[backdrop-filter]:bg-card/85">
        <div className="mx-auto flex min-h-16 w-full max-w-[90rem] flex-wrap items-center gap-x-6 gap-y-0 px-6 max-md:px-4">
          <Brand href={user ? "/dashboard" : "/"} />
          {user && (
            <Suspense fallback={<div className="min-h-12 flex-1" />}>
              <PrimaryNavigation />
            </Suspense>
          )}
          <div className="ms-auto flex items-center gap-2 py-3">
            <AiStatus />
            <LanguageSwitcher />
            <ThemeToggle />
            {!loading && !user && (
              <>
                <Link href="/login" className={buttonClass("ghost", "sm")}>
                  {t("nav.login")}
                </Link>
                <Link href="/register" className={buttonClass("default", "sm")}>
                  {t("nav.signup")}
                </Link>
              </>
            )}
            <AccountMenu />
          </div>
        </div>
      </header>
      <main id="main" className="w-full flex-1">
        {publicPage ? (
          <div className="mx-auto w-full max-w-6xl px-6 py-10 max-md:px-4">{children}</div>
        ) : (
          <div className="mx-auto my-6 w-[calc(100%-3rem)] max-w-[90rem] rounded-xl border border-border bg-card px-7 pb-12 pt-7 shadow-workspace max-md:my-3 max-md:w-[calc(100%-1rem)] max-md:px-4 max-md:pt-5">
            {children}
          </div>
        )}
      </main>
      <footer className="border-t border-border px-4 py-5 text-center text-xs text-muted-foreground">{t("footer.note")}</footer>
    </div>
  );
}
