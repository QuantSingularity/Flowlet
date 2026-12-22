import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Play } from "lucide-react";

import { post } from "../api";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  Card,
  DataTable,
  EmptyState,
  Field,
  IdChip,
  Modal,
  Money,
  PageHeader,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate } from "../format";

type Run = {
  id: string;
  provider: string;
  status: string;
  summary: RunSummary | null;
  started_by: string;
  started_at: string;
  finished_at: string | null;
};
type RunSummary = { counts?: Record<string, number>; needs_attention?: number };
type Item = {
  id: string;
  kind: string;
  payment_id: string | null;
  external_ref: string | null;
  internal_amount: string | null;
  provider_amount: string | null;
  currency: string | null;
  detail: string | null;
  resolution: string;
  resolved_by: string | null;
  note: string | null;
};

export default function Reconciliation() {
  const [params, setParams] = useSearchParams();
  const runs = useV2<{ data: Run[] }>("/reconciliation/runs?limit=50");
  const selected =
    params.get("run") && params.get("run") !== "1"
      ? params.get("run")
      : (runs.data?.data[0]?.id ?? null);
  const detail = useV2<Run & { items: Item[] }>(
    selected ? `/reconciliation/runs/${selected}` : null,
  );
  const { busy, run } = useAction();
  const [resolving, setResolving] = useState<Item | null>(null);
  const [note, setNote] = useState("");

  const start = async () => {
    const r = await run(
      () => post<Run>("/reconciliation/runs", {}),
      "Reconciliation finished",
    );
    if (r) {
      setParams({ run: r.id }, { replace: true });
      runs.reload();
    }
  };
  useEffect(() => {
    if (params.get("run") === "1") start();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const resolve = async () => {
    if (!resolving) return;
    const r = await run(
      () => post(`/reconciliation/items/${resolving.id}/resolve`, { note }),
      "Marked resolved",
    );
    if (r) {
      setResolving(null);
      setNote("");
      detail.reload();
    }
  };

  const attention = (detail.data?.items ?? []).filter(
    (i) => i.resolution === "open",
  );
  const tiles = summaryTiles(detail.data?.summary);

  return (
    <div>
      <PageHeader
        title="Reconciliation"
        description="Compares the ledger and payment records with what providers reported, and lists every difference for someone to resolve."
        actions={
          <Btn
            variant="primary"
            icon={<Play className="h-3.5 w-3.5" />}
            busy={busy}
            onClick={start}
          >
            Run now
          </Btn>
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[300px_minmax(0,1fr)]">
        <Card title="Runs" pad={false}>
          {runs.data?.data.length === 0 ? (
            <EmptyState
              title="No runs yet"
              body="Run a reconciliation to compare provider events with the ledger."
            />
          ) : (
            <ul>
              {(runs.data?.data ?? []).map((r) => (
                <li key={r.id}>
                  <button
                    onClick={() => setParams({ run: r.id }, { replace: true })}
                    className={`flex w-full items-center justify-between border-b border-c-border/60 px-4 py-2.5 text-left hover:bg-c-hover ${r.id === selected ? "bg-c-surface" : ""}`}
                  >
                    <span>
                      <span className="block num text-[12px]">
                        {fmtDate(r.started_at)}
                      </span>
                      <span className="text-[11px] text-c-faint">
                        {r.provider} · {r.started_by}
                      </span>
                    </span>
                    <StatusBadge status={r.status} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
        <div className="space-y-4">
          {tiles.length > 0 && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(140px,1fr))]">
              {tiles.map(([k, v]) => (
                <div
                  key={k}
                  className="rounded-xl border border-c-border bg-c-raised px-3.5 py-2.5"
                >
                  <div className="text-[10.5px] uppercase tracking-wider text-c-faint">
                    {k.replace(/_/g, " ")}
                  </div>
                  <div className="num text-[18px] font-semibold">{v}</div>
                </div>
              ))}
            </div>
          )}
          <Card
            title="Differences"
            subtitle={detail.data ? `${attention.length} open` : undefined}
            pad={false}
          >
            <DataTable<Item>
              rows={detail.data?.items}
              loading={detail.loading}
              error={detail.error}
              rowKey={(i) => i.id}
              dense
              empty={
                <EmptyState
                  title={selected ? "Everything matched" : "Pick a run"}
                  body={
                    selected
                      ? "The ledger and provider records agree for this run."
                      : undefined
                  }
                />
              }
              columns={[
                {
                  key: "k",
                  header: "Kind",
                  render: (i) => (
                    <Badge tone={i.resolution === "open" ? "amber" : "neutral"}>
                      {i.kind.replace(/_/g, " ")}
                    </Badge>
                  ),
                },
                {
                  key: "p",
                  header: "Payment",
                  render: (i) => (
                    <IdChip
                      id={i.payment_id}
                      to={
                        i.payment_id
                          ? `/app/payments/${i.payment_id}`
                          : undefined
                      }
                    />
                  ),
                },
                {
                  key: "x",
                  header: "External ref",
                  render: (i) => (
                    <span className="num text-[12px] text-c-muted">
                      {i.external_ref ?? "—"}
                    </span>
                  ),
                },
                {
                  key: "in",
                  header: "Ledger",
                  align: "right",
                  render: (i) => (
                    <Money amount={i.internal_amount} currency={i.currency} />
                  ),
                },
                {
                  key: "pr",
                  header: "Provider",
                  align: "right",
                  render: (i) => (
                    <Money amount={i.provider_amount} currency={i.currency} />
                  ),
                },
                {
                  key: "d",
                  header: "Detail",
                  className: "min-w-[220px] whitespace-normal",
                  render: (i) => (
                    <span className="text-[12px] text-c-muted">{i.detail}</span>
                  ),
                },
                {
                  key: "r",
                  header: "",
                  align: "right",
                  render: (i) =>
                    i.resolution === "open" ? (
                      <Btn
                        size="sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          setResolving(i);
                        }}
                      >
                        Resolve
                      </Btn>
                    ) : (
                      <span className="text-[11px] text-c-faint">
                        {i.resolution}
                        {i.resolved_by ? ` · ${i.resolved_by}` : ""}
                      </span>
                    ),
                },
              ]}
            />
          </Card>
        </div>
      </div>
      <Modal
        open={!!resolving}
        onOpenChange={(o) => !o && setResolving(null)}
        title="Resolve difference"
        description="Record what you did. Resolving doesn't change the ledger; post a correction or reversal first if one is needed."
      >
        <div className="space-y-3">
          <Field label="Note">
            <Textarea value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setResolving(null)}>
              Cancel
            </Btn>
            <Btn
              variant="primary"
              busy={busy}
              disabled={!note.trim()}
              onClick={resolve}
            >
              Mark resolved
            </Btn>
          </div>
        </div>
      </Modal>
    </div>
  );
}

/** The run summary is `{counts: {kind: n}, needs_attention: n}`; flatten it into labelled tiles. */
function summaryTiles(
  summary: RunSummary | null | undefined,
): [string, number][] {
  if (!summary) return [];
  const tiles: [string, number][] = [];
  if (typeof summary.needs_attention === "number")
    tiles.push(["needs_attention", summary.needs_attention]);
  for (const [k, v] of Object.entries(summary.counts ?? {}))
    if (typeof v === "number") tiles.push([k, v]);
  return tiles.slice(0, 8);
}
