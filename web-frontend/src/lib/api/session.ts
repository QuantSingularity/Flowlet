// Keeps a signed-in session alive: renews the short-lived access token with the
// refresh token, and ends the session cleanly when that is no longer possible.
import { apiClient, TokenManager } from "./client";

/** Fired on window when the session has ended and the user must sign in again. */
export const SESSION_EXPIRED_EVENT = "flowlet:session-expired";

let inflight: Promise<boolean> | null = null;

/**
 * Swap the refresh token for a new pair. Concurrent callers share one request,
 * because the refresh endpoint is rate limited and each refresh token works once.
 */
export function renewSession(): Promise<boolean> {
  const refresh = TokenManager.getRefreshToken();
  if (!refresh) return Promise.resolve(false);
  if (!inflight) {
    inflight = apiClient
      .post<{ access_token?: string; refresh_token?: string }>(
        "/auth/refresh",
        { refresh_token: refresh },
        { skipAuth: true },
      )
      .then(
        (data) => {
          if (!data?.access_token) return false;
          TokenManager.setTokens(
            String(data.access_token),
            data.refresh_token ? String(data.refresh_token) : undefined,
          );
          return true;
        },
        () => false,
      )
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

/** Forget the tokens and tell the app, which signs the user out and asks them to sign in again. */
export function endSession(): void {
  TokenManager.clearTokens();
  window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
}

/** A page to return to after sign-in, only ever a path inside this app. */
export function safeNext(
  next: string | null | undefined,
  fallback = "/app",
): string {
  if (
    !next ||
    !next.startsWith("/") ||
    next.startsWith("//") ||
    next.startsWith("/\\") ||
    next.startsWith("/login")
  ) {
    return fallback;
  }
  return next;
}
