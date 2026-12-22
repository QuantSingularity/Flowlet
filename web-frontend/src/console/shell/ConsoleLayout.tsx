import { useEffect, useState, Suspense } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { Check, ChevronsUpDown, LogOut, Moon, Search, Sparkles, Sun } from "lucide-react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAppDispatch } from "@/hooks/redux";
import { cn } from "@/lib/utils";
import { logoutUser } from "@/store/authSlice";

import { ConsoleProvider } from "../ConsoleContext";
import { useConsole } from "../useConsole";
import { Btn, ErrorState } from "../ui";
import AssistantPanel from "./AssistantPanel";
import CommandBar from "./CommandBar";
import { NAV } from "./nav";

function Logo() {
  return (
    <div className="flex items-center gap-2">
      <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
        <rect width="24" height="24" rx="6" fill="#16A34A" />
        <path d="M6 15.5c3-6 5-6 6-3s3 3 6-3" stroke="#fff" strokeWidth="2" fill="none" strokeLinecap="round" />
      </svg>
      <span className="text-[14px] font-semibold tracking-tight">Flowlet</span>
      <span className="rounded border border-c-border px-1 text-[10px] text-c-faint">Console</span>
    </div>
  );
}

function OrgSwitcher() {
  const { org, orgs, role, setOrg } = useConsole();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex w-full items-center gap-2 rounded-md border border-c-border bg-c-surface px-2.5 py-1.5 text-left hover:bg-c-hover"
          aria-label="Switch organization">
          <span className="flex h-6 w-6 items-center justify-center rounded bg-c-sky-soft text-[11px] font-semibold text-c-sky">
            {org?.name?.[0]?.toUpperCase() ?? "?"}
          </span>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-[12.5px] font-medium">{org?.name ?? "No organization"}</span>
            <span className="block text-[10.5px] text-c-faint">{role ?? "—"}</span>
          </span>
          <ChevronsUpDown className="h-3.5 w-3.5 text-c-faint" />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60" align="start">
        <DropdownMenuLabel className="text-[11px] text-c-faint">Organizations</DropdownMenuLabel>
        {orgs.map((o) => (
          <DropdownMenuItem key={o.id} onSelect={() => setOrg(o.id)} className="text-[13px]">
            <span className="flex-1 truncate">{o.name}</span>
            <span className="text-[11px] text-c-faint">{o.role}</span>
            {o.id === org?.id && <Check className="ml-1 h-3.5 w-3.5 text-c-green" />}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function EnvSwitch() {
  const { env, setEnv } = useConsole();
  return (
    <div className="inline-flex rounded-md border border-c-border bg-c-bg p-0.5" role="radiogroup" aria-label="Environment">
      {(["sandbox", "live"] as const).map((e) => (
        <button key={e} role="radio" aria-checked={env === e} onClick={() => setEnv(e)}
          className={cn("rounded px-2 py-0.5 text-[11.5px] font-medium capitalize",
            env === e ? (e === "sandbox" ? "bg-c-amber-soft text-c-amber" : "bg-c-green-soft text-c-green") : "text-c-faint hover:text-c-text")}>
          {e}
        </button>
      ))}
    </div>
  );
}

function Shell() {
  const { env, can, user, theme, toggleTheme, loading, error, refresh } = useConsole();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [assistant, setAssistant] = useState(false);
  const dispatch = useAppDispatch();
  const navigate = useNavigate();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const signOut = async () => {
    await dispatch(logoutUser());
    navigate("/login");
  };

  return (
    <div className="console-root flex h-screen flex-col bg-c-bg text-c-text">
      {env === "sandbox" && (
        <div className="flex h-6 shrink-0 items-center justify-center gap-2 bg-c-amber text-[10.5px] font-semibold uppercase tracking-[0.14em] text-[#1a1203]"
          role="status">
          Sandbox · test data only · no real money moves
        </div>
      )}
      <div className="flex min-h-0 flex-1">
        <nav className="flex w-[232px] shrink-0 flex-col border-r border-c-border bg-c-raised" aria-label="Console">
          <div className="px-4 pb-3 pt-4"><Logo /></div>
          <div className="px-3 pb-3"><OrgSwitcher /></div>
          <div className="console-scroll flex-1 overflow-y-auto px-2 pb-4">
            {NAV.map((group, gi) => {
              const items = group.items.filter((i) => !i.perm || can(i.perm));
              if (!items.length) return null;
              return (
                <div key={gi} className="mt-3 first:mt-0">
                  {group.label && (
                    <div className="px-2 pb-1 text-[10.5px] font-medium uppercase tracking-[0.1em] text-c-faint">{group.label}</div>
                  )}
                  {items.map((item) => (
                    <NavLink key={item.to} to={item.to} end={item.to === "/app"}
                      className={({ isActive }) => cn(
                        "flex items-center gap-2.5 rounded-md px-2 py-1.5 text-[13px] transition-colors",
                        isActive ? "bg-c-surface font-medium text-c-text" : "text-c-muted hover:bg-c-hover hover:text-c-text")}>
                      {({ isActive }) => (
                        <>
                          <item.icon className={cn("h-4 w-4", isActive ? "text-c-green" : "text-c-faint")} />
                          {item.label}
                        </>
                      )}
                    </NavLink>
                  ))}
                </div>
              );
            })}
          </div>
          <div className="border-t border-c-border p-3">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button className="flex w-full items-center gap-2 rounded-md px-1.5 py-1 text-left hover:bg-c-hover" aria-label="Account menu">
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-c-surface text-[11px] font-semibold">
                    {(user?.name || user?.email || "?")[0]?.toUpperCase()}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[12.5px]">{user?.name || "Signed in"}</span>
                    <span className="block truncate text-[10.5px] text-c-faint">{user?.email}</span>
                  </span>
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-52">
                <DropdownMenuItem onSelect={toggleTheme} className="text-[13px]">
                  {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
                  {theme === "dark" ? "Light theme" : "Dark theme"}
                </DropdownMenuItem>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={signOut} className="text-[13px]">
                  <LogOut className="h-3.5 w-3.5" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </nav>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-12 shrink-0 items-center gap-3 border-b border-c-border px-5">
            <button onClick={() => setCmdOpen(true)}
              className="flex h-8 w-full max-w-md items-center gap-2 rounded-md border border-c-border bg-c-raised px-2.5 text-[12.5px] text-c-faint hover:text-c-muted"
              aria-label="Search (Ctrl+K)">
              <Search className="h-3.5 w-3.5" />
              <span className="flex-1 text-left">Search or jump to…</span>
              <kbd className="num rounded border border-c-border px-1 text-[10px]">⌘K</kbd>
            </button>
            <div className="ml-auto flex items-center gap-2">
              <EnvSwitch />
              <Btn variant={assistant ? "secondary" : "ghost"} size="sm" onClick={() => setAssistant((a) => !a)}
                icon={<Sparkles className="h-3.5 w-3.5 text-c-sky" />} aria-pressed={assistant}>
                Assistant
              </Btn>
            </div>
          </header>
          <div className="flex min-h-0 flex-1">
            <main className="console-scroll min-w-0 flex-1 overflow-y-auto">
              <div className="mx-auto max-w-[1360px] px-6 py-6">
                {loading && !error ? (
                  <div className="space-y-3"><div className="skeleton h-7 w-48" /><div className="skeleton h-40 w-full" /></div>
                ) : error ? (
                  <ErrorState error={error} onRetry={refresh} />
                ) : (
                  <Suspense fallback={<div className="skeleton h-64" />}>
                    <Outlet />
                  </Suspense>
                )}
              </div>
            </main>
            {assistant && <AssistantPanel onClose={() => setAssistant(false)} />}
          </div>
        </div>
      </div>
      <CommandBar open={cmdOpen} onOpenChange={setCmdOpen} />
    </div>
  );
}

export default function ConsoleLayout() {
  return (
    <ConsoleProvider>
      <Shell />
    </ConsoleProvider>
  );
}
