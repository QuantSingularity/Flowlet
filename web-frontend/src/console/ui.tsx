import React, { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Check,
  Copy,
  Inbox,
  Loader2,
  RefreshCw,
  X,
} from "lucide-react";

import { cn } from "@/lib/utils";
import { useResponsive } from "@/hooks/useResponsive";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";

import type { V2Error } from "./api";
import { useConsole } from "./useConsole";
import { formatAmount, riskTone, type Tone } from "./format";

// ---------------------------------------------------------------- primitives

export function Money({
  amount,
  currency,
  className,
  size = "md",
  plain = false,
}: {
  amount: string | null | undefined;
  currency?: string | null;
  className?: string;
  size?: "sm" | "md" | "lg" | "xl";
  plain?: boolean;
}) {
  const sizes = {
    sm: "text-xs",
    md: "text-[13px]",
    lg: "text-base",
    xl: "text-2xl font-semibold",
  };
  return (
    <span className={cn("num whitespace-nowrap", sizes[size], className)}>
      {formatAmount(amount)}
      {currency && !plain && (
        <span className="ml-1 text-c-faint text-[0.85em]">{currency}</span>
      )}
    </span>
  );
}

export function Mono({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return <span className={cn("num text-[12px]", className)}>{children}</span>;
}

export function IdChip({
  id,
  to,
  short = true,
}: {
  id: string | null | undefined;
  to?: string;
  short?: boolean;
}) {
  const [copied, setCopied] = useState(false);
  if (!id) return <span className="text-c-faint">—</span>;
  const label = short && id.length > 18 ? `${id.slice(0, 14)}…` : id;
  const copy = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    navigator.clipboard?.writeText(id).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    });
  };
  return (
    <span className="group inline-flex items-center gap-1" title={id}>
      {to ? (
        <Link
          to={to}
          className="num text-[12px] text-c-sky hover:underline"
          onClick={(e) => e.stopPropagation()}
        >
          {label}
        </Link>
      ) : (
        <span className="num text-[12px] text-c-muted">{label}</span>
      )}
      <button
        type="button"
        onClick={copy}
        aria-label={`Copy ${id}`}
        className="opacity-0 group-hover:opacity-100 text-c-faint hover:text-c-text transition-opacity"
      >
        {copied ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
      </button>
    </span>
  );
}

const toneClass: Record<Tone, string> = {
  neutral: "bg-c-surface text-c-muted border-c-border",
  green: "bg-c-green-soft text-c-green border-transparent",
  sky: "bg-c-sky-soft text-c-sky border-transparent",
  amber: "bg-c-amber-soft text-c-amber border-transparent",
  red: "bg-c-red-soft text-c-red border-transparent",
};

export function Badge({
  tone = "neutral",
  children,
  className,
  title,
}: {
  tone?: Tone;
  children: React.ReactNode;
  className?: string;
  title?: string;
}) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-[1px] text-[11px] font-medium leading-4 whitespace-nowrap",
        toneClass[tone],
        className,
      )}
    >
      {children}
    </span>
  );
}

const STATUS_TONE: Record<string, Tone> = {
  succeeded: "green",
  active: "green",
  ok: "green",
  clear: "green",
  approved: "green",
  closed_cleared: "green",
  matched: "green",
  resolved: "green",
  auto_allowed: "green",
  allow: "green",
  enabled: "green",
  pending: "sky",
  processing: "sky",
  created: "sky",
  running: "sky",
  queued: "sky",
  open: "sky",
  in_review: "sky",
  waiting: "sky",
  candidate: "sky",
  requires_review: "amber",
  review: "amber",
  waiting_approval: "amber",
  partially_refunded: "amber",
  escalated: "amber",
  potential_match: "amber",
  frozen: "amber",
  draft: "neutral",
  failed: "red",
  blocked: "red",
  block: "red",
  dead: "red",
  rejected: "red",
  auto_blocked: "red",
  closed_confirmed: "red",
  revoked: "red",
  unavailable: "red",
  degraded: "amber",
  cancelled: "neutral",
  refunded: "neutral",
  reversed: "neutral",
  closed: "neutral",
  archived: "neutral",
  retired: "neutral",
  disabled: "neutral",
};

export function StatusBadge({ status }: { status: string | null | undefined }) {
  if (!status) return <span className="text-c-faint">—</span>;
  const tone = STATUS_TONE[status] ?? "neutral";
  return (
    <Badge tone={tone}>
      <span
        className={cn("h-1.5 w-1.5 rounded-full", {
          "bg-c-green": tone === "green",
          "bg-c-sky": tone === "sky",
          "bg-c-amber": tone === "amber",
          "bg-c-red": tone === "red",
          "bg-c-faint": tone === "neutral",
        })}
      />
      {status.replace(/_/g, " ")}
    </Badge>
  );
}

/** The same 0–100 pill everywhere: green < 40, amber 40–74, red ≥ 75. */
export function RiskChip({
  score,
  reasons,
}: {
  score: number | null | undefined;
  reasons?: { detail?: string; code?: string }[];
}) {
  if (score === null || score === undefined)
    return <span className="text-c-faint text-xs">—</span>;
  const chip = (
    <Badge tone={riskTone(score)} className="num">
      <span className="num">{String(score).padStart(2, "0")}</span>
    </Badge>
  );
  if (!reasons?.length) return chip;
  return (
    <TooltipProvider delayDuration={150}>
      <Tooltip>
        <TooltipTrigger asChild>
          <span className="cursor-help">{chip}</span>
        </TooltipTrigger>
        <TooltipContent className="max-w-xs text-xs">
          <ul className="space-y-1">
            {reasons.slice(0, 3).map((r, i) => (
              <li key={i}>• {r.detail ?? r.code}</li>
            ))}
          </ul>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  );
}

export function SimulatedTag({ label = "SIMULATED" }: { label?: string }) {
  return (
    <Badge
      tone="amber"
      className="tracking-wider text-[10px]"
      title="Not a real provider result"
    >
      {label}
    </Badge>
  );
}

// ---------------------------------------------------------------- buttons & inputs

type BtnProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "ghost" | "danger";
  size?: "sm" | "md";
  busy?: boolean;
  icon?: React.ReactNode;
};

export function Btn({
  variant = "secondary",
  size = "md",
  busy,
  icon,
  className,
  children,
  disabled,
  ...rest
}: BtnProps) {
  const v = {
    primary: "bg-c-green text-white hover:brightness-110 border-transparent",
    secondary: "bg-c-surface text-c-text border-c-border hover:bg-c-hover",
    ghost:
      "bg-transparent text-c-muted border-transparent hover:bg-c-hover hover:text-c-text",
    danger:
      "bg-c-red-soft text-c-red border-transparent hover:bg-c-red hover:text-white",
  }[variant];
  const s =
    size === "sm" ? "h-7 px-2.5 text-xs gap-1.5" : "h-8 px-3 text-[13px] gap-2";
  return (
    <button
      type="button"
      disabled={disabled || busy}
      className={cn(
        "inline-flex items-center justify-center rounded-md border font-medium transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-c-sky/60 disabled:opacity-50 disabled:pointer-events-none",
        v,
        s,
        className,
      )}
      {...rest}
    >
      {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : icon}
      {children}
    </button>
  );
}

export const inputClass =
  "h-8 w-full rounded-md border border-c-border bg-c-bg px-2.5 text-[13px] text-c-text placeholder:text-c-faint " +
  "focus:outline-none focus:ring-2 focus:ring-c-sky/50 focus:border-c-sky/60 disabled:opacity-60";

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input ref={ref} className={cn(inputClass, className)} {...props} />
));
Input.displayName = "Input";

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn(inputClass, "pr-7", className)} {...props}>
      {children}
    </select>
  );
}

export function Textarea({
  className,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(inputClass, "h-auto min-h-[72px] py-2", className)}
      {...props}
    />
  );
}

export function Field({
  label,
  hint,
  error,
  children,
  className,
}: {
  label: string;
  hint?: React.ReactNode;
  error?: string | null;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <label className={cn("block space-y-1", className)}>
      <span className="text-[12px] font-medium text-c-muted">{label}</span>
      {children}
      {error ? (
        <span className="block text-[11px] text-c-red">{error}</span>
      ) : hint ? (
        <span className="block text-[11px] text-c-faint">{hint}</span>
      ) : null}
    </label>
  );
}

// ---------------------------------------------------------------- layout

export function PageHeader({
  title,
  description,
  actions,
  eyebrow,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
  eyebrow?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col gap-3 pb-5 sm:flex-row sm:flex-wrap sm:items-end sm:justify-between sm:pb-6">
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1.5 truncate text-[11px] font-medium uppercase tracking-[0.1em] text-c-faint">
            {eyebrow}
          </div>
        )}
        <h1 className="text-[22px] font-semibold tracking-tight text-c-text sm:text-[24px]">
          {title}
        </h1>
        {description && (
          <p className="mt-1.5 max-w-2xl text-[13px] leading-relaxed text-c-muted">
            {description}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex flex-wrap items-center gap-2 [&>*]:shrink-0">
          {actions}
        </div>
      )}
    </div>
  );
}

export function Card({
  title,
  actions,
  children,
  className,
  pad = true,
  subtitle,
}: {
  title?: React.ReactNode;
  subtitle?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
  pad?: boolean;
}) {
  return (
    <section
      className={cn(
        "min-w-0 overflow-hidden rounded-xl border border-c-border bg-c-raised shadow-[0_1px_2px_rgb(0_0_0/0.12)]",
        className,
      )}
    >
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-2 border-b border-c-border px-4 py-3">
          <div className="min-w-0">
            <h2 className="text-[13px] font-semibold text-c-text">{title}</h2>
            {subtitle && <p className="text-[11px] text-c-faint">{subtitle}</p>}
          </div>
          {actions && (
            <div className="flex flex-wrap items-center gap-2">{actions}</div>
          )}
        </header>
      )}
      <div className={pad ? "p-4" : ""}>{children}</div>
    </section>
  );
}

export function Stat({
  label,
  value,
  hint,
  tone,
  loading,
}: {
  label: string;
  value: React.ReactNode;
  hint?: React.ReactNode;
  tone?: Tone;
  loading?: boolean;
}) {
  return (
    <div className="relative min-w-0 overflow-hidden rounded-xl border border-c-border bg-c-raised px-4 py-3.5 shadow-[0_1px_2px_rgb(0_0_0/0.12)]">
      <div
        className={cn("absolute inset-x-0 top-0 h-[2px]", {
          "bg-c-green/70": tone === "green",
          "bg-c-amber/80": tone === "amber",
          "bg-c-red/80": tone === "red",
          "bg-c-sky/70": tone === "sky",
          "bg-c-border": !tone || tone === "neutral",
        })}
        aria-hidden="true"
      />
      <div className="truncate text-[10.5px] font-medium uppercase tracking-[0.08em] text-c-faint sm:text-[11px]">
        {label}
      </div>
      {loading ? (
        <div className="skeleton mt-2 h-6 w-24" />
      ) : (
        <div
          className={cn(
            "mt-1.5 num truncate text-[19px] font-semibold leading-tight text-c-text sm:text-[22px]",
            {
              "text-c-green": tone === "green",
              "text-c-amber": tone === "amber",
              "text-c-red": tone === "red",
              "text-c-sky": tone === "sky",
            },
          )}
        >
          {value}
        </div>
      )}
      {hint && <div className="mt-1 text-[11px] text-c-muted">{hint}</div>}
    </div>
  );
}

/**
 * A detail panel beside a list. On desktop it is a card in the side column; below
 * that it opens as a bottom sheet once something is selected.
 */
export function DetailPane({
  open,
  title,
  onClose,
  placeholder,
  actions,
  children,
}: {
  open: boolean;
  title: React.ReactNode;
  onClose: () => void;
  placeholder?: React.ReactNode;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { isDesktop } = useResponsive();
  if (isDesktop) {
    return (
      <Card
        title={title}
        actions={actions}
        className="lg:sticky lg:top-0 lg:self-start"
      >
        {open ? children : (placeholder ?? null)}
      </Card>
    );
  }
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex flex-col justify-end">
      <div
        className="absolute inset-0 bg-black/55 backdrop-blur-[2px]"
        onClick={onClose}
        aria-hidden="true"
      />
      <section
        role="dialog"
        aria-modal="true"
        aria-label={typeof title === "string" ? title : "Details"}
        className="relative flex max-h-[88dvh] flex-col rounded-t-2xl border-t border-c-border bg-c-raised shadow-2xl sheet-in"
      >
        <div
          className="mx-auto mt-2 h-1 w-10 rounded-full bg-c-border"
          aria-hidden="true"
        />
        <header className="flex items-center justify-between gap-2 border-b border-c-border px-4 py-3">
          <h2 className="min-w-0 truncate text-[14px] font-semibold">
            {title}
          </h2>
          <div className="flex items-center gap-2">
            {actions}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close"
              className="flex h-8 w-8 items-center justify-center rounded-md text-c-muted hover:bg-c-hover hover:text-c-text"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </header>
        <div className="console-scroll overflow-y-auto p-4 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          {children}
        </div>
      </section>
    </div>
  );
}

export function SegTabs<T extends string>({
  value,
  onChange,
  items,
}: {
  value: T;
  onChange: (v: T) => void;
  items: { value: T; label: React.ReactNode; count?: number }[];
}) {
  return (
    <div
      role="tablist"
      className="console-scroll inline-flex max-w-full overflow-x-auto rounded-md border border-c-border bg-c-bg p-0.5"
    >
      {items.map((it) => (
        <button
          key={it.value}
          role="tab"
          type="button"
          aria-selected={value === it.value}
          onClick={() => onChange(it.value)}
          className={cn(
            "shrink-0 whitespace-nowrap rounded px-2.5 py-1 text-[12px] font-medium transition-colors",
            value === it.value
              ? "bg-c-surface text-c-text shadow-sm"
              : "text-c-muted hover:text-c-text",
          )}
        >
          {it.label}
          {it.count !== undefined && (
            <span className="ml-1.5 num text-c-faint">{it.count}</span>
          )}
        </button>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------- states

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4", className)} />;
}

export function EmptyState({
  icon,
  title,
  body,
  action,
}: {
  icon?: React.ReactNode;
  title: string;
  body?: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full border border-c-border bg-c-surface text-c-muted">
        {icon ?? <Inbox className="h-4 w-4" />}
      </div>
      <h3 className="text-[14px] font-semibold text-c-text">{title}</h3>
      {body && <p className="mt-1 max-w-sm text-[13px] text-c-muted">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  error,
  onRetry,
}: {
  error: V2Error | Error | null;
  onRetry?: () => void;
}) {
  const e = error as V2Error | null;
  const forbidden = e?.status === 403;
  return (
    <div
      role="alert"
      className="flex flex-col items-center justify-center px-6 py-12 text-center"
    >
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-c-red-soft text-c-red">
        <AlertTriangle className="h-4 w-4" />
      </div>
      <h3 className="text-[14px] font-semibold text-c-text">
        {forbidden ? "You don't have access to this" : "This didn't load"}
      </h3>
      <p className="mt-1 max-w-md text-[13px] text-c-muted">
        {e?.message ?? "Unknown error"}
      </p>
      {e?.code && (
        <p className="mt-1 num text-[11px] text-c-faint">
          {e.code}
          {e.requestId ? ` · ${e.requestId}` : ""}
        </p>
      )}
      {onRetry && !forbidden && (
        <Btn
          className="mt-4"
          size="sm"
          icon={<RefreshCw className="h-3.5 w-3.5" />}
          onClick={onRetry}
        >
          Try again
        </Btn>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- table

export type Column<T> = {
  key: string;
  header: React.ReactNode;
  render: (row: T) => React.ReactNode;
  align?: "left" | "right" | "center";
  className?: string;
};

export function DataTable<T>({
  columns,
  rows,
  loading,
  error,
  onRetry,
  empty,
  onRowClick,
  rowKey,
  dense,
}: {
  columns: Column<T>[];
  rows: T[] | null | undefined;
  loading?: boolean;
  error?: V2Error | null;
  onRetry?: () => void;
  empty?: React.ReactNode;
  onRowClick?: (row: T) => void;
  rowKey: (row: T) => string;
  dense?: boolean;
}) {
  const { isMobile } = useResponsive();
  if (error) return <ErrorState error={error} onRetry={onRetry} />;
  if (isMobile) {
    return (
      <CardList
        columns={columns}
        rows={rows}
        loading={loading}
        empty={empty}
        onRowClick={onRowClick}
        rowKey={rowKey}
      />
    );
  }
  const align = (a?: string) =>
    a === "right" ? "text-right" : a === "center" ? "text-center" : "text-left";
  return (
    <div className="console-scroll overflow-x-auto">
      <table className="w-full border-collapse text-[13px]">
        <thead>
          <tr className="border-b border-c-border bg-c-bg/40">
            {columns.map((c) => (
              <th
                key={c.key}
                scope="col"
                className={cn(
                  "whitespace-nowrap px-3 py-2.5 text-[10.5px] font-medium uppercase tracking-[0.08em] text-c-faint first:pl-4 last:pr-4",
                  align(c.align),
                  c.className,
                )}
              >
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {loading && !rows?.length
            ? Array.from({ length: 5 }).map((_, i) => (
                <tr key={i} className="border-b border-c-border/60">
                  {columns.map((c) => (
                    <td key={c.key} className="px-3 py-2.5">
                      <Skeleton className="w-3/4" />
                    </td>
                  ))}
                </tr>
              ))
            : rows?.map((r) => (
                <tr
                  key={rowKey(r)}
                  onClick={onRowClick ? () => onRowClick(r) : undefined}
                  className={cn(
                    "border-b border-c-border/60 transition-colors last:border-0",
                    onRowClick && "cursor-pointer hover:bg-c-hover",
                  )}
                >
                  {columns.map((c) => (
                    <td
                      key={c.key}
                      className={cn(
                        "whitespace-nowrap px-3 first:pl-4 last:pr-4",
                        dense ? "py-2" : "py-2.5",
                        align(c.align),
                        c.className,
                      )}
                    >
                      {c.render(r)}
                    </td>
                  ))}
                </tr>
              ))}
        </tbody>
      </table>
      {!loading &&
        rows &&
        rows.length === 0 &&
        (empty ?? <EmptyState title="Nothing here yet" />)}
    </div>
  );
}

/** Phone layout for DataTable: one card per row, the first column as its title. */
function CardList<T>({
  columns,
  rows,
  loading,
  empty,
  onRowClick,
  rowKey,
}: {
  columns: Column<T>[];
  rows: T[] | null | undefined;
  loading?: boolean;
  empty?: React.ReactNode;
  onRowClick?: (row: T) => void;
  rowKey: (row: T) => string;
}) {
  if (loading && !rows?.length) {
    return (
      <div className="space-y-2 p-3">
        {[0, 1, 2].map((i) => (
          <div key={i} className="skeleton h-20" />
        ))}
      </div>
    );
  }
  if (!rows?.length)
    return <>{empty ?? <EmptyState title="Nothing here yet" />}</>;
  const [head, ...rest] = columns;
  const labelled = rest.filter((c) => c.header !== "" && c.header !== null);
  const bare = rest.filter((c) => c.header === "" || c.header === null);
  return (
    <ul role="list" className="divide-y divide-c-border/70">
      {rows.map((r) => (
        <li
          key={rowKey(r)}
          onClick={onRowClick ? () => onRowClick(r) : undefined}
          className={cn(
            "px-4 py-3",
            onRowClick && "cursor-pointer active:bg-c-hover",
          )}
        >
          <div className="mb-2 min-w-0 text-[13px] font-medium">
            {head.render(r)}
          </div>
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
            {labelled.map((c) => (
              <div key={c.key} className="min-w-0">
                <dt className="text-[10px] font-medium uppercase tracking-[0.08em] text-c-faint">
                  {c.header}
                </dt>
                <dd className="mt-0.5 min-w-0 truncate text-[12.5px]">
                  {c.render(r)}
                </dd>
              </div>
            ))}
          </dl>
          {bare.length > 0 && (
            <div className="mt-2.5 flex flex-wrap items-center gap-2">
              {bare.map((c) => (
                <span key={c.key}>{c.render(r)}</span>
              ))}
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}

// ---------------------------------------------------------------- dialogs & guards

export function Modal({
  open,
  onOpenChange,
  title,
  description,
  children,
  wide,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: React.ReactNode;
  children: React.ReactNode;
  wide?: boolean;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className={cn(
          "border-c-border bg-c-raised text-c-text",
          wide ? "sm:max-w-2xl" : "sm:max-w-md",
        )}
      >
        <DialogHeader>
          <DialogTitle className="text-[15px]">{title}</DialogTitle>
          {description && (
            <DialogDescription className="text-[13px] text-c-muted">
              {description}
            </DialogDescription>
          )}
        </DialogHeader>
        {children}
      </DialogContent>
    </Dialog>
  );
}

export function Can({
  perm,
  children,
  fallback = null,
}: {
  perm: string;
  children: React.ReactNode;
  fallback?: React.ReactNode;
}) {
  const { can } = useConsole();
  return <>{can(perm) ? children : fallback}</>;
}

export function JsonBlock({ value }: { value: unknown }) {
  return (
    <pre className="console-scroll max-h-80 overflow-auto rounded-md border border-c-border bg-c-bg p-3 num text-[11.5px] leading-relaxed text-c-muted">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export function SecretOnce({
  secret,
  label = "Secret",
}: {
  secret: string;
  label?: string;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-2 rounded-md border border-c-amber/40 bg-c-amber-soft p-3">
      <div className="text-[12px] font-medium text-c-amber">
        {label}: copy it now. It won't be shown again.
      </div>
      <div className="flex items-center gap-2">
        <code className="num flex-1 break-all rounded bg-c-bg px-2 py-1.5 text-[12px] text-c-text">
          {secret}
        </code>
        <Btn
          size="sm"
          onClick={() =>
            navigator.clipboard?.writeText(secret).then(() => setCopied(true))
          }
          icon={
            copied ? (
              <Check className="h-3.5 w-3.5" />
            ) : (
              <Copy className="h-3.5 w-3.5" />
            )
          }
        >
          {copied ? "Copied" : "Copy"}
        </Btn>
      </div>
    </div>
  );
}
