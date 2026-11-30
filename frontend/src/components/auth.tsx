"use client";

/**
 * Who is logged in? The AuthProvider asks the backend once (/api/auth/me) and shares the
 * answer with every component through React context.
 *
 * Note: hiding pages in the browser is only for convenience. Real protection happens on
 * the server: every protected API endpoint checks the session cookie itself.
 */
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";

import { api, ApiError, type User } from "@/lib/api";
import { LoadingState } from "@/components/ui";
import { useI18n } from "@/i18n";

type AuthState = {
  user: User | null;
  loading: boolean;
  setUser: (user: User | null) => void;
  refresh: () => Promise<void>;
  /** Forget the user and go to `path` (used after logout or account deletion). */
  signOutTo: (path: string) => void;
  /** True while signOutTo is navigating away, so guards don't redirect to /login. */
  leaving: boolean;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUserState] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [leaving, setLeaving] = useState(false);

  // Signing in (a user appears) ends any earlier "leaving" state.
  const setUser = useCallback((next: User | null) => {
    if (next) setLeaving(false);
    setUserState(next);
  }, []);
  const router = useRouter();

  const refresh = useCallback(
    () =>
      api
        .me()
        .then(setUser)
        .catch((error: unknown) => {
          // 401 just means "not logged in". Anything else is logged for debugging.
          if (!(error instanceof ApiError && error.status === 401)) console.error(error);
          setUser(null);
        })
        .finally(() => setLoading(false)),
    [setUser],
  );

  // Ask the backend once, when the app first loads in the browser.
  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        setUser,
        refresh,
        leaving,
        signOutTo: (path: string) => {
          setLeaving(true);
          setUser(null);
          router.replace(path);
        },
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside <AuthProvider>");
  return context;
}

/** Renders children only for logged-in users; otherwise sends the visitor to /login. */
export function RequireAuth({ children }: { children: (user: User) => ReactNode }) {
  const { user, loading, leaving } = useAuth();
  const router = useRouter();
  const { t } = useI18n();

  useEffect(() => {
    if (!loading && !user && !leaving) router.replace("/login");
  }, [loading, user, leaving, router]);

  if (loading || !user) {
    return <LoadingState label={t("common.loading")} />;
  }
  return <>{children(user)}</>;
}

/** Same as RequireAuth, for pages that don't need the user object (usable from Server Components). */
export function RequireAuthPage({ children }: { children: ReactNode }) {
  return <RequireAuth>{() => children}</RequireAuth>;
}
