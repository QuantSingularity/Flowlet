import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  Cpu,
  CreditCard,
  Globe,
  Smartphone,
  User,
  Wallet as WalletIcon,
} from "lucide-react";
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";

import { post } from "../api";
import { useConsole } from "../useConsole";
import { FlagBars } from "../charts";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  Field,
  IdChip,
  Money,
  PageHeader,
  RiskChip,
  SegTabs,
  Select,
  Stat,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate, pct, timeAgo } from "../format";
import type { Payment } from "./Payments";

type Decision = {
  id: string;
  payment_id: string;
  score: number;
  band: string;
  model_version: string;
  mode: string;
  explanation: string;
  rules: { code: string; detail: string; points: number }[];
  features: Record<string, unknown>;
  latency_ms: number;
  status: string;
  outcome: string | null;
  label: string | null;
  decided_by: string | null;
  decided_at: string | null;
  note: string | null;
  created_at: string;
};
type Stats = {
  screened: number;
  by_band: Record<string, number>;
  open_cases: number;
  confirmed_fraud: number;
  false_positives: number;
  false_positive_rate: number | null;
  mean_minutes_to_resolve: number | null;
  decision_latency_ms: { p50: number | null; p95: number | null };
  trend: { date: string; screened: number; review: number; block: number }[];
  top_reasons: { code: string; count: number }[];
  model: { mode: string; version?: string; reason?: string };
};

export default function FraudCenter() {
  const navigate = useNavigate();
  const [status, setStatus] = useState<"open" | "escalated" | "closed" | "">(
    "open",
  );
  const alerts = useV2<{ data: (Decision & { payment: Payment })[] }>(
    `/fraud/alerts?limit=100${status ? `&status=${status}` : ""}`,
  );
  const stats = useV2<Stats>("/fraud/stats?days=30");
  const s = stats.data;

  return (
    <div>
      <PageHeader
        title="Fraud"
        description="Every payment is screened before money moves. Review-band payments hold their funds until an analyst decides."
        actions={
          s && (
            <Badge
              tone={s.model.mode === "model" ? "sky" : "neutral"}
              title={s.model.reason}
            >
              <Cpu className="h-3 w-3" />
              {s.model.mode === "model"
                ? `Model ${s.model.version ?? ""}`
                : "Rules only · no approved model active"}
            </Badge>
          )
        }
      />
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(150px,1fr))] [&>:last-child:nth-child(odd)]:col-span-2 sm:[&>:last-child:nth-child(odd)]:col-span-1">
        <Stat
          loading={stats.loading}
          label="Open cases"
          value={s?.open_cases ?? "—"}
          tone={s?.open_cases ? "amber" : undefined}
        />
        <Stat
          loading={stats.loading}
          label="Screened · 30d"
          value={s?.screened ?? "—"}
          hint={
            s
              ? `${s.by_band.review} review · ${s.by_band.block} blocked`
              : undefined
          }
        />
        <Stat
          loading={stats.loading}
          label="False-positive rate"
          value={pct(s?.false_positive_rate)}
          hint={
            s
              ? `${s.false_positives} FP · ${s.confirmed_fraud} confirmed`
              : undefined
          }
        />
        <Stat
          loading={stats.loading}
          label="Time to resolve"
          value={
            s?.mean_minutes_to_resolve !== null &&
            s?.mean_minutes_to_resolve !== undefined
              ? `${s.mean_minutes_to_resolve}m`
              : "—"
          }
          hint="mean, analyst decisions"
        />
        <Stat
          loading={stats.loading}
          label="Decision latency"
          value={
            s?.decision_latency_ms.p95 !== null &&
            s?.decision_latency_ms.p95 !== undefined
              ? `${s.decision_latency_ms.p95}ms`
              : "—"
          }
          hint={`p50 ${s?.decision_latency_ms.p50 ?? "—"}ms · p95`}
        />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <Card
          pad={false}
          title="Review queue"
          actions={
            <SegTabs
              value={status}
              onChange={setStatus}
              items={[
                { value: "open", label: "Open" },
                { value: "escalated", label: "Escalated" },
                { value: "closed", label: "Closed" },
                { value: "", label: "All" },
              ]}
            />
          }
        >
          <DataTable
            rows={alerts.data?.data}
            loading={alerts.loading}
            error={alerts.error}
            onRetry={alerts.reload}
            rowKey={(a) => a.id}
            onRowClick={(a) => navigate(`/app/fraud/cases/${a.payment_id}`)}
            empty={
              <EmptyState
                title={status === "open" ? "Queue is clear" : "No cases"}
                body={
                  status === "open"
                    ? "Nothing is waiting for review."
                    : undefined
                }
              />
            }
            columns={[
              {
                key: "score",
                header: "Risk",
                render: (a) => <RiskChip score={a.score} reasons={a.rules} />,
              },
              {
                key: "p",
                header: "Payment",
                render: (a) => <IdChip id={a.payment_id} />,
              },
              {
                key: "amt",
                header: "Amount",
                align: "right",
                render: (a) => (
                  <Money
                    amount={a.payment.amount}
                    currency={a.payment.currency}
                  />
                ),
              },
              {
                key: "why",
                header: "Top reason",
                className: "max-w-[320px] whitespace-normal",
                render: (a) => (
                  <span className="line-clamp-1 text-[12px] text-c-muted">
                    {a.rules[0]?.detail ?? a.explanation}
                  </span>
                ),
              },
              {
                key: "st",
                header: "Case",
                render: (a) => <StatusBadge status={a.outcome ?? a.status} />,
              },
              {
                key: "w",
                header: "Age",
                align: "right",
                render: (a) => (
                  <span className="text-[12px] text-c-faint">
                    {timeAgo(a.created_at)}
                  </span>
                ),
              },
            ]}
          />
        </Card>
        <div className="space-y-4">
          <Card title="Flag rate" subtitle="last 30 days">
            {stats.loading ? (
              <div className="skeleton h-[180px]" />
            ) : s?.trend.length ? (
              <FlagBars data={s.trend} />
            ) : (
              <EmptyState title="No screening yet" />
            )}
          </Card>
          <Card title="Top reasons">
            {s?.top_reasons.length ? (
              <ul className="space-y-1.5 text-[12.5px]">
                {s.top_reasons.map((r) => (
                  <li key={r.code} className="flex items-center gap-2">
                    <span className="flex-1 text-c-muted">
                      {r.code.replace(/_/g, " ")}
                    </span>
                    <span className="num">{r.count}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12.5px] text-c-muted">
                No flagged payments in this window.
              </p>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- investigation

type GraphNode = {
  id: string;
  type: string;
  label: string;
  focus?: boolean;
  status?: string;
  amount?: string;
  currency?: string;
  risk?: number | null;
};
type Case = {
  payment: Payment & { events: unknown[] };
  decision: Decision | null;
  customer: {
    owner_ref: string;
    wallet: { id: string; balance: string; currency: string; status: string };
    wallet_age_days: number | null;
    recent_payments: Payment[];
  } | null;
  graph: {
    nodes: GraphNode[];
    edges: { source: string; target: string; kind: string }[];
    summary: {
      customers: number;
      devices: number;
      ips: number;
      related_payments: number;
      shared_devices: number;
    };
  };
};

const NODE_ICON: Record<string, typeof User> = {
  payment: CreditCard,
  wallet: WalletIcon,
  customer: User,
  device: Smartphone,
  ip: Globe,
};

function EntityNode({ data }: NodeProps) {
  const d = data as unknown as GraphNode;
  const Icon = NODE_ICON[d.type] ?? CreditCard;
  return (
    <div
      className={`rounded-md border px-2.5 py-1.5 text-[11px] ${d.focus ? "border-c-amber bg-c-amber-soft" : "border-c-border bg-c-surface"}`}
    >
      <Handle
        type="target"
        position={Position.Left}
        className="!h-1.5 !w-1.5 !border-0 !bg-c-faint"
      />
      <div className="flex items-center gap-1.5">
        <Icon className="h-3 w-3 text-c-muted" />
        <span className="max-w-[130px] truncate font-medium text-c-text">
          {d.type === "payment" && d.amount
            ? `${d.amount} ${d.currency}`
            : d.label}
        </span>
      </div>
      {d.type === "payment" && (
        <div className="num mt-0.5 text-[10px] text-c-faint">
          {d.status}
          {d.risk !== null && d.risk !== undefined ? ` · risk ${d.risk}` : ""}
        </div>
      )}
      <Handle
        type="source"
        position={Position.Right}
        className="!h-1.5 !w-1.5 !border-0 !bg-c-faint"
      />
    </div>
  );
}
const nodeTypes = { entity: EntityNode };
const COLUMN: Record<string, number> = {
  device: 0,
  ip: 0,
  payment: 1,
  wallet: 2,
  customer: 3,
};

function CaseGraph({ graph }: { graph: Case["graph"] }) {
  const { nodes, edges } = useMemo(() => {
    const rows: Record<number, number> = {};
    const ns: Node[] = graph.nodes.map((n) => {
      const col = COLUMN[n.type] ?? 1;
      const row = (rows[col] = (rows[col] ?? -1) + 1);
      return {
        id: n.id,
        type: "entity",
        position: { x: col * 210, y: row * 62 },
        data: n as unknown as Record<string, unknown>,
      };
    });
    const es: Edge[] = graph.edges.map((e, i) => {
      const flip =
        (COLUMN[graph.nodes.find((n) => n.id === e.source)?.type ?? ""] ?? 1) >
        (COLUMN[graph.nodes.find((n) => n.id === e.target)?.type ?? ""] ?? 1);
      return {
        id: `e${i}`,
        source: flip ? e.target : e.source,
        target: flip ? e.source : e.target,
        label: e.kind.replace(/_/g, " "),
        labelStyle: { fontSize: 9, fill: "var(--c-faint)" },
        labelBgStyle: { fill: "var(--c-bg)" },
      };
    });
    return { nodes: ns, edges: es };
  }, [graph]);
  return (
    <div className="h-[380px] rounded-md border border-c-border">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        proOptions={{ hideAttribution: true }}
        nodesDraggable
        nodesConnectable={false}
        minZoom={0.3}
      >
        <Background gap={20} size={1} color="var(--c-border)" />
        <Controls showInteractive={false} />
      </ReactFlow>
    </div>
  );
}

export function Investigation() {
  const { paymentId = "" } = useParams();
  const { can } = useConsole();
  const q = useV2<Case>(`/fraud/cases/${paymentId}`);
  const { busy, run } = useAction();
  const [note, setNote] = useState("");
  const [label, setLabel] = useState("");

  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  const c = q.data;
  if (!c) return <div className="skeleton h-96" />;
  const d = c.decision;
  const open = d && (d.status === "open" || d.status === "escalated");

  const decide = async (action: string) => {
    const r = await run(
      () =>
        post(`/fraud/cases/${paymentId}/decide`, {
          action,
          note: note || undefined,
          label: label || undefined,
        }),
      {
        approve: "Approved: funds released",
        block: "Blocked: funds returned",
        escalate: "Escalated",
        label: "Label saved",
      }[action],
    );
    if (r) {
      setNote("");
      q.reload();
    }
  };

  return (
    <div>
      <Link
        to="/app/fraud"
        className="mb-3 inline-flex items-center gap-1 text-[12px] text-c-muted hover:text-c-text"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Review queue
      </Link>
      <PageHeader
        eyebrow="Investigation"
        title={
          <span className="flex items-center gap-3">
            <Money
              amount={c.payment.amount}
              currency={c.payment.currency}
              size="xl"
            />
            <StatusBadge status={c.payment.status} />
          </span>
        }
        description={
          <>
            Payment{" "}
            <IdChip id={c.payment.id} to={`/app/payments/${c.payment.id}`} /> ·{" "}
            <span className="capitalize">{c.payment.type}</span> ·{" "}
            {fmtDate(c.payment.created_at)}
          </>
        }
      />
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="space-y-4">
          <Card
            title="Why it was flagged"
            actions={
              d && (
                <span className="flex items-center gap-2">
                  <RiskChip score={d.score} />
                  <span className="text-[11px] text-c-faint">
                    {d.model_version === "rules-only"
                      ? "rules only"
                      : d.model_version}
                  </span>
                </span>
              )
            }
          >
            {!d ? (
              <p className="text-c-muted">No screening decision recorded.</p>
            ) : (
              <div className="space-y-3">
                <p className="text-[13px]">{d.explanation}</p>
                {d.rules.length > 0 && (
                  <div className="space-y-1.5">
                    {d.rules.map((r) => (
                      <div key={r.code} className="flex items-center gap-3">
                        <div className="h-1.5 w-24 overflow-hidden rounded-full bg-c-surface">
                          <div
                            className="h-full rounded-full bg-c-amber"
                            style={{ width: `${Math.min(100, r.points * 2)}%` }}
                          />
                        </div>
                        <span className="num w-8 text-right text-[12px] text-c-amber">
                          +{r.points}
                        </span>
                        <span className="text-[12.5px] text-c-muted">
                          {r.detail}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
                <details className="text-[12px]">
                  <summary className="cursor-pointer text-c-faint">
                    Features used
                  </summary>
                  <div className="mt-2 grid gap-x-6 gap-y-1 sm:grid-cols-2">
                    {Object.entries(d.features).map(([k, v]) => (
                      <div key={k} className="flex justify-between gap-2">
                        <span className="text-c-muted">{k}</span>
                        <span className="num">{String(v)}</span>
                      </div>
                    ))}
                  </div>
                </details>
              </div>
            )}
          </Card>
          <Card
            title="Connections"
            subtitle={`${c.graph.summary.related_payments} related payments · ${c.graph.summary.devices} devices · ${c.graph.summary.ips} IPs${c.graph.summary.shared_devices ? ` · ${c.graph.summary.shared_devices} shared device(s)` : ""}`}
          >
            <CaseGraph graph={c.graph} />
          </Card>
        </div>
        <div className="space-y-4">
          <Card title="Decision">
            {d && !open ? (
              <div className="space-y-2 text-[12.5px]">
                <div className="flex justify-between">
                  <span className="text-c-muted">Outcome</span>
                  <StatusBadge status={d.outcome} />
                </div>
                <div className="flex justify-between">
                  <span className="text-c-muted">Label</span>
                  <span>{d.label?.replace(/_/g, " ") ?? "—"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-c-muted">By</span>
                  <span className="num">{d.decided_by ?? "automatic"}</span>
                </div>
              </div>
            ) : null}
            {can("fraud:decide") && d ? (
              <div className="mt-3 space-y-3">
                <Field label="Note">
                  <Textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="What you checked, who you contacted…"
                  />
                </Field>
                <Field label="Label">
                  <Select
                    value={label}
                    onChange={(e) => setLabel(e.target.value)}
                  >
                    <option value="">Default for the action</option>
                    <option value="confirmed_fraud">Confirmed fraud</option>
                    <option value="false_positive">False positive</option>
                    <option value="legitimate">Legitimate</option>
                  </Select>
                </Field>
                {open ? (
                  <div className="grid grid-cols-2 gap-2">
                    <Btn
                      variant="primary"
                      busy={busy}
                      onClick={() => decide("approve")}
                    >
                      Approve
                    </Btn>
                    <Btn
                      variant="danger"
                      busy={busy}
                      onClick={() => decide("block")}
                    >
                      Block
                    </Btn>
                    {d.status === "open" && (
                      <Btn
                        className="col-span-2"
                        busy={busy}
                        onClick={() => decide("escalate")}
                      >
                        Escalate
                      </Btn>
                    )}
                  </div>
                ) : (
                  <Btn
                    className="w-full"
                    busy={busy}
                    disabled={!label}
                    onClick={() => decide("label")}
                  >
                    Save label
                  </Btn>
                )}
              </div>
            ) : !can("fraud:decide") ? (
              <p className="mt-2 text-[12px] text-c-faint">
                Your role can view but not decide cases.
              </p>
            ) : null}
            {d?.note && (
              <pre className="mt-3 whitespace-pre-wrap rounded-md bg-c-bg p-2 text-[11.5px] text-c-muted">
                {d.note}
              </pre>
            )}
          </Card>
          {c.customer && (
            <Card title="Customer">
              <div className="space-y-2 text-[12.5px]">
                <div className="flex justify-between">
                  <span className="text-c-muted">Reference</span>
                  <span className="num">{c.customer.owner_ref}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-c-muted">Wallet</span>
                  <IdChip
                    id={c.customer.wallet.id}
                    to={`/app/accounts/${c.customer.wallet.id}`}
                  />
                </div>
                <div className="flex justify-between">
                  <span className="text-c-muted">Balance</span>
                  <Money
                    amount={c.customer.wallet.balance}
                    currency={c.customer.wallet.currency}
                  />
                </div>
                <div className="flex justify-between">
                  <span className="text-c-muted">Wallet age</span>
                  <span className="num">
                    {c.customer.wallet_age_days ?? "—"} days
                  </span>
                </div>
              </div>
              <div className="mt-3 border-t border-c-border pt-2">
                <div className="mb-1 text-[10.5px] uppercase tracking-wider text-c-faint">
                  Recent payments
                </div>
                {c.customer.recent_payments.length === 0 ? (
                  <p className="text-[12px] text-c-muted">
                    None before this one.
                  </p>
                ) : (
                  c.customer.recent_payments.map((p) => (
                    <Link
                      key={p.id}
                      to={`/app/payments/${p.id}`}
                      className="flex items-center justify-between py-1 text-[12px] hover:text-c-sky"
                    >
                      <span className="capitalize text-c-muted">{p.type}</span>
                      <StatusBadge status={p.status} />
                      <Money amount={p.amount} size="sm" />
                    </Link>
                  ))
                )}
              </div>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
