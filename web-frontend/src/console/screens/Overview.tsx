import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeftRight, ArrowRight } from "lucide-react";

import { useConsole } from "../useConsole";
import { PaymentsBars, VolumeArea } from "../charts";
import { useV2 } from "../hooks";
import {
  Btn,
  Card,
  EmptyState,
  ErrorState,
  Money,
  PageHeader,
  SegTabs,
  Select,
  Stat,
  StatusBadge,
} from "../ui";
import { pct } from "../format";

type Overview = {
  window_days: number;
  currencies: {
    currency: string;
    payments: number;
    succeeded: number;
    failed: number;
    volume: string;
    average: string | null;
    success_rate: number | null;
    requires_review: number;
  }[];
  series: {
    date: string;
    payments: number;
    failed: number;
    volume: Record<string, string>;
  }[];
  pending_reviews: number;
  fraud: {
    open_cases: number;
    false_positive_rate: number | null;
    screened: number;
    decision_latency_ms: { p50: number | null; p95: number | null };
  } | null;
  jobs: { queued: number; running: number; dead: number };
  api: { requests: number; p95_ms: number | null; error_rate: number | null };
};

type Status = {
  providers: Record<string, { available: boolean; simulated: boolean }>;
  ledger: { ok: boolean };
  fraud_model: { mode: string; version?: string };
  webhook_deliveries: Record<string, number>;
};

type Range = "7" | "30" | "90";
const RANGE_KEY = "flowlet_console_overview_days";

export default function Overview() {
  const { can, org, env } = useConsole();
  const [days, setDaysState] = useState<Range>(() => {
    const saved = localStorage.getItem(RANGE_KEY);
    return saved === "7" || saved === "90" ? saved : "30";
  });
  const setDays = (d: Range) => {
    setDaysState(d);
    localStorage.setItem(RANGE_KEY, d);
  };
  const [ccy, setCcy] = useState<string>("");
  const q = useV2<Overview>(
    `/metrics/overview?days=${days}${ccy ? `&currency=${ccy}` : ""}`,
  );
  const status = useV2<Status>(can("audit:read") ? "/system/status" : null);
  const all = useV2<Overview>(`/metrics/overview?days=${days}`);
  const currencies = all.data?.currencies.map((c) => c.currency) ?? [];
  const d = q.data;
  const head = d?.currencies[0];
  const focus = ccy || head?.currency || "";

  const totals = useMemo(() => {
    if (!d) return null;
    const payments = d.currencies.reduce((s, c) => s + c.payments, 0);
    const failed = d.currencies.reduce((s, c) => s + c.failed, 0);
    const settled = d.currencies.reduce((s, c) => s + c.succeeded, 0);
    return {
      payments,
      failed,
      rate: settled + failed ? settled / (settled + failed) : null,
    };
  }, [d]);

  const bars = (d?.series ?? []).map((s) => ({
    date: s.date,
    ok: s.payments - s.failed,
    failed: s.failed,
  }));
  const vol = (d?.series ?? []).map((s) => ({
    date: s.date,
    value: Number(s.volume[focus] ?? 0),
  }));
  const focusRow = d?.currencies.find((c) => c.currency === focus);

  return (
    <div>
      <PageHeader
        eyebrow={`${org?.name ?? ""} · ${env}`}
        title="Overview"
        description="Money movement and platform health for this organization, computed from the ledger and payment records."
        actions={
          <>
            <Select
              aria-label="Currency"
              value={ccy}
              onChange={(e) => setCcy(e.target.value)}
              className="w-40"
            >
              <option value="">All currencies</option>
              {currencies.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </Select>
            <SegTabs
              value={days}
              onChange={setDays}
              items={[
                { value: "7", label: "7d" },
                { value: "30", label: "30d" },
                { value: "90", label: "90d" },
              ]}
            />
          </>
        }
      />
      {q.error ? (
        <ErrorState error={q.error} onRetry={q.reload} />
      ) : !q.loading && d && d.currencies.length === 0 ? (
        <Card>
          <EmptyState
            icon={<ArrowLeftRight className="h-4 w-4" />}
            title="No payments in this window"
            body={
              env === "sandbox"
                ? "Create a wallet and a sandbox deposit to see money move through the ledger. Run `flask seed-sandbox` for a ready-made dataset."
                : "Live payments will appear here once your integration sends them."
            }
            action={
              can("payments:create") ? (
                <Link to="/app/payments?new=1">
                  <Btn variant="primary">Create a payment</Btn>
                </Link>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(150px,1fr))] [&>:last-child:nth-child(odd)]:col-span-2 sm:[&>:last-child:nth-child(odd)]:col-span-1">
            <Stat
              loading={q.loading}
              label={`Settled volume${focus ? ` · ${focus}` : ""}`}
              value={
                focusRow ? (
                  <Money
                    amount={focusRow.volume}
                    currency={focusRow.currency}
                    size="xl"
                    plain
                  />
                ) : (
                  "—"
                )
              }
              hint={
                focusRow?.average ? (
                  <>
                    avg{" "}
                    <Money
                      amount={focusRow.average}
                      currency={focusRow.currency}
                      size="sm"
                    />
                  </>
                ) : (
                  "per currency, never summed across"
                )
              }
            />
            <Stat
              loading={q.loading}
              label="Success rate"
              value={pct(totals?.rate)}
              tone={
                totals?.rate !== null &&
                totals?.rate !== undefined &&
                totals.rate < 0.9
                  ? "amber"
                  : undefined
              }
              hint={`${totals?.payments ?? 0} payments · ${totals?.failed ?? 0} failed`}
            />
            <Stat
              loading={q.loading}
              label="Pending reviews"
              value={d?.pending_reviews ?? "—"}
              tone={d?.pending_reviews ? "amber" : undefined}
              hint={
                <Link to="/app/fraud" className="text-c-sky hover:underline">
                  Open review queue
                </Link>
              }
            />
            <Stat
              loading={q.loading}
              label="False-positive rate"
              value={pct(d?.fraud?.false_positive_rate)}
              hint={
                d?.fraud
                  ? `${d.fraud.open_cases} open · ${d.fraud.screened} screened`
                  : "needs fraud:read"
              }
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card title="Payments per day" subtitle={`last ${days} days`}>
              {q.loading ? (
                <div className="skeleton h-[200px]" />
              ) : (
                <PaymentsBars data={bars} />
              )}
            </Card>
            <Card
              title={`Settled volume · ${focus || "—"}`}
              subtitle="succeeded deposits, withdrawals and transfers"
            >
              {q.loading ? (
                <div className="skeleton h-[200px]" />
              ) : focus ? (
                <VolumeArea data={vol} currency={focus} />
              ) : (
                <EmptyState title="No settled volume" />
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card title="By currency" pad={false} className="lg:col-span-2">
              <table className="w-full text-[13px]">
                <thead>
                  <tr className="border-b border-c-border text-[11px] uppercase tracking-[0.06em] text-c-faint">
                    <th className="px-4 py-2 text-left font-medium">
                      Currency
                    </th>
                    <th className="px-4 py-2 text-right font-medium">
                      Payments
                    </th>
                    <th className="px-4 py-2 text-right font-medium">
                      Settled volume
                    </th>
                    <th className="px-4 py-2 text-right font-medium">
                      Average
                    </th>
                    <th className="px-4 py-2 text-right font-medium">
                      Success
                    </th>
                    <th className="px-4 py-2 text-right font-medium">
                      In review
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {d?.currencies.map((c) => (
                    <tr
                      key={c.currency}
                      className="border-b border-c-border/60 last:border-0"
                    >
                      <td className="px-4 py-2 font-medium">{c.currency}</td>
                      <td className="num px-4 py-2 text-right">{c.payments}</td>
                      <td className="px-4 py-2 text-right">
                        <Money amount={c.volume} />
                      </td>
                      <td className="px-4 py-2 text-right">
                        <Money amount={c.average} />
                      </td>
                      <td className="num px-4 py-2 text-right">
                        {pct(c.success_rate)}
                      </td>
                      <td className="num px-4 py-2 text-right">
                        {c.requires_review}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
            <Card
              title="Platform"
              actions={
                can("audit:read") && (
                  <Link to="/app/system" className="text-[12px] text-c-sky">
                    Details <ArrowRight className="inline h-3 w-3" />
                  </Link>
                )
              }
            >
              <dl className="space-y-2.5 text-[13px]">
                <Row
                  label="API p95 (15 min)"
                  value={
                    d?.api.p95_ms !== null && d?.api.p95_ms !== undefined
                      ? `${d.api.p95_ms} ms`
                      : "no traffic"
                  }
                />
                <Row
                  label="Fraud decision p95"
                  value={
                    d?.fraud?.decision_latency_ms.p95 !== null &&
                    d?.fraud?.decision_latency_ms.p95 !== undefined
                      ? `${d.fraud.decision_latency_ms.p95} ms`
                      : "—"
                  }
                />
                <Row
                  label="Job backlog"
                  value={`${d?.jobs.queued ?? 0} queued · ${d?.jobs.dead ?? 0} dead`}
                  warn={!!d?.jobs.dead}
                />
                {status.data && (
                  <>
                    <Row
                      label="Ledger integrity"
                      value={
                        <StatusBadge
                          status={status.data.ledger.ok ? "ok" : "failed"}
                        />
                      }
                    />
                    <Row
                      label="Fraud scoring"
                      value={
                        status.data.fraud_model.mode === "model"
                          ? `model ${status.data.fraud_model.version ?? ""}`
                          : "rules only"
                      }
                    />
                    {Object.entries(status.data.providers).map(([name, p]) => (
                      <Row
                        key={name}
                        label={`Provider · ${name}`}
                        value={
                          <StatusBadge
                            status={
                              p.available
                                ? p.simulated
                                  ? "active"
                                  : "active"
                                : "disabled"
                            }
                          />
                        }
                        note={p.simulated ? "simulated" : undefined}
                      />
                    ))}
                  </>
                )}
              </dl>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}

function Row({
  label,
  value,
  warn,
  note,
}: {
  label: string;
  value: React.ReactNode;
  warn?: boolean;
  note?: string;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-c-muted">
        {label}
        {note && (
          <span className="ml-1.5 text-[10.5px] uppercase tracking-wider text-c-amber">
            {note}
          </span>
        )}
      </dt>
      <dd className={warn ? "num text-c-red" : "num text-c-text"}>{value}</dd>
    </div>
  );
}
