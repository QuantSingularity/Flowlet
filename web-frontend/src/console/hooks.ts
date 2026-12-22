import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { v2, V2Error } from "./api";
import { useConsole } from "./useConsole";

export type Query<T> = {
  data: T | null;
  error: V2Error | null;
  loading: boolean;
  reload: () => void;
};

/** GET a /api/v2 path; refetches when the path, org or environment changes. */
export function useV2<T>(path: string | null): Query<T> {
  const { org, env } = useConsole();
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<V2Error | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(path));
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    const ctl = new AbortController();
    setLoading(true);
    setError(null);
    v2<T>(path, { signal: ctl.signal })
      .then((d) => {
        setData(d);
        setLoading(false);
      })
      .catch((e) => {
        if ((e as Error).name === "AbortError") return;
        setError(e instanceof V2Error ? e : new V2Error(0, "ERROR", String(e)));
        setLoading(false);
      });
    return () => ctl.abort();
  }, [path, org?.id, env, tick]);

  return { data, error, loading, reload };
}

/** Run an action with a busy flag and a toast on success or failure. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );
  const run = useCallback(
    async <T>(
      fn: () => Promise<T>,
      success?: string,
    ): Promise<T | undefined> => {
      setBusy(true);
      try {
        const out = await fn();
        if (success) toast.success(success);
        return out;
      } catch (e) {
        const err = e as V2Error;
        toast.error(err.message || "Something went wrong", {
          description: err.code
            ? `${err.code}${err.requestId ? ` · request ${err.requestId.slice(0, 12)}` : ""}`
            : undefined,
        });
        return undefined;
      } finally {
        if (mounted.current) setBusy(false);
      }
    },
    [],
  );
  return { busy, run };
}

export function useDebounced<T>(value: T, ms = 250): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}
