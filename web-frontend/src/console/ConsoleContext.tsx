import React, { useCallback, useEffect, useMemo, useState } from "react";

import { Environment, selection, v2, V2Error } from "./api";
import {
  ConsoleCtx,
  type ConsoleState,
  type Current,
  type Org,
} from "./consoleState";

const THEME_KEY = "flowlet_console_theme";

export function ConsoleProvider({ children }: { children: React.ReactNode }) {
  const [env, setEnvState] = useState<Environment>(selection.env());
  const [orgs, setOrgs] = useState<Org[]>([]);
  const [current, setCurrent] = useState<Current | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<V2Error | null>(null);
  const [tick, setTick] = useState(0);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
    } catch {
      return "dark";
    }
  });

  useEffect(() => {
    const html = document.documentElement;
    html.classList.add("console-theme");
    html.classList.toggle("console-light", theme === "light");
    html.classList.toggle("dark", theme === "dark");
    return () => {
      html.classList.remove("console-theme", "console-light", "dark");
    };
  }, [theme]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    (async () => {
      try {
        const list = await v2<{ data: Org[] }>("/orgs", { withoutOrg: true });
        if (!alive) return;
        setOrgs(list.data);
        const saved = selection.org();
        if (!saved || !list.data.some((o) => o.id === saved)) {
          selection.setOrg(list.data[0]?.id ?? null);
        }
        const cur = await v2<Current>("/orgs/current");
        if (!alive) return;
        setCurrent(cur);
        setError(null);
      } catch (e) {
        if (alive) setError(e as V2Error);
      } finally {
        if (alive) setLoading(false);
      }
    })();
    return () => {
      alive = false;
    };
  }, [env, tick]);

  const setEnv = useCallback((next: Environment) => {
    selection.setEnv(next);
    setEnvState(next);
  }, []);
  const setOrg = useCallback((id: string) => {
    selection.setOrg(id);
    setTick((t) => t + 1);
  }, []);
  const toggleTheme = useCallback(() => {
    setTheme((t) => {
      const next = t === "dark" ? "light" : "dark";
      try {
        localStorage.setItem(THEME_KEY, next);
      } catch {
        /* ignore */
      }
      return next;
    });
  }, []);

  const value = useMemo<ConsoleState>(() => {
    const permissions = current?.permissions ?? [];
    return {
      org: current?.organization ?? null,
      orgs,
      env,
      role: current?.role ?? null,
      permissions,
      user: current?.user ?? null,
      loading,
      error,
      theme,
      can: (p: string) => permissions.includes(p),
      setEnv,
      setOrg,
      toggleTheme,
      refresh: () => setTick((t) => t + 1),
    };
  }, [current, orgs, env, loading, error, theme, setEnv, setOrg, toggleTheme]);

  return <ConsoleCtx.Provider value={value}>{children}</ConsoleCtx.Provider>;
}
