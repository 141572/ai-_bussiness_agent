import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, clearSession, getStoredUser, getToken, setUnauthorizedHandler, storeSession } from "./api";
import type { User } from "./types";

interface AuthState {
  user: User | null;
  login: (email: string, password: string) => Promise<User>;
  logout: () => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(() => (getToken() ? getStoredUser() : null));

  const logout = useCallback(() => {
    clearSession();
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    return () => setUnauthorizedHandler(null);
  }, []);

  // Validate stored token once on load.
  useEffect(() => {
    if (!getToken()) return;
    api
      .me()
      .then((u) => {
        const token = getToken();
        if (token) storeSession(token, u);
        setUser(u);
      })
      .catch(() => {
        /* 401 handled globally; network errors keep cached user */
      });
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await api.login(email, password);
    storeSession(res.access_token, res.user);
    setUser(res.user);
    return res.user;
  }, []);

  const value = useMemo(() => ({ user, login, logout }), [user, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}

export function homePathFor(user: User | null): string {
  if (!user) return "/login";
  return user.role === "customer" ? "/chat" : "/admin";
}
