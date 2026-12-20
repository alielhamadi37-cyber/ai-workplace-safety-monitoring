import { apiRequest } from "./api.js";

const STORAGE_KEY = "siteguard.session";

function readStored() {
  return localStorage.getItem(STORAGE_KEY) || sessionStorage.getItem(STORAGE_KEY);
}

export function loadSession() {
  try {
    const session = JSON.parse(readStored() || "null");
    if (!session?.access_token || session.expires_at * 1000 <= Date.now()) return null;
    return session;
  } catch {
    return null;
  }
}

/** "Remember me" keeps the session after the browser closes; otherwise it lives in this tab only. */
export function saveSession(session, remember = true) {
  clearSession();
  (remember ? localStorage : sessionStorage).setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem(STORAGE_KEY);
  sessionStorage.removeItem(STORAGE_KEY);
}

export function getAccessToken() {
  return loadSession()?.access_token || null;
}

export function login(username, password) {
  return apiRequest("/auth/login", {
    method: "POST",
    body: JSON.stringify({ username, password }),
  });
}

export function fetchCurrentUser() {
  return apiRequest("/auth/me");
}
