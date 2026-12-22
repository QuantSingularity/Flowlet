import { useEffect, useState, Suspense } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  Check,
  ChevronsUpDown,
  LogOut,
  Menu,
  Moon,
  Search,
  Sparkles,
  Sun,
  X,
} from "lucide-react";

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
import { BOTTOM_NAV, NAV } from "./nav";
import BrandLogo from "@/components/brand/BrandLogo";

function OrgSwitcher({ compact = false }: { compact?: boolean }) {
  const { org, orgs, role, setOrg } = useConsole();
  const rail = compact ? "md:max-lg:hidden" : "";
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          className={cn(
            "flex w-full items-center gap-2.5 rounded-lg border border-c-border bg-c-surface px-2.5 py-2 text-left hover:bg-c-hover",
            compact &&
              "md:max-lg:justify-center md:max-lg:border-transparent md:max-lg:bg-transparent md:max-lg:px-0",
          )}
          aria-label="Switch organization"
        >
          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-c-sky-soft text-[12px] font-semibold text-c-sky">
            {org?.name?.[0]?.toUpperCase() ?? "?"}
          </span>
          <span className={cn("min-w-0 flex-1", rail)}>
            <span className="block truncate text-[12.5px] font-medium">
              {org?.name ?? "No organization"}
            </span>
            <span className="block text-[10.5px] text-c-faint">
              {role ?? "—"}
            </span>
          </span>
          <ChevronsUpDown className={cn("h-3.5 w-3.5 text-c-faint", rail)} />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-60" align="start">
        <DropdownMenuLabel className="text-[11px] text-c-faint">
          Organizations
        </DropdownMenuLabel>
        {orgs.map((o) => (
          <DropdownMenuItem
            key={o.id}
            onSelect={() => setOrg(o.id)}
            className="text-[13px]"
          >
            <span className="flex-1 truncate">{o.name}</span>
            <span className="text-[11px] text-c-faint">{o.role}</span>
            {o.id === org?.id && (
              <Check className="ml-1 h-3.5 w-3.5 text-c-green" />
            )}
          </DropdownMenuItem>
        ))}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function EnvSwitch() {
  const { env, setEnv } = useConsole();
  return (
    <div
      className="inline-flex rounded-md border border-c-border bg-c-bg p-0.5"
      role="radiogroup"
      aria-label="Environment"
    >
      {(["sandbox", "live"] as const).map((e) => (
        <button
          key={e}
          role="radio"
          aria-checked={env === e}
          onClick={() => setEnv(e)}
          className={cn(
            "rounded px-2 py-0.5 text-[11.5px] font-medium capitalize",
            env === e
              ? e === "sandbox"
                ? "bg-c-amber-soft text-c-amber"
                : "bg-c-green-soft text-c-green"
              : "text-c-faint hover:text-c-text",
          )}
        >
          {e}
        </button>
      ))}
    </div>
  );
}

function SideNav({
  expanded,
  onNavigate,
}: {
  expanded: boolean;
  onNavigate: () => void;
}) {
  const { can, user, theme, toggleTheme } = useConsole();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  // On tablets the closed sidebar is an icon rail; labels are kept for screen readers.
  const rail = expanded ? "" : "md:max-lg:sr-only";
  const signOut = async () => {
    await dispatch(logoutUser());
    navigate("/login");
  };
  return (
    <>
      <div
        className={cn(
          "flex items-center justify-between px-4 pb-3 pt-4",
          !expanded && "md:max-lg:justify-center md:max-lg:px-2",
        )}
      >
        <span className={rail}>
          <BrandLogo size="sm" tone="inherit" badge="Console" />
        </span>
        {!expanded && (
          <span className="hidden md:max-lg:flex">
            <BrandLogo size="sm" tone="inherit" iconOnly />
          </span>
        )}
        {expanded && (
          <button
            onClick={onNavigate}
            aria-label="Close menu"
            className="flex h-8 w-8 items-center justify-center rounded-md text-c-muted hover:bg-c-hover hover:text-c-text lg:hidden"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </div>
      <div className={cn("px-3 pb-3", !expanded && "md:max-lg:px-2")}>
        <OrgSwitcher compact={!expanded} />
      </div>
      <div className={cn("console-scroll flex-1 overflow-y-auto px-2 pb-4")}>
        {NAV.map((group, gi) => {
          const items = group.items.filter((i) => !i.perm || can(i.perm));
          if (!items.length) return null;
          return (
            <div
              key={gi}
              className={cn(
                "mt-4 first:mt-0",
                !expanded &&
                  "md:max-lg:mt-2 md:max-lg:border-t md:max-lg:border-c-border/60 md:max-lg:pt-2 md:max-lg:first:border-0",
              )}
            >
              {group.label && (
                <div
                  className={cn(
                    "px-2.5 pb-1.5 text-[10.5px] font-semibold uppercase tracking-[0.12em] text-c-faint",
                    rail,
                  )}
                >
                  {group.label}
                </div>
              )}
              {items.map((item) => (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/app"}
                  onClick={onNavigate}
                  title={item.label}
                  className={({ isActive }) =>
                    cn(
                      "relative flex items-center gap-3 rounded-lg px-2.5 py-2 text-[13.5px] transition-colors lg:py-1.5 lg:text-[13px]",
                      !expanded &&
                        "md:max-lg:justify-center md:max-lg:px-0 md:max-lg:py-2.5",
                      isActive
                        ? "bg-c-surface font-medium text-c-text shadow-[inset_0_0_0_1px_var(--c-border)]"
                        : "text-c-muted hover:bg-c-hover hover:text-c-text",
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <span
                          className="absolute inset-y-1.5 left-0 w-[3px] rounded-r bg-c-green"
                          aria-hidden="true"
                        />
                      )}
                      <item.icon
                        className={cn(
                          "h-4 w-4 shrink-0",
                          isActive ? "text-c-green" : "text-c-faint",
                        )}
                      />
                      <span className={rail}>{item.label}</span>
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
            <button
              className={cn(
                "flex w-full items-center gap-2.5 rounded-lg px-1.5 py-1.5 text-left hover:bg-c-hover",
                !expanded && "md:max-lg:justify-center md:max-lg:px-0",
              )}
              aria-label="Account menu"
            >
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-violet-500 to-sky-500 text-[11px] font-semibold text-white">
                {(user?.name || user?.email || "?")[0]?.toUpperCase()}
              </span>
              <span className={cn("min-w-0 flex-1", rail)}>
                <span className="block truncate text-[12.5px] font-medium">
                  {user?.name || "Signed in"}
                </span>
                <span className="block truncate text-[10.5px] text-c-faint">
                  {user?.email}
                </span>
              </span>
            </button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="start" side="top" className="w-56">
            <DropdownMenuItem onSelect={toggleTheme} className="text-[13px]">
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5" />
              ) : (
                <Moon className="h-3.5 w-3.5" />
              )}
              {theme === "dark" ? "Light theme" : "Dark theme"}
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onSelect={signOut} className="text-[13px]">
              <LogOut className="h-3.5 w-3.5" /> Sign out
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </>
  );
}

function BottomBar({ onMore }: { onMore: () => void }) {
  const { can } = useConsole();
  const items = BOTTOM_NAV.filter((i) => !i.perm || can(i.perm)).slice(0, 4);
  return (
    <nav
      aria-label="Quick"
      className="fixed inset-x-0 bottom-0 z-30 flex border-t border-c-border bg-c-raised/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden"
    >
      {items.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.to === "/app"}
          className={({ isActive }) =>
            cn(
              "flex flex-1 flex-col items-center gap-0.5 py-2 text-[10.5px] font-medium",
              isActive ? "text-c-green" : "text-c-faint",
            )
          }
        >
          <item.icon className="h-5 w-5" />
          {item.label}
        </NavLink>
      ))}
      <button
        onClick={onMore}
        className="flex flex-1 flex-col items-center gap-0.5 py-2 text-[10.5px] font-medium text-c-faint"
      >
        <Menu className="h-5 w-5" />
        More
      </button>
    </nav>
  );
}

function Shell() {
  const { env, loading, error, refresh } = useConsole();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [assistant, setAssistant] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const location = useLocation();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setCmdOpen((o) => !o);
      }
      if (e.key === "Escape") setDrawer(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // A new page closes the drawer.
  useEffect(() => setDrawer(false), [location.pathname]);

  return (
    <div className="console-root flex h-[100dvh] flex-col bg-c-bg text-c-text">
      {env === "sandbox" && (
        <div
          className="flex h-6 shrink-0 items-center justify-center gap-2 truncate bg-c-amber px-2 text-[9.5px] font-semibold uppercase tracking-[0.08em] text-[#1a1203] sm:text-[10.5px] sm:tracking-[0.14em]"
          role="status"
        >
          Sandbox · test data only · no real money moves
        </div>
      )}
      <div className="relative flex min-h-0 flex-1">
        {drawer && (
          <div
            className="fixed inset-0 z-40 bg-black/55 backdrop-blur-[2px] lg:hidden"
            onClick={() => setDrawer(false)}
            aria-hidden="true"
          />
        )}
        <nav
          aria-label="Console"
          data-open={drawer}
          className={cn(
            "flex shrink-0 flex-col border-r border-c-border bg-c-raised transition-transform duration-200",
            drawer
              ? "fixed inset-y-0 left-0 z-50 w-[272px] translate-x-0 shadow-2xl lg:static lg:w-[232px] lg:shadow-none"
              : "fixed inset-y-0 left-0 z-50 w-[272px] -translate-x-full md:static md:w-[68px] md:translate-x-0 lg:w-[232px]",
          )}
        >
          <SideNav expanded={drawer} onNavigate={() => setDrawer(false)} />
        </nav>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="flex h-14 shrink-0 items-center gap-2 border-b border-c-border bg-c-bg/80 px-3 backdrop-blur sm:gap-3 sm:px-5 lg:h-12">
            <button
              onClick={() => setDrawer(true)}
              aria-label="Open menu"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-c-muted hover:bg-c-hover hover:text-c-text lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="md:hidden">
              <BrandLogo size="sm" tone="inherit" />
            </span>
            <button
              onClick={() => setCmdOpen(true)}
              className="ml-auto flex h-9 w-9 shrink-0 items-center justify-center gap-2 rounded-md border border-c-border bg-c-raised text-[12.5px] text-c-faint hover:text-c-muted sm:ml-0 sm:h-8 sm:w-full sm:max-w-[260px] sm:justify-start lg:max-w-md sm:px-2.5"
              aria-label="Search (Ctrl+K)"
            >
              <Search className="h-4 w-4 sm:h-3.5 sm:w-3.5" />
              <span className="hidden flex-1 text-left sm:inline">
                Search or jump to…
              </span>
              <kbd className="num hidden rounded border border-c-border px-1 text-[10px] md:inline">
                ⌘K
              </kbd>
            </button>
            <div className="flex items-center gap-1.5 sm:ml-auto sm:gap-2">
              <EnvSwitch />
              <Btn
                variant={assistant ? "secondary" : "ghost"}
                size="sm"
                onClick={() => setAssistant((a) => !a)}
                icon={<Sparkles className="h-3.5 w-3.5 text-c-sky" />}
                aria-pressed={assistant}
                aria-label="Assistant"
              >
                <span className="hidden xl:inline">Assistant</span>
              </Btn>
            </div>
          </header>
          <div className="flex min-h-0 flex-1">
            <main className="console-scroll min-w-0 flex-1 overflow-y-auto">
              <div className="mx-auto max-w-[1360px] px-4 pb-24 pt-5 sm:px-6 sm:pt-6 md:pb-8">
                {loading && !error ? (
                  <div className="space-y-3">
                    <div className="skeleton h-7 w-48" />
                    <div className="skeleton h-40 w-full" />
                  </div>
                ) : error ? (
                  <ErrorState error={error} onRetry={refresh} />
                ) : (
                  <Suspense fallback={<div className="skeleton h-64" />}>
                    <Outlet />
                  </Suspense>
                )}
              </div>
            </main>
            {assistant && (
              <AssistantPanel onClose={() => setAssistant(false)} />
            )}
          </div>
        </div>
      </div>
      <BottomBar onMore={() => setDrawer(true)} />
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
