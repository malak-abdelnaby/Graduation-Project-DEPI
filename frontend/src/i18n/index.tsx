"use client";

/**
 * Internationalisation (ADR-0011): typed dictionaries per locale, `t()` with parameters,
 * Intl formatters, and the document's `lang`/`dir`.
 *
 * - The UI locale ("en" | "ar") is stored in localStorage and in the user's profile; the
 *   inline script in the root layout applies `lang`/`dir` before first paint (no flash).
 * - The AI conversation language (en | ar | ar-EG) is a separate setting per interview
 *   and for the assistant; Egyptian Arabic uses the Arabic UI.
 * - `ar` must have exactly the same keys as `en` (enforced by the type below).
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";

import { ar } from "@/i18n/ar";
import { LOCALE_STORAGE_KEY } from "@/i18n/config";
import { en, type Dictionary } from "@/i18n/en";

export type Locale = "en" | "ar";
export type AiLanguage = "en" | "ar" | "ar-EG";

export const LOCALES: { code: Locale; label: string }[] = [
  { code: "en", label: "English" },
  { code: "ar", label: "العربية" },
];
export const AI_LANGUAGES: AiLanguage[] = ["en", "ar", "ar-EG"];

const DICTIONARIES: Record<Locale, Dictionary> = { en, ar };

// Dot paths to every string in the dictionary ("nav.dashboard", "interview.live.states.idle").
// Depth-limited so TypeScript doesn't recurse forever.
type Prev = [never, 0, 1, 2, 3, 4, 5];
type Leaves<T, D extends number = 5> = [D] extends [never]
  ? never
  : {
      [K in keyof T & string]: T[K] extends string ? K : `${K}.${Leaves<T[K], Prev[D]>}`;
    }[keyof T & string];
export type MessageKey = Leaves<Dictionary>;
export type Params = Record<string, string | number>;

function lookup(dict: Dictionary, key: string): string | undefined {
  let node: unknown = dict;
  for (const part of key.split(".")) {
    if (node && typeof node === "object" && part in node) node = (node as Record<string, unknown>)[part];
    else return undefined;
  }
  return typeof node === "string" ? node : undefined;
}

export function translate(locale: Locale, key: MessageKey | string, params?: Params): string {
  const template = lookup(DICTIONARIES[locale], key) ?? lookup(en, key) ?? key;
  if (!params) return template;
  return template.replace(/\{(\w+)\}/g, (_match: string, name: string) =>
    name in params ? String(params[name]) : `{${name}}`,
  );
}

export function localeFor(language: string | null | undefined): Locale {
  return language && language.startsWith("ar") ? "ar" : "en";
}

export function isRtl(locale: Locale): boolean {
  return locale === "ar";
}

type I18nState = {
  locale: Locale;
  dir: "ltr" | "rtl";
  setLocale: (locale: Locale) => void;
  t: (key: MessageKey, params?: Params) => string;
  /** t() for keys built at runtime (codes from the API); falls back to `fallback`. */
  tx: (key: string, params?: Params, fallback?: string) => string;
  formatNumber: (value: number, options?: Intl.NumberFormatOptions) => string;
  formatDate: (value: string | Date, options?: Intl.DateTimeFormatOptions) => string;
  formatRelative: (value: string | Date) => string;
};

const I18nContext = createContext<I18nState | null>(null);

function readStoredLocale(): Locale | null {
  try {
    const value = window.localStorage.getItem(LOCALE_STORAGE_KEY);
    return value === "ar" || value === "en" ? value : null;
  } catch {
    return null;
  }
}

export function applyDocumentLocale(locale: Locale): void {
  document.documentElement.lang = locale;
  document.documentElement.dir = isRtl(locale) ? "rtl" : "ltr";
}

// The chosen locale is an external store (localStorage), shared by every subscriber.
const localeListeners = new Set<() => void>();
let currentLocale: Locale | null = null;

function getLocaleSnapshot(): Locale {
  if (currentLocale === null) currentLocale = readStoredLocale() ?? "en";
  return currentLocale;
}

function subscribeLocale(onChange: () => void) {
  localeListeners.add(onChange);
  return () => localeListeners.delete(onChange);
}

function storeLocale(next: Locale) {
  currentLocale = next;
  try {
    window.localStorage.setItem(LOCALE_STORAGE_KEY, next);
  } catch {
    // Storage may be unavailable; the choice still applies for this visit.
  }
  localeListeners.forEach((listener) => listener());
}

export function I18nProvider({ children, initialLocale = "en" }: { children: ReactNode; initialLocale?: Locale }) {
  const locale = useSyncExternalStore(subscribeLocale, getLocaleSnapshot, () => initialLocale);

  useEffect(() => {
    applyDocumentLocale(locale);
  }, [locale]);

  const setLocale = useCallback((next: Locale) => storeLocale(next), []);

  const value = useMemo<I18nState>(() => {
    const intlLocale = locale === "ar" ? "ar-EG" : "en-GB";
    const number = (v: number, o?: Intl.NumberFormatOptions) => new Intl.NumberFormat(intlLocale, o).format(v);
    return {
      locale,
      dir: isRtl(locale) ? "rtl" : "ltr",
      setLocale,
      t: (key, params) => translate(locale, key, params),
      tx: (key, params, fallback) => {
        const found = lookup(DICTIONARIES[locale], key) ?? lookup(en, key);
        return found ? translate(locale, key, params) : (fallback ?? key);
      },
      formatNumber: number,
      formatDate: (v, o) =>
        new Intl.DateTimeFormat(intlLocale, o ?? { dateStyle: "medium" }).format(typeof v === "string" ? new Date(v) : v),
      formatRelative: (v) => {
        const date = typeof v === "string" ? new Date(v) : v;
        const days = Math.round((date.getTime() - Date.now()) / 86_400_000);
        const rtf = new Intl.RelativeTimeFormat(intlLocale, { numeric: "auto" });
        if (Math.abs(days) < 1) {
          const hours = Math.round((date.getTime() - Date.now()) / 3_600_000);
          return rtf.format(hours, "hour");
        }
        return Math.abs(days) < 30 ? rtf.format(days, "day") : rtf.format(Math.round(days / 30), "month");
      },
    };
  }, [locale, setLocale]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

// Outside the provider (e.g. isolated component tests): English, no persistence. A single
// stable object, so effects that depend on t() don't re-run on every render.
const FALLBACK: I18nState = {
  locale: "en",
  dir: "ltr",
  setLocale: () => undefined,
  t: (key, params) => translate("en", key, params),
  tx: (key, params, fallback) => (lookup(en, key) ? translate("en", key, params) : (fallback ?? key)),
  formatNumber: (v, o) => new Intl.NumberFormat("en-GB", o).format(v),
  formatDate: (v, o) => new Intl.DateTimeFormat("en-GB", o ?? { dateStyle: "medium" }).format(typeof v === "string" ? new Date(v) : v),
  formatRelative: (v) => new Intl.DateTimeFormat("en-GB", { dateStyle: "medium" }).format(typeof v === "string" ? new Date(v) : v),
};

export function useI18n(): I18nState {
  return useContext(I18nContext) ?? FALLBACK;
}
