"use client";

/**
 * Client-side providers: language, theme, toasts, the logged-in user, and which optional
 * engines (local AI model, speech recognition, voices) are available on this server.
 */
import { createContext, useCallback, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";

import { AuthProvider, useAuth } from "@/components/auth";
import { ToastProvider } from "@/components/ui";
import { THEME_STORAGE_KEY } from "@/i18n/config";
import { I18nProvider } from "@/i18n";
import { api, type Capabilities } from "@/lib/api";

type Theme = "light" | "dark";
const ThemeContext = createContext<{ theme: Theme; toggle: () => void }>({ theme: "light", toggle: () => undefined });

// The theme lives on <html class="dark"> (set before first paint by the inline script),
// so it is read as an external store: no state copy to keep in sync.
function subscribeTheme(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] });
  return () => observer.disconnect();
}
const readTheme = (): Theme => (document.documentElement.classList.contains("dark") ? "dark" : "light");

function ThemeProvider({ children }: { children: ReactNode }) {
  const theme = useSyncExternalStore(subscribeTheme, readTheme, () => "light" as Theme);
  const toggle = useCallback(() => {
    const next = readTheme() === "dark" ? "light" : "dark";
    document.documentElement.classList.toggle("dark", next === "dark");
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Not persisted when storage is blocked; the theme still applies now.
    }
  }, []);
  return <ThemeContext.Provider value={{ theme, toggle }}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  return useContext(ThemeContext);
}

const CapabilitiesContext = createContext<Capabilities | null>(null);

function CapabilitiesProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [caps, setCaps] = useState<Capabilities | null>(null);
  useEffect(() => {
    if (!user) return;
    let cancelled = false;
    api
      .getCapabilities()
      .then((c) => !cancelled && setCaps(c))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [user]);
  return <CapabilitiesContext.Provider value={caps}>{children}</CapabilitiesContext.Provider>;
}

/** null while loading or when logged out. */
export function useCapabilities(): Capabilities | null {
  return useContext(CapabilitiesContext);
}

export function Providers({ children }: { children: ReactNode }) {
  return (
    <I18nProvider>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <CapabilitiesProvider>{children}</CapabilitiesProvider>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </I18nProvider>
  );
}
