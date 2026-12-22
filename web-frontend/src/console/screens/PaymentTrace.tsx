import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ArrowLeft,
  BookOpen,
  ChevronDown,
  Cpu,
  Radio,
  Scale,
  ShieldCheck,
  Undo2,
  Zap,
} from "lucide-react";

import { newIdempotencyKey, post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  Card,
  ErrorState,
  Field,
  IdChip,
  Input,
  JsonBlock,
  Modal,
  Money,
  PageHeader,
  RiskChip,
  SimulatedTag,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate } from "../format";
import { cn } from "@/lib/utils";
import type { Payment } from "./Payments";

type Posting = {
  account_code: string;
  account_name: string;
  direction: string;
  amount: string;
  currency: string;
  ledger_account_id: string;
};
type Entry = {
  id: string;
  kind: string;
  memo: string | null;
  posted_at: string;
  reverses_id: string | null;
  postings: Posting[];
};
type Event = {
  id: string;
  kind: string;
  from_status: string | null;
  to_status: string | null;
  reason: string | null;
  actor: string;
  data: Record<string, unknown>;
  created_at: string;
};
type Decision = {
  score: number;
  band: string;
  model_version: string;
  mode: string;
  explanation: string;
  latency_ms: number;
  rules: { code: string; detail: string; points: number }[];
  features: Record<string, unknown>;
  status: string;
  outcome: string | null;
  label: string | null;
  decided_by: string | null;
  created_at: string;
};
type Trace = {
  payment: Payment & { events: Event[] };
  journal_entries: Entry[];
  refunds: Payment[];
  fraud_decision: Decision | null;
  provider_events: {
    id: string;
    provider: string;
    event_type: string;
    status: string;
    outcome: string;
    detail: string | null;
    received_at: string;
  }[];
  reconciliation: {
    id: string;
    kind: string;
    detail: string | null;
    resolution: string;
    run_id: string;
  }[];
};

type Node = {
  at: string;
  kind: "event" | "fraud" | "journal" | "provider" | "recon" | "refund";
  title: React.ReactNode;
  body?: React.ReactNode;
  raw?: unknown;
};

const ICON = {
  event: Radio,
  fraud: ShieldCheck,
  journal: BookOpen,
  provider: Cpu,
  recon: Scale,
  refund: Undo2,
};
const TINT = {
  event: "text-c-sky",
  fraud: "text-c-amber",
  journal: "text-c-green",
  provider: "text-c-muted",
  recon: "text-c-muted",
  refund: "text-c-muted",
};

function TAccount({ postings }: { postings: Posting[] }) {
  const debits = postings.filter((p) => p.direction === "debit");
  const credits = postings.filter((p) => p.direction === "credit");
  const side = (rows: Posting[]) =>
    rows.map((p, i) => (
      <div key={i} className="flex justify-between gap-3 py-0.5">
        <span className="truncate text-c-muted">
          <span className="num text-c-faint">{p.account_code}</span>{" "}
          {p.account_name}
        </span>
        <Money amount={p.amount} size="sm" />
      </div>
    ));
  return (
    <div className="mt-2 grid grid-cols-2 rounded-md border border-c-border text-[12px]">
      <div className="border-r border-c-border px-3 py-2">
        <div className="mb-1 text-[10.5px] uppercase tracking-wider text-c-faint">
          Debit
        </div>
        {side(debits)}
      </div>
      <div className="px-3 py-2">
        <div className="mb-1 text-[10.5px] uppercase tracking-wider text-c-faint">
          Credit
        </div>
        {side(credits)}
      </div>
    </div>
  );
}

function TimelineNode({ node, last }: { node: Node; last: boolean }) {
  const [open, setOpen] = useState(false);
  const Icon = ICON[node.kind];
  return (
    <li className="relative pl-9">
      {!last && (
        <span
          className="absolute left-[13px] top-7 h-[calc(100%-12px)] w-px bg-c-border"
          aria-hidden="true"
        />
      )}
      <span
        className={cn(
          "absolute left-0 top-0.5 flex h-7 w-7 items-center justify-center rounded-full border border-c-border bg-c-raised",
          TINT[node.kind],
        )}
      >
        <Icon className="h-3.5 w-3.5" />
      </span>
      <div className="pb-5">
        <div className="flex flex-wrap items-center gap-2">
          <div className="text-[13px] font-medium text-c-text">
            {node.title}
          </div>
          <span className="num ml-auto text-[11px] text-c-faint">
            {fmtDate(node.at)}
          </span>
        </div>
        {node.body && (
          <div className="mt-1 text-[12.5px] text-c-muted">{node.body}</div>
        )}
        {node.raw !== undefined && (
          <>
            <button
              onClick={() => setOpen((o) => !o)}
              className="mt-1 inline-flex items-center gap-1 text-[11px] text-c-faint hover:text-c-text"
              aria-expanded={open}
            >
              <ChevronDown
                className={cn(
                  "h-3 w-3 transition-transform",
                  open && "rotate-180",
                )}
              />{" "}
              raw
            </button>
            {open && (
              <div className="mt-2">
                <JsonBlock value={node.raw} />
              </div>
            )}
          </>
        )}
      </div>
    </li>
  );
}

export default function PaymentTrace() {
  const { id = "" } = useParams();
  const { can } = useConsole();
  const q = useV2<Trace>(`/payments/${id}/trace`);
  const { busy, run } = useAction();
  const [dialog, setDialog] = useState<
    null | "refund" | "reverse" | "approve" | "block"
  >(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");

  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  const t = q.data;
  if (!t)
    return (
      <div className="space-y-3">
        <div className="skeleton h-8 w-72" />
        <div className="skeleton h-64" />
      </div>
    );
  const p = t.payment;

  const nodes: Node[] = [
    ...p.events.map((e): Node => ({
      at: e.created_at,
      kind: "event",
      title: e.to_status ? (
        <>
          Status <StatusBadge status={e.from_status} /> →{" "}
          <StatusBadge status={e.to_status} />
        </>
      ) : (
        e.kind.replace(/_/g, " ")
      ),
      body: (
        <>
          {e.reason && <span>{e.reason} · </span>}
          <span className="num text-[11.5px]">{e.actor}</span>
        </>
      ),
      raw: Object.keys(e.data ?? {}).length ? e.data : undefined,
    })),
    ...(t.fraud_decision
      ? [
          {
            at: t.fraud_decision.created_at,
            kind: "fraud" as const,
            title: (
              <>
                Fraud decision <RiskChip score={t.fraud_decision.score} />{" "}
                <Badge tone="neutral">{t.fraud_decision.band}</Badge>
                <span className="text-[11px] text-c-faint">
                  {t.fraud_decision.model_version === "rules-only"
                    ? "rules only"
                    : t.fraud_decision.model_version}{" "}
                  · {t.fraud_decision.latency_ms} ms
                </span>
              </>
            ),
            body: (
              <div className="space-y-1">
                <p>{t.fraud_decision.explanation}</p>
                {t.fraud_decision.rules.length > 0 && (
                  <ul className="space-y-0.5">
                    {t.fraud_decision.rules.map((r) => (
                      <li key={r.code} className="flex gap-2">
                        <span className="num text-c-amber">+{r.points}</span>
                        {r.detail}
                      </li>
                    ))}
                  </ul>
                )}
                {t.fraud_decision.outcome && (
                  <p className="text-[11.5px]">
                    Outcome: <StatusBadge status={t.fraud_decision.outcome} />
                    {t.fraud_decision.decided_by && (
                      <>
                        {" "}
                        by{" "}
                        <span className="num">
                          {t.fraud_decision.decided_by}
                        </span>
                      </>
                    )}
                  </p>
                )}
              </div>
            ),
            raw: t.fraud_decision.features,
          },
        ]
      : []),
    ...t.journal_entries.map((e): Node => ({
      at: e.posted_at,
      kind: "journal",
      title: (
        <>
          Journal entry <span className="text-c-muted">{e.kind}</span>{" "}
          <IdChip id={e.id} to={`/app/ledger?entry=${e.id}`} />
          {e.reverses_id && <Badge tone="amber">reversal</Badge>}
        </>
      ),
      body: (
        <>
          <TAccount postings={e.postings} />
          {e.memo && <p className="mt-1 text-[11.5px]">{e.memo}</p>}
        </>
      ),
    })),
    ...t.provider_events.map((e): Node => ({
      at: e.received_at,
      kind: "provider",
      title: (
        <>
          Provider webhook{" "}
          <span className="num text-c-muted">
            {e.provider}:{e.event_type}
          </span>{" "}
          <StatusBadge status={e.status} />
          {e.provider === "sandbox" && <SimulatedTag />}
        </>
      ),
      body: e.detail ?? e.outcome,
      raw: e,
    })),
    ...t.reconciliation.map((r): Node => ({
      at: p.created_at,
      kind: "recon",
      title: (
        <>
          Reconciliation{" "}
          <Badge tone={r.resolution === "open" ? "amber" : "neutral"}>
            {r.kind.replace(/_/g, " ")}
          </Badge>
        </>
      ),
      body: (
        <>
          {r.detail} ·{" "}
          <Link
            className="text-c-sky"
            to={`/app/reconciliation?run=${r.run_id}`}
          >
            open run
          </Link>
        </>
      ),
    })),
    ...t.refunds.map((r): Node => ({
      at: r.created_at,
      kind: "refund",
      title: (
        <>
          Refund <IdChip id={r.id} to={`/app/payments/${r.id}`} />{" "}
          <Money amount={r.amount} currency={r.currency} />{" "}
          <StatusBadge status={r.status} />
        </>
      ),
    })),
  ].sort((a, b) => a.at.localeCompare(b.at));

  const canRefund =
    can("payments:refund") &&
    ["succeeded", "partially_refunded"].includes(p.status) &&
    p.type !== "refund";
  const canReverse =
    can("ledger:reverse") && p.status === "succeeded" && p.type === "transfer";
  const inReview = can("fraud:decide") && p.status === "requires_review";

  const act = async () => {
    const path = `/payments/${p.id}/${dialog}`;
    const body: Record<string, unknown> = {
      reason: reason || undefined,
      note: reason || undefined,
    };
    if (dialog === "refund" && amount) body.amount = amount;
    const ok = await run(
      () => post(path, body, newIdempotencyKey(dialog ?? "action")),
      dialog === "refund"
        ? "Refund created"
        : dialog === "reverse"
          ? "Payment reversed"
          : dialog === "approve"
            ? "Payment approved"
            : "Payment blocked",
    );
    if (ok) {
      setDialog(null);
      setAmount("");
      setReason("");
      q.reload();
    }
  };

  return (
    <div>
      <Link
        to="/app/payments"
        className="mb-3 inline-flex items-center gap-1 text-[12px] text-c-muted hover:text-c-text"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Payments
      </Link>
      <PageHeader
        eyebrow={
          <span className="num normal-case tracking-normal">{p.id}</span>
        }
        title={
          <span className="flex items-center gap-3">
            <Money amount={p.amount} currency={p.currency} size="xl" />
            <StatusBadge status={p.status} />
          </span>
        }
        description={
          <span className="capitalize">
            {p.type}
            {p.description ? ` · ${p.description}` : ""}
          </span>
        }
        actions={
          <>
            {inReview && (
              <>
                <Btn variant="primary" onClick={() => setDialog("approve")}>
                  Approve
                </Btn>
                <Btn variant="danger" onClick={() => setDialog("block")}>
                  Block
                </Btn>
              </>
            )}
            {canRefund && (
              <Btn
                onClick={() => setDialog("refund")}
                icon={<Undo2 className="h-3.5 w-3.5" />}
              >
                Refund
              </Btn>
            )}
            {canReverse && (
              <Btn variant="danger" onClick={() => setDialog("reverse")}>
                Reverse
              </Btn>
            )}
          </>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
        <Card
          title="Trace"
          subtitle="Every event that touched this payment, in order"
        >
          {nodes.length ? (
            <ol>
              {nodes.map((n, i) => (
                <TimelineNode key={i} node={n} last={i === nodes.length - 1} />
              ))}
            </ol>
          ) : (
            <p className="text-c-muted">No events recorded.</p>
          )}
        </Card>
        <div className="space-y-4">
          <Card title="Details">
            <dl className="space-y-2 text-[12.5px]">
              {[
                [
                  "Source",
                  p.source_wallet_id ? (
                    <IdChip
                      id={p.source_wallet_id}
                      to={`/app/accounts/${p.source_wallet_id}`}
                    />
                  ) : (
                    "—"
                  ),
                ],
                [
                  "Destination",
                  p.dest_wallet_id ? (
                    <IdChip
                      id={p.dest_wallet_id}
                      to={`/app/accounts/${p.dest_wallet_id}`}
                    />
                  ) : (
                    "—"
                  ),
                ],
                [
                  "Provider",
                  p.provider ? (
                    <span>
                      {p.provider}{" "}
                      {p.provider === "sandbox" && <SimulatedTag label="SIM" />}
                    </span>
                  ) : (
                    "internal"
                  ),
                ],
                [
                  "Risk",
                  <RiskChip
                    key="r"
                    score={p.risk_score}
                    reasons={t.fraud_decision?.rules}
                  />,
                ],
                [
                  "Refunded",
                  <Money key="rf" amount={p.refunded} currency={p.currency} />,
                ],
                [
                  "Original",
                  p.original_payment_id ? (
                    <IdChip
                      id={p.original_payment_id}
                      to={`/app/payments/${p.original_payment_id}`}
                    />
                  ) : (
                    "—"
                  ),
                ],
                [
                  "Created",
                  <span key="c" className="num">
                    {fmtDate(p.created_at)}
                  </span>,
                ],
              ].map(([k, v], i) => (
                <div
                  key={i}
                  className="flex items-center justify-between gap-3"
                >
                  <dt className="text-c-muted">{k}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            {p.failure_code && (
              <div className="mt-3 rounded-md bg-c-red-soft px-3 py-2 text-[12px] text-c-red">
                <span className="num">{p.failure_code}</span>:{" "}
                {p.failure_message}
              </div>
            )}
          </Card>
          {Object.keys(p.metadata ?? {}).length > 0 && (
            <Card title="Metadata">
              <JsonBlock value={p.metadata} />
            </Card>
          )}
          {t.fraud_decision?.status === "open" && (
            <Link
              to={`/app/fraud/cases/${p.id}`}
              className="flex items-center gap-2 rounded-lg border border-c-amber/40 bg-c-amber-soft px-4 py-3 text-[12.5px] text-c-amber"
            >
              <Zap className="h-4 w-4" /> Open the investigation for this
              payment
            </Link>
          )}
        </div>
      </div>

      <Modal
        open={dialog !== null}
        onOpenChange={(o) => !o && setDialog(null)}
        title={
          {
            refund: "Refund payment",
            reverse: "Reverse transfer",
            approve: "Approve payment",
            block: "Block payment",
          }[dialog ?? "refund"]
        }
        description={
          {
            refund:
              "Creates a refund that posts its own journal entry. Leave the amount empty for a full refund.",
            reverse:
              "Posts an equal and opposite journal entry. The original stays in the ledger.",
            approve: "Releases the held funds and lets the payment continue.",
            block: "Returns the held funds and fails the payment.",
          }[dialog ?? "refund"]
        }
      >
        <div className="space-y-3">
          {dialog === "refund" && (
            <Field
              label={`Amount (${p.currency})`}
              hint="Empty = remaining amount"
            >
              <Input
                className="num"
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value.trim())}
                placeholder={p.amount}
              />
            </Field>
          )}
          <Field
            label={
              dialog === "approve" || dialog === "block" ? "Note" : "Reason"
            }
            hint="Recorded in the audit log"
          >
            <Textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setDialog(null)}>
              Cancel
            </Btn>
            <Btn
              variant={
                dialog === "block" || dialog === "reverse"
                  ? "danger"
                  : "primary"
              }
              busy={busy}
              disabled={dialog === "reverse" && !reason}
              onClick={act}
            >
              Confirm
            </Btn>
          </div>
        </div>
      </Modal>
    </div>
  );
}
