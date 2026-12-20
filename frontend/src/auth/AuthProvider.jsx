import { useCallback, useEffect, useMemo, useState } from "react";
import { AuthContext } from "./AuthContext";
import { clearSession, fetchCurrentUser, loadSession, login as loginRequest, saveSession } from "../services/authService";

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => loadSession());

  const logout = useCallback(() => {
    clearSession();
    setSession(null);
  }, []);

  /** Checks the credentials with the backend without opening the session yet. */
  const authenticate = useCallback((username, password) => loginRequest(username, password), []);

  /** Opens the session returned by authenticate() (used after the login animation). */
  const startSession = useCallback((result, remember = true) => {
    saveSession(result, remember);
    setSession(result);
  }, []);

  const login = useCallback(async (username, password, remember = true) => {
    const result = await authenticate(username, password);
    startSession(result, remember);
    return result;
  }, [authenticate, startSession]);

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
    () => ({ user: session ? { username: session.username } : null, login, authenticate, startSession, logout }),
    [session, login, authenticate, startSession, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
