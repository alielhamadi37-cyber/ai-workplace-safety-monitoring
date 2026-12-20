import { useCallback, useEffect, useMemo, useState } from "react";
import { AuthContext } from "./AuthContext";
import { clearSession, fetchCurrentUser, loadSession, login as loginRequest, saveSession } from "../services/authService";

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => loadSession());

  const logout = useCallback(() => {
    clearSession();
    setSession(null);
  }, []);

  const login = useCallback(async (username, password, remember = true) => {
    const result = await loginRequest(username, password);
    saveSession(result, remember);
    setSession(result);
    return result;
  }, []);

  // Check the stored token once with the backend (it may have restarted with a new secret).
  useEffect(() => {
    if (!session) return undefined;
    let active = true;
    fetchCurrentUser().catch((error) => {
      if (active && error?.status === 401) logout();
    });
    return () => { active = false; };
    // Only on first load / new session token.
  }, [session?.access_token]); // eslint-disable-line react-hooks/exhaustive-deps

  // Sign out automatically when the token expires.
  useEffect(() => {
    if (!session) return undefined;
    const delay = session.expires_at * 1000 - Date.now();
    const timer = setTimeout(logout, Math.max(0, Math.min(delay, 2 ** 31 - 1)));
    return () => clearTimeout(timer);
  }, [session, logout]);

  const value = useMemo(
    () => ({ user: session ? { username: session.username } : null, login, logout }),
    [session, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
