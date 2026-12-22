import { useEffect, useMemo, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";

import { newIdempotencyKey, post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Btn,
  Can,
  Card,
  DataTable,
  EmptyState,
  Field,
  IdChip,
  Input,
  Modal,
  Money,
  PageHeader,
  RiskChip,
  Select,
  SimulatedTag,
  StatusBadge,
} from "../ui";
import { timeAgo } from "../format";

export type Payment = {
  id: string;
  type: string;
  status: string;
  amount: string;
  currency: string;
  source_wallet_id: string | null;
  dest_wallet_id: string | null;
  provider: string | null;
  description: string | null;
  risk_score: number | null;
  risk_band: string | null;
  failure_code: string | null;
  failure_message: string | null;
  created_at: string;
  refunded: string;
  metadata: Record<string, unknown>;
  original_payment_id: string | null;
};
export type Wallet = {
  id: string;
  label: string | null;
  owner_ref: string;
  currency: string;
  balance: string;
  status: string;
};

const STATUSES = [
  "",
  "created",
  "pending",
  "processing",
  "requires_review",
  "succeeded",
  "failed",
  "cancelled",
  "partially_refunded",
  "refunded",
  "reversed",
];
const PAGE = 25;

export default function Payments() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const status = params.get("status") ?? "";
  const type = params.get("type") ?? "";
  const [page, setPage] = useState(0);
  const [creating, setCreating] = useState(params.get("new") === "1");
  useEffect(() => setPage(0), [status, type]);
  const qs = new URLSearchParams({
    limit: String(PAGE),
    offset: String(page * PAGE),
  });
  if (status) qs.set("status", status);
  if (type) qs.set("type", type);
  const q = useV2<{ data: Payment[] }>(`/payments?${qs}`);

  const setFilter = (k: string, v: string) => {
    const next = new URLSearchParams(params);
    if (v) next.set(k, v);
    else next.delete(k);
    next.delete("new");
    setParams(next, { replace: true });
  };

  return (
    <div>
      <PageHeader
        title="Payments"
        description="Every deposit, withdrawal, transfer and refund, with its fraud decision and journal trail."
        actions={
          <Can perm="payments:create">
            <Btn
              variant="primary"
              icon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => setCreating(true)}
            >
              New payment
            </Btn>
          </Can>
        }
      />
      <Card pad={false}>
        <div className="flex flex-wrap items-center gap-2 border-b border-c-border px-3 py-2.5">
          <Select
            aria-label="Status"
            value={status}
            onChange={(e) => setFilter("status", e.target.value)}
            className="min-w-0 flex-1 sm:w-44 sm:flex-none"
          >
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s ? s.replace(/_/g, " ") : "All statuses"}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Type"
            value={type}
            onChange={(e) => setFilter("type", e.target.value)}
            className="min-w-0 flex-1 sm:w-36 sm:flex-none"
          >
            <option value="">All types</option>
            {["deposit", "withdrawal", "transfer", "refund"].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </Select>
          <div className="flex w-full items-center justify-between gap-2 sm:ml-auto sm:w-auto sm:justify-start text-[12px] text-c-faint">
            <Btn
              size="sm"
              variant="ghost"
              disabled={page === 0}
              onClick={() => setPage((p) => p - 1)}
            >
              Previous
            </Btn>
            <span className="num">page {page + 1}</span>
            <Btn
              size="sm"
              variant="ghost"
              disabled={(q.data?.data.length ?? 0) < PAGE}
              onClick={() => setPage((p) => p + 1)}
            >
              Next
            </Btn>
          </div>
        </div>
        <DataTable<Payment>
          rows={q.data?.data}
          loading={q.loading}
          error={q.error}
          onRetry={q.reload}
          rowKey={(p) => p.id}
          onRowClick={(p) => navigate(`/app/payments/${p.id}`)}
          empty={
            <EmptyState
              title={
                status || type
                  ? "No payments match these filters"
                  : "No payments yet"
              }
              body={
                status || type
                  ? "Clear a filter to see more."
                  : "Payments created through the API or this console show up here."
              }
            />
          }
          columns={[
            {
              key: "id",
              header: "Payment",
              render: (p) => <IdChip id={p.id} to={`/app/payments/${p.id}`} />,
            },
            {
              key: "type",
              header: "Type",
              render: (p) => (
                <span className="capitalize text-c-muted">{p.type}</span>
              ),
            },
            {
              key: "amount",
              header: "Amount",
              align: "right",
              render: (p) => (
                <Money
                  amount={
                    p.type === "refund" || p.type === "withdrawal"
                      ? `-${p.amount}`
                      : p.amount
                  }
                  currency={p.currency}
                />
              ),
            },
            {
              key: "status",
              header: "Status",
              render: (p) => <StatusBadge status={p.status} />,
            },
            {
              key: "risk",
              header: "Risk",
              align: "center",
              render: (p) => <RiskChip score={p.risk_score} />,
            },
            {
              key: "provider",
              header: "Provider",
              render: (p) =>
                p.provider ? (
                  <span className="text-c-muted">
                    {p.provider}
                    {p.provider === "sandbox" && (
                      <>
                        {" "}
                        <SimulatedTag label="SIM" />
                      </>
                    )}
                  </span>
                ) : (
                  <span className="text-c-faint">internal</span>
                ),
            },
            {
              key: "when",
              header: "Created",
              align: "right",
              render: (p) => (
                <span className="text-c-muted" title={p.created_at}>
                  {timeAgo(p.created_at)}
                </span>
              ),
            },
          ]}
        />
      </Card>
      <CreatePayment
        open={creating}
        onOpenChange={(o) => {
          setCreating(o);
          if (!o) setFilter("new", "");
        }}
        onCreated={(p) => navigate(`/app/payments/${p.id}`)}
      />
    </div>
  );
}

export function CreatePayment({
  open,
  onOpenChange,
  onCreated,
  presetWallet,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onCreated: (p: Payment) => void;
  presetWallet?: string;
}) {
  const { env } = useConsole();
  const wallets = useV2<{ data: Wallet[] }>(open ? "/wallets?limit=200" : null);
  const [type, setType] = useState("deposit");
  const [wallet, setWallet] = useState(presetWallet ?? "");
  const [dest, setDest] = useState("");
  const [amount, setAmount] = useState("");
  const [description, setDescription] = useState("");
  const [simulate, setSimulate] = useState("succeed");
  const [key, setKey] = useState(newIdempotencyKey());
  const { busy, run } = useAction();
  const list = useMemo(() => wallets.data?.data ?? [], [wallets.data]);
  const src = list.find((w) => w.id === wallet);
  const destinations = useMemo(
    () =>
      list.filter(
        (w) => w.id !== wallet && (!src || w.currency === src.currency),
      ),
    [list, wallet, src],
  );

  useEffect(() => {
    if (open) {
      setKey(newIdempotencyKey());
      setWallet(presetWallet ?? "");
    }
  }, [open, presetWallet]);

  const amountOk = /^\d+(\.\d{1,3})?$/.test(amount) && Number(amount) > 0;
  const valid = src && amountOk && (type !== "transfer" || dest);

  const submit = async () => {
    if (!src) return;
    const body: Record<string, unknown> = {
      type,
      amount,
      currency: src.currency,
      description: description || undefined,
    };
    if (type === "transfer")
      Object.assign(body, { source_wallet_id: src.id, dest_wallet_id: dest });
    else body.wallet_id = src.id;
    if (type !== "transfer" && env === "sandbox") body.metadata = { simulate };
    const p = await run(
      () => post<Payment>("/payments", body, key),
      "Payment created",
    );
    if (p) {
      onOpenChange(false);
      setAmount("");
      setDescription("");
      onCreated(p);
    }
  };

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="New payment"
      description="Goes through fraud screening, limits and the ledger like any API call. Retrying with the same key never double-charges."
    >
      <div className="space-y-3">
        <Field label="Type">
          <Select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="deposit">Deposit (into a wallet)</option>
            <option value="withdrawal">Withdrawal (out of a wallet)</option>
            <option value="transfer">Transfer (wallet to wallet)</option>
          </Select>
        </Field>
        <Field label={type === "transfer" ? "From wallet" : "Wallet"}>
          <Select
            value={wallet}
            onChange={(e) => {
              setWallet(e.target.value);
              setDest("");
            }}
          >
            <option value="">
              {wallets.loading
                ? "Loading wallets…"
                : list.length
                  ? "Choose a wallet"
                  : "No wallets yet: create one in Accounts"}
            </option>
            {list
              .filter((w) => w.status === "active")
              .map((w) => (
                <option key={w.id} value={w.id}>
                  {w.label || w.owner_ref} · {w.currency} · {w.balance}
                </option>
              ))}
          </Select>
        </Field>
        {type === "transfer" && (
          <Field
            label="To wallet"
            hint={src ? `Same currency only (${src.currency}).` : undefined}
          >
            <Select value={dest} onChange={(e) => setDest(e.target.value)}>
              <option value="">Choose a destination</option>
              {destinations.map((w) => (
                <option key={w.id} value={w.id}>
                  {w.label || w.owner_ref} · {w.currency}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <Field
          label={`Amount${src ? ` (${src.currency})` : ""}`}
          error={
            amount && !amountOk ? "Use a positive decimal like 125.00" : null
          }
        >
          <Input
            inputMode="decimal"
            className="num"
            placeholder="0.00"
            value={amount}
            onChange={(e) => setAmount(e.target.value.trim())}
          />
        </Field>
        {type !== "transfer" && env === "sandbox" && (
          <Field
            label="Sandbox outcome"
            hint="The sandbox provider is simulated; pick what it should return."
          >
            <Select
              value={simulate}
              onChange={(e) => setSimulate(e.target.value)}
            >
              <option value="succeed">Succeed</option>
              <option value="pending">Stay pending (settle later)</option>
              <option value="fail">Fail</option>
            </Select>
          </Field>
        )}
        <Field label="Description (optional)">
          <Input
            value={description}
            maxLength={200}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <div className="flex items-center justify-between pt-1">
          <span
            className="num truncate text-[10.5px] text-c-faint"
            title="Idempotency-Key"
          >
            key {key.slice(0, 22)}…
          </span>
          <div className="flex gap-2">
            <Btn variant="ghost" onClick={() => onOpenChange(false)}>
              Cancel
            </Btn>
            <Btn
              variant="primary"
              disabled={!valid}
              busy={busy}
              onClick={submit}
            >
              Create payment
            </Btn>
          </div>
        </div>
      </div>
    </Modal>
  );
}
