import { useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { ArrowLeft, Lock, Plus, Unlock } from "lucide-react";

import { post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Btn,
  Can,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  Field,
  IdChip,
  Input,
  Modal,
  Money,
  PageHeader,
  Select,
  Stat,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate, timeAgo } from "../format";
import { CreatePayment, type Payment, type Wallet } from "./Payments";

type WalletFull = Wallet & {
  daily_limit: string | null;
  ledger_account_id: string;
  created_at?: string;
};

export default function Accounts() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [currency, setCurrency] = useState("");
  const [creating, setCreating] = useState(params.get("new") === "1");
  const q = useV2<{ data: WalletFull[]; total: number }>(
    `/wallets?limit=200${currency ? `&currency=${currency}` : ""}`,
  );
  const currencies = Array.from(
    new Set((q.data?.data ?? []).map((w) => w.currency)),
  );

  return (
    <div>
      <PageHeader
        title="Accounts"
        description="Customer wallets. Each is backed by its own ledger account; balances are projections of posted journal entries."
        actions={
          <Can perm="wallets:manage">
            <Btn
              variant="primary"
              icon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => setCreating(true)}
            >
              New wallet
            </Btn>
          </Can>
        }
      />
      <Card pad={false}>
        <div className="flex items-center gap-2 border-b border-c-border px-3 py-2.5">
          <Select
            aria-label="Currency"
            value={currency}
            onChange={(e) => setCurrency(e.target.value)}
            className="w-36"
          >
            <option value="">All currencies</option>
            {currencies.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </Select>
          <span className="ml-auto num text-[12px] text-c-faint">
            {q.data?.total ?? 0} wallets
          </span>
        </div>
        <DataTable<WalletFull>
          rows={q.data?.data}
          loading={q.loading}
          error={q.error}
          onRetry={q.reload}
          rowKey={(w) => w.id}
          onRowClick={(w) => navigate(`/app/accounts/${w.id}`)}
          empty={
            <EmptyState
              title="No wallets yet"
              body="Create a wallet for a customer, then fund it with a deposit."
            />
          }
          columns={[
            {
              key: "label",
              header: "Wallet",
              render: (w) => (
                <div>
                  <div className="font-medium">{w.label || w.owner_ref}</div>
                  <IdChip id={w.id} />
                </div>
              ),
            },
            {
              key: "owner",
              header: "Customer ref",
              render: (w) => (
                <span className="num text-[12px] text-c-muted">
                  {w.owner_ref}
                </span>
              ),
            },
            {
              key: "status",
              header: "Status",
              render: (w) => <StatusBadge status={w.status} />,
            },
            {
              key: "limit",
              header: "Daily limit",
              align: "right",
              render: (w) =>
                w.daily_limit ? (
                  <Money amount={w.daily_limit} currency={w.currency} />
                ) : (
                  <span className="text-c-faint">none</span>
                ),
            },
            {
              key: "balance",
              header: "Balance",
              align: "right",
              render: (w) => (
                <Money
                  amount={w.balance}
                  currency={w.currency}
                  className="font-medium"
                />
              ),
            },
          ]}
        />
      </Card>
      <CreateWallet
        open={creating}
        onOpenChange={(o) => {
          setCreating(o);
          if (!o && params.get("new")) setParams({}, { replace: true });
        }}
        onCreated={(w) => navigate(`/app/accounts/${w.id}`)}
      />
    </div>
  );
}

function CreateWallet({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onCreated: (w: Wallet) => void;
}) {
  const [owner, setOwner] = useState("");
  const [label, setLabel] = useState("");
  const [currency, setCurrency] = useState("EUR");
  const [limit, setLimit] = useState("");
  const { busy, run } = useAction();
  const submit = async () => {
    const w = await run(
      () =>
        post<Wallet>("/wallets", {
          owner_ref: owner,
          label: label || undefined,
          currency,
          daily_limit: limit || undefined,
        }),
      "Wallet created",
    );
    if (w) {
      onOpenChange(false);
      setOwner("");
      setLabel("");
      setLimit("");
      onCreated(w);
    }
  };
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="New wallet"
      description="One currency per wallet. Use your own customer id as the reference."
    >
      <div className="space-y-3">
        <Field
          label="Customer reference"
          hint="Your id for this customer, e.g. cust_1042"
        >
          <Input value={owner} onChange={(e) => setOwner(e.target.value)} />
        </Field>
        <Field label="Label (optional)">
          <Input value={label} onChange={(e) => setLabel(e.target.value)} />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Currency">
            <Select
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
            >
              {["EUR", "USD", "GBP", "CHF", "JPY", "SEK", "BHD"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </Select>
          </Field>
          <Field label="Daily limit (optional)">
            <Input
              className="num"
              inputMode="decimal"
              value={limit}
              onChange={(e) => setLimit(e.target.value.trim())}
            />
          </Field>
        </div>
        <div className="flex justify-end gap-2 pt-1">
          <Btn variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Btn>
          <Btn
            variant="primary"
            busy={busy}
            disabled={!owner.trim()}
            onClick={submit}
          >
            Create wallet
          </Btn>
        </div>
      </div>
    </Modal>
  );
}

type StatementRow = {
  entry_id: string;
  kind: string;
  payment_id: string | null;
  posted_at: string;
  memo: string | null;
  amount: string;
};

export function WalletDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { can } = useConsole();
  const w = useV2<WalletFull>(`/wallets/${id}`);
  const st = useV2<{ data: StatementRow[] }>(
    `/wallets/${id}/statement?limit=100`,
  );
  const pays = useV2<{ data: Payment[] }>(`/payments?wallet_id=${id}&limit=10`);
  const [freeze, setFreeze] = useState(false);
  const [paying, setPaying] = useState(false);
  const [reason, setReason] = useState("");
  const { busy, run } = useAction();

  if (w.error) return <ErrorState error={w.error} onRetry={w.reload} />;
  const wallet = w.data;
  if (!wallet) return <div className="skeleton h-40" />;
  const frozen = wallet.status === "frozen";

  const toggle = async () => {
    const r = await run(
      () =>
        post(`/wallets/${id}/${frozen ? "unfreeze" : "freeze"}`, { reason }),
      frozen ? "Wallet unfrozen" : "Wallet frozen",
    );
    if (r) {
      setFreeze(false);
      setReason("");
      w.reload();
    }
  };

  return (
    <div>
      <Link
        to="/app/accounts"
        className="mb-3 inline-flex items-center gap-1 text-[12px] text-c-muted hover:text-c-text"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Accounts
      </Link>
      <PageHeader
        eyebrow={
          <span className="num normal-case tracking-normal">{wallet.id}</span>
        }
        title={
          <span className="flex items-center gap-3">
            {wallet.label || wallet.owner_ref}
            <StatusBadge status={wallet.status} />
          </span>
        }
        description={
          <>
            Customer <span className="num">{wallet.owner_ref}</span>
          </>
        }
        actions={
          <>
            {can("payments:create") && !frozen && (
              <Btn variant="primary" onClick={() => setPaying(true)}>
                New payment
              </Btn>
            )}
            {can("wallets:manage") && (
              <Btn
                variant={frozen ? "secondary" : "danger"}
                icon={
                  frozen ? (
                    <Unlock className="h-3.5 w-3.5" />
                  ) : (
                    <Lock className="h-3.5 w-3.5" />
                  )
                }
                onClick={() => setFreeze(true)}
              >
                {frozen ? "Unfreeze" : "Freeze"}
              </Btn>
            )}
          </>
        }
      />
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(150px,1fr))] [&>:last-child:nth-child(odd)]:col-span-2 sm:[&>:last-child:nth-child(odd)]:col-span-1">
        <Stat
          label="Balance"
          value={
            <Money
              amount={wallet.balance}
              currency={wallet.currency}
              size="xl"
            />
          }
        />
        <Stat
          label="Daily limit"
          value={
            wallet.daily_limit ? (
              <Money
                amount={wallet.daily_limit}
                currency={wallet.currency}
                size="xl"
              />
            ) : (
              "none"
            )
          }
        />
        <Stat
          label="Ledger account"
          value={<IdChip id={wallet.ledger_account_id} />}
          hint="liability: funds held for the customer"
        />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <Card
          title="Statement"
          subtitle="Postings on this wallet's ledger account, newest first"
          pad={false}
        >
          <DataTable<StatementRow>
            rows={st.data?.data}
            loading={st.loading}
            error={st.error}
            rowKey={(r) => r.entry_id + r.posted_at}
            dense
            empty={
              <EmptyState
                title="No postings yet"
                body="Fund the wallet with a deposit."
              />
            }
            onRowClick={(r) =>
              r.payment_id && navigate(`/app/payments/${r.payment_id}`)
            }
            columns={[
              {
                key: "when",
                header: "Posted",
                render: (r) => (
                  <span className="num text-[12px] text-c-muted">
                    {fmtDate(r.posted_at)}
                  </span>
                ),
              },
              {
                key: "kind",
                header: "Entry",
                render: (r) => <span className="text-c-muted">{r.kind}</span>,
              },
              {
                key: "pay",
                header: "Payment",
                render: (r) => (
                  <IdChip
                    id={r.payment_id}
                    to={
                      r.payment_id ? `/app/payments/${r.payment_id}` : undefined
                    }
                  />
                ),
              },
              {
                key: "amt",
                header: "Amount",
                align: "right",
                render: (r) => (
                  <Money
                    amount={r.amount}
                    currency={wallet.currency}
                    className={r.amount.startsWith("-") ? "" : "text-c-green"}
                  />
                ),
              },
            ]}
          />
        </Card>
        <Card title="Recent payments" pad={false}>
          <DataTable<Payment>
            rows={pays.data?.data}
            loading={pays.loading}
            error={pays.error}
            rowKey={(p) => p.id}
            dense
            onRowClick={(p) => navigate(`/app/payments/${p.id}`)}
            empty={<EmptyState title="No payments" />}
            columns={[
              {
                key: "t",
                header: "Type",
                render: (p) => (
                  <span className="capitalize text-c-muted">{p.type}</span>
                ),
              },
              {
                key: "s",
                header: "Status",
                render: (p) => <StatusBadge status={p.status} />,
              },
              {
                key: "a",
                header: "Amount",
                align: "right",
                render: (p) => <Money amount={p.amount} />,
              },
              {
                key: "w",
                header: "",
                align: "right",
                render: (p) => (
                  <span className="text-[11px] text-c-faint">
                    {timeAgo(p.created_at)}
                  </span>
                ),
              },
            ]}
          />
        </Card>
      </div>
      <Modal
        open={freeze}
        onOpenChange={setFreeze}
        title={frozen ? "Unfreeze wallet" : "Freeze wallet"}
        description={
          frozen
            ? "Payments can move through this wallet again."
            : "Blocks new payments in and out. Existing balances are untouched."
        }
      >
        <div className="space-y-3">
          <Field label="Reason" hint="Required; recorded in the audit log">
            <Textarea
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setFreeze(false)}>
              Cancel
            </Btn>
            <Btn
              variant={frozen ? "primary" : "danger"}
              busy={busy}
              disabled={!reason.trim()}
              onClick={toggle}
            >
              {frozen ? "Unfreeze" : "Freeze"}
            </Btn>
          </div>
        </div>
      </Modal>
      <CreatePayment
        open={paying}
        onOpenChange={setPaying}
        presetWallet={wallet.id}
        onCreated={(p) => navigate(`/app/payments/${p.id}`)}
      />
    </div>
  );
}
