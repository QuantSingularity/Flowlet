import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";

import { TokenManager } from "@/lib/api/client";
import { v2 } from "@/console/api";
import { SESSION_EXPIRED_EVENT } from "@/lib/api/session";
import { configureStore } from "@reduxjs/toolkit";
import authReducer, { validateToken } from "@/store/authSlice";

type Reply = { status: number; body: unknown };

function stubFetch(handler: (url: string, init: RequestInit) => Reply) {
  const calls: { url: string; auth?: string }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
      const url = String(input);
      calls.push({
        url,
        auth: (init.headers as Record<string, string> | undefined)
          ?.Authorization,
      });
      const r = handler(url, init);
      return new Response(JSON.stringify(r.body), {
        status: r.status,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return calls;
}

const expired = {
  status: 401,
  body: {
    error: {
      code: "TOKEN_EXPIRED",
      message: "Your session expired. Sign in again.",
    },
  },
};

beforeEach(() => {
  TokenManager.clearTokens();
  TokenManager.setTokens("old-access", "old-refresh");
});
afterEach(() => vi.unstubAllGlobals());

describe("session renewal", () => {
  it("renews an expired session quietly and retries the request", async () => {
    const calls = stubFetch((url, init) => {
      if (url.endsWith("/auth/refresh"))
        return {
          status: 200,
          body: { access_token: "new-access", refresh_token: "new-refresh" },
        };
      const auth = (init.headers as Record<string, string>).Authorization;
      return auth === "Bearer new-access"
        ? { status: 200, body: { ok: true } }
        : expired;
    });
    await expect(v2("/metrics/overview")).resolves.toEqual({ ok: true });
    expect(TokenManager.getAccessToken()).toBe("new-access");
    expect(TokenManager.getRefreshToken()).toBe("new-refresh");
    expect(calls.map((c) => c.url)).toEqual([
      "/api/v2/metrics/overview",
      "/api/v1/auth/refresh",
      "/api/v2/metrics/overview",
    ]);
  });

  it("renews once when several requests expire together", async () => {
    const calls = stubFetch((url, init) => {
      if (url.endsWith("/auth/refresh"))
        return {
          status: 200,
          body: { access_token: "new-access", refresh_token: "new-refresh" },
        };
      return (init.headers as Record<string, string>).Authorization ===
        "Bearer new-access"
        ? { status: 200, body: {} }
        : expired;
    });
    await Promise.all([v2("/a"), v2("/b"), v2("/c")]);
    expect(calls.filter((c) => c.url.endsWith("/auth/refresh"))).toHaveLength(
      1,
    );
  });

  it("ends the session when it can't be renewed", async () => {
    const onExpired = vi.fn();
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    stubFetch((url) =>
      url.endsWith("/auth/refresh")
        ? {
            status: 401,
            body: { error: "Refresh token expired", code: "TOKEN_EXPIRED" },
          }
        : expired,
    );
    await expect(v2("/metrics/overview")).rejects.toMatchObject({
      status: 401,
    });
    expect(TokenManager.getAccessToken()).toBeNull();
    expect(onExpired).toHaveBeenCalledTimes(1);
    window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  });

  it("leaves other errors alone", async () => {
    const calls = stubFetch(() => ({
      status: 403,
      body: { error: { code: "FORBIDDEN", message: "No" } },
    }));
    await expect(v2("/orgs/current")).rejects.toMatchObject({ status: 403 });
    expect(calls).toHaveLength(1);
    expect(TokenManager.getAccessToken()).toBe("old-access");
  });
});

describe("opening the app later", () => {
  const jwt = (exp: number) => `h.${btoa(JSON.stringify({ exp }))}.s`;

  it("renews an expired access token instead of signing the user out", async () => {
    TokenManager.setTokens(jwt(1), "old-refresh");
    TokenManager.setUser({ id: "u1", email: "dana@example.test" });
    stubFetch((url) =>
      url.endsWith("/auth/refresh")
        ? {
            status: 200,
            body: {
              access_token: jwt(4102444800),
              refresh_token: "new-refresh",
            },
          }
        : { status: 404, body: {} },
    );
    const store = configureStore({ reducer: { auth: authReducer } });
    await store.dispatch(validateToken());
    expect(store.getState().auth.isAuthenticated).toBe(true);
    expect(TokenManager.getRefreshToken()).toBe("new-refresh");
  });

  it("signs out when there is nothing left to renew with", async () => {
    TokenManager.clearTokens();
    TokenManager.setAccessToken(jwt(1));
    stubFetch(() => ({ status: 404, body: {} }));
    const store = configureStore({ reducer: { auth: authReducer } });
    await store.dispatch(validateToken());
    expect(store.getState().auth.isAuthenticated).toBe(false);
  });
});
