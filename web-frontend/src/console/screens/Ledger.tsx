import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CheckCircle2, XCircle } from "lucide-react";

import { useV2 } from "../hooks";
import {
  Badge,
  Card,
  DataTable,
  DetailPane,
  EmptyState,
  ErrorState,
  IdChip,
  Money,
  PageHeader,
  SegTabs,
} from "../ui";
import { fmtDate } from "../format";

type Posting = {
  account_code: string;
  account_name: string;
  direction: string;
  amount: string;
  currency: string;
};
type Entry = {
  id: string;
  kind: string;
  reference: string | null;
  payment_id: string | null;
  reverses_id: string | null;
  memo: string | null;
  created_by: string;
  posted_at: string;
  postings: Posting[];
};
type Account = {
  id: string;
  code: string;
  name: string;
  type: string;
  currency: string;
  system_key: string | null;
  balance: string;
};

export default function Ledger() {
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<"entries" | "accounts" | "trial">("entries");
  const selected = params.get("entry");
  const verify = useV2<{ ok: boolean; issues: unknown[] }>("/ledger/verify");

  return (
    <div>
      <PageHeader
        title="Ledger"
        description="The double-entry journal is the source of truth. Posted entries are immutable; corrections are reversals."
        actions={
          verify.data &&
          (verify.data.ok ? (
            <Badge tone="green">
              <CheckCircle2 className="h-3 w-3" /> Integrity verified
            </Badge>
          ) : (
            <Badge tone="red">
              <XCircle className="h-3 w-3" /> {verify.data.issues.length}{" "}
              integrity issue(s)
            </Badge>
          ))
        }
      />
      <div className="mb-3">
        <SegTabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "entries", label: "Journal" },
            { value: "accounts", label: "Chart of accounts" },
            { value: "trial", label: "Trial balance" },
          ]}
        />
      </div>
      {tab === "entries" && (
        <Journal
          selected={selected}
          onSelect={(id) =>
            setParams(id ? { entry: id } : {}, { replace: true })
          }
        />
      )}
      {tab === "accounts" && <Accounts />}
      {tab === "trial" && <Trial />}
      {verify.data && !verify.data.ok && (
        <Card title="Integrity issues" className="mt-4">
          <pre className="num text-[11.5px] text-c-red">
            {JSON.stringify(verify.data.issues, null, 2)}
          </pre>
        </Card>
      )}
    </div>
  );
}

function Journal({
  selected,
  onSelect,
}: {
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  const q = useV2<{ data: Entry[] }>("/ledger/entries?limit=100");
  const one = useV2<Entry>(selected ? `/ledger/entries/${selected}` : null);
  const entry = one.data;
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_400px]">
      <Card pad={false}>
        <DataTable<Entry>
          rows={q.data?.data}
          loading={q.loading}
          error={q.error}
          onRetry={q.reload}
          rowKey={(e) => e.id}
          dense
          onRowClick={(e) => onSelect(e.id)}
          empty={
            <EmptyState
              title="No journal entries"
              body="Entries appear as payments settle."
            />
          }
          columns={[
            {
              key: "when",
              header: "Posted",
              render: (e) => (
                <span className="num text-[12px] text-c-muted">
                  {fmtDate(e.posted_at)}
                </span>
              ),
            },
            { key: "id", header: "Entry", render: (e) => <IdChip id={e.id} /> },
            {
              key: "kind",
              header: "Kind",
              render: (e) => (
                <span>
                  {e.kind}
                  {e.reverses_id && (
                    <Badge tone="amber" className="ml-1.5">
                      reversal
                    </Badge>
                  )}
                </span>
              ),
            },
            {
              key: "pay",
              header: "Payment",
              render: (e) => (
                <IdChip
                  id={e.payment_id}
                  to={
                    e.payment_id ? `/app/payments/${e.payment_id}` : undefined
                  }
                />
              ),
            },
            {
              key: "lines",
              header: "Lines",
              align: "right",
              render: (e) => (
                <span className="num text-c-muted">{e.postings.length}</span>
              ),
            },
            {
              key: "amt",
              header: "Amount",
              align: "right",
              render: (e) => {
                const d = e.postings.filter((p) => p.direction === "debit");
                return d.length ? (
                  <Money amount={d[0].amount} currency={d[0].currency} />
                ) : (
                  "—"
                );
              },
            },
          ]}
        />
      </Card>
      <DetailPane
        open={!!selected}
        title="Entry detail"
        onClose={() => onSelect(null)}
        placeholder={
          <p className="text-[13px] text-c-muted">
            Select an entry to see its postings.
          </p>
        }
      >
        {one.error ? (
          <ErrorState error={one.error} />
        ) : !entry ? (
          <div className="skeleton h-32" />
        ) : (
          <div className="space-y-3 text-[12.5px]">
            <div className="flex justify-between">
              <span className="text-c-muted">Entry</span>
              <IdChip id={entry.id} short={false} />
            </div>
            <div className="flex justify-between">
              <span className="text-c-muted">Kind</span>
              <span>{entry.kind}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-c-muted">Posted by</span>
              <span className="num">{entry.created_by}</span>
            </div>
            {entry.reverses_id && (
              <div className="flex justify-between">
                <span className="text-c-muted">Reverses</span>
                <IdChip id={entry.reverses_id} />
              </div>
            )}
            {entry.memo && <p className="text-c-muted">{entry.memo}</p>}
            <table className="w-full text-[12px]">
              <thead>
                <tr className="border-b border-c-border text-[10.5px] uppercase tracking-wider text-c-faint">
                  <th className="py-1.5 text-left font-medium">Account</th>
                  <th className="py-1.5 pl-3 text-right font-medium">Debit</th>
                  <th className="py-1.5 pl-3 text-right font-medium">Credit</th>
                </tr>
              </thead>
              <tbody>
                {entry.postings.map((p, i) => (
                  <tr key={i} className="border-b border-c-border/60">
                    <td className="py-1.5">
                      <span className="num text-c-faint">{p.account_code}</span>{" "}
                      {p.account_name}
                    </td>
                    <td className="py-1.5 text-right">
                      {p.direction === "debit" ? (
                        <Money amount={p.amount} size="sm" />
                      ) : (
                        ""
                      )}
                    </td>
                    <td className="py-1.5 text-right">
                      {p.direction === "credit" ? (
                        <Money amount={p.amount} size="sm" />
                      ) : (
                        ""
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </DetailPane>
    </div>
  );
}

function Accounts() {
  const q = useV2<{ data: Account[] }>("/ledger/accounts");
  return (
    <Card pad={false}>
      <DataTable<Account>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(a) => a.id}
        dense
        empty={<EmptyState title="No ledger accounts yet" />}
        columns={[
          {
            key: "code",
            header: "Code",
            render: (a) => <span className="num">{a.code}</span>,
          },
          {
            key: "name",
            header: "Name",
            render: (a) => (
              <span>
                {a.name}
                {a.system_key && <Badge className="ml-1.5">system</Badge>}
              </span>
            ),
          },
          {
            key: "type",
            header: "Type",
            render: (a) => (
              <span className="capitalize text-c-muted">{a.type}</span>
            ),
          },
          {
            key: "ccy",
            header: "Currency",
            render: (a) => <span className="text-c-muted">{a.currency}</span>,
          },
          {
            key: "bal",
            header: "Balance",
            align: "right",
            render: (a) => <Money amount={a.balance} currency={a.currency} />,
          },
        ]}
      />
    </Card>
  );
}

function Trial() {
  const q = useV2<{
    data: {
      currency: string;
      total_debits: string;
      total_credits: string;
      balanced: boolean;
    }[];
  }>("/ledger/trial-balance");
  return (
    <Card
      pad={false}
      title="Trial balance"
      subtitle="Total debits equal total credits in every currency when the books balance"
    >
      <DataTable
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        rowKey={(r) => r.currency}
        empty={<EmptyState title="Nothing posted yet" />}
        columns={[
          {
            key: "c",
            header: "Currency",
            render: (r) => <span className="font-medium">{r.currency}</span>,
          },
          {
            key: "d",
            header: "Debits",
            align: "right",
            render: (r) => <Money amount={r.total_debits} />,
          },
          {
            key: "k",
            header: "Credits",
            align: "right",
            render: (r) => <Money amount={r.total_credits} />,
          },
          {
            key: "b",
            header: "Balanced",
            align: "right",
            render: (r) =>
              r.balanced ? (
                <Badge tone="green">balanced</Badge>
              ) : (
                <Badge tone="red">out of balance</Badge>
              ),
          },
        ]}
      />
    </Card>
  );
}
