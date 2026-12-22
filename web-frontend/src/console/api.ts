// Flowlet /api/v2 client for the console.
// Sends the user's token, the selected organization and environment, and an
// Idempotency-Key on money-moving requests. Money is always a decimal string.
import { TokenManager } from "@/lib/api/client";
import { endSession, renewSession } from "@/lib/api/session";

const BASE = "/api/v2";
const ORG_KEY = "flowlet_console_org";
const ENV_KEY = "flowlet_console_env";

export type Environment = "sandbox" | "live";

export class V2Error extends Error {
  status: number;
  code: string;
  details?: Record<string, unknown>;
  requestId?: string;

  constructor(
    status: number,
    code: string,
    message: string,
    details?: Record<string, unknown>,
    requestId?: string,
  ) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export const selection = {
  org(): string | null {
    try {
      return localStorage.getItem(ORG_KEY);
    } catch {
      return null;
    }
  },
  setOrg(id: string | null) {
    try {
      if (id) localStorage.setItem(ORG_KEY, id);
      else localStorage.removeItem(ORG_KEY);
    } catch {
      /* storage unavailable */
    }
  },
  env(): Environment {
    try {
      return localStorage.getItem(ENV_KEY) === "live" ? "live" : "sandbox";
    } catch {
      return "sandbox";
    }
  },
  setEnv(env: Environment) {
    try {
      localStorage.setItem(ENV_KEY, env);
    } catch {
      /* storage unavailable */
    }
  },
};

export function newIdempotencyKey(prefix = "console"): string {
  const rand =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
  return `${prefix}-${rand}`;
}

type Options = {
  method?: string;
  body?: unknown;
  idempotencyKey?: string;
  signal?: AbortSignal;
  /** Leave out the remembered workspace, e.g. to list the workspaces this user can open. */
  withoutOrg?: boolean;
  /** Internal: this is the retry after renewing the session. */
  retried?: boolean;
};

export async function v2<T = unknown>(
  path: string,
  opts: Options = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const token = TokenManager.getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const org = opts.withoutOrg ? null : selection.org();
  if (org) headers["X-Flowlet-Org"] = org;
  headers["X-Flowlet-Environment"] = selection.env();
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;

  let resp: Response;
  try {
    resp = await fetch(`${BASE}${path}`, {
      method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new V2Error(
      0,
      "NETWORK_ERROR",
      "Can't reach the Flowlet API. Is the backend running?",
    );
  }
  const text = await resp.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (resp.status === 401) {
    // The access token lasts minutes; renew it once and retry before giving up.
    if (!opts.retried && (await renewSession()))
      return v2<T>(path, { ...opts, retried: true });
    endSession();
  }
  if (!resp.ok) {
    const err = (
      data as {
        error?: {
          code?: string;
          message?: string;
          details?: Record<string, unknown>;
          request_id?: string;
        };
      }
    )?.error;
    throw new V2Error(
      resp.status,
      err?.code ?? `HTTP_${resp.status}`,
      err?.message ??
        (resp.status === 401
          ? "Your session has expired. Sign in again."
          : `Request failed (${resp.status})`),
      err?.details,
      err?.request_id ?? resp.headers.get("X-Request-Id") ?? undefined,
    );
  }
  return data as T;
}

export const post = <T = unknown>(
  path: string,
  body: unknown = {},
  idempotencyKey?: string,
) => v2<T>(path, { method: "POST", body, idempotencyKey });
export const patch = <T = unknown>(path: string, body: unknown = {}) =>
  v2<T>(path, { method: "PATCH", body });
export const put = <T = unknown>(path: string, body: unknown = {}) =>
  v2<T>(path, { method: "PUT", body });
export const del = <T = unknown>(path: string) =>
  v2<T>(path, { method: "DELETE" });
