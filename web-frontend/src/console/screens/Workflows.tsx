import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, GitBranch, Plus } from "lucide-react";

import { post } from "../api";
import { useConsole } from "../useConsole";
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
  Input,
  JsonBlock,
  Modal,
  PageHeader,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate, timeAgo } from "../format";

export type Graph = {
  nodes: {
    id: string;
    type: string;
    config: Record<string, unknown>;
    position?: { x: number; y: number };
  }[];
  edges: { source: string; target: string; branch?: string | null }[];
};
export type Definition = {
  id: string;
  name: string;
  description: string | null;
  status: string;
  trigger_event: string | null;
  active_version_id: string | null;
  template: string | null;
  created_by: string;
  updated_at: string;
  draft_graph?: Graph;
};
export type Step = {
  id: string;
  seq: number;
  node_id: string;
  node_type: string;
  status: string;
  output: Record<string, unknown> | null;
  error: string | null;
  started_at: string;
};
export type Run = {
  id: string;
  definition_id: string;
  mode: string;
  status: string;
  trigger: string;
  started_by: string;
  current_node: string | null;
  error: string | null;
  context: { log?: { at: string; message: string }[]; input?: unknown };
  created_at: string;
  finished_at: string | null;
  steps?: Step[];
};
type Template = {
  key: string;
  name: string;
  description: string;
  graph: Graph;
};

export default function Workflows() {
  const navigate = useNavigate();
  const { can } = useConsole();
  const list = useV2<{ data: Definition[] }>("/workflows?limit=100");
  const runs = useV2<{ data: Run[] }>("/workflow-runs?limit=20");
  const templates = useV2<{ data: Template[] }>("/workflow-templates");
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const { busy, run } = useAction();
  const names = Object.fromEntries(
    (list.data?.data ?? []).map((d) => [d.id, d.name]),
  );

  const create = async (template?: string) => {
    const d = await run(
      () => post<Definition>("/workflows", template ? { template } : { name }),
      "Workflow created",
    );
    if (d) navigate(`/app/workflows/${d.id}`);
  };

  return (
    <div>
      <PageHeader
        title="Workflows"
        description="Automate operations with versioned flows. Money-moving steps go through the same screening, limits and ledger as any payment."
        actions={
          can("workflows:manage") && (
            <Btn
              variant="primary"
              icon={<Plus className="h-3.5 w-3.5" />}
              onClick={() => setCreating(true)}
            >
              New workflow
            </Btn>
          )
        }
      />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <Card pad={false} title="Workflows">
          <DataTable<Definition>
            rows={list.data?.data}
            loading={list.loading}
            error={list.error}
            onRetry={list.reload}
            rowKey={(d) => d.id}
            onRowClick={(d) => navigate(`/app/workflows/${d.id}`)}
            empty={
              <EmptyState
                icon={<GitBranch className="h-4 w-4" />}
                title="No workflows yet"
                body="Start from a template below or a blank canvas."
              />
            }
            columns={[
              {
                key: "n",
                header: "Name",
                render: (d) => <span className="font-medium">{d.name}</span>,
              },
              {
                key: "t",
                header: "Trigger",
                render: (d) => (
                  <span className="num text-[12px] text-c-muted">
                    {d.trigger_event ?? "manual"}
                  </span>
                ),
              },
              {
                key: "s",
                header: "Status",
                render: (d) => <StatusBadge status={d.status} />,
              },
              {
                key: "u",
                header: "Updated",
                align: "right",
                render: (d) => (
                  <span className="text-[12px] text-c-faint">
                    {timeAgo(d.updated_at)}
                  </span>
                ),
              },
            ]}
          />
        </Card>
        <Card pad={false} title="Recent runs">
          <DataTable<Run>
            rows={runs.data?.data}
            loading={runs.loading}
            error={runs.error}
            rowKey={(r) => r.id}
            dense
            onRowClick={(r) => navigate(`/app/workflow-runs/${r.id}`)}
            empty={<EmptyState title="No runs yet" />}
            columns={[
              {
                key: "w",
                header: "Workflow",
                render: (r) => (
                  <span className="line-clamp-1">
                    {names[r.definition_id] ?? "—"}
                  </span>
                ),
              },
              {
                key: "s",
                header: "Status",
                render: (r) => (
                  <span className="flex items-center gap-1">
                    <StatusBadge status={r.status} />
                    {r.mode === "simulate" && <Badge>sim</Badge>}
                  </span>
                ),
              },
              {
                key: "a",
                header: "",
                align: "right",
                render: (r) => (
                  <span className="text-[11px] text-c-faint">
                    {timeAgo(r.created_at)}
                  </span>
                ),
              },
            ]}
          />
        </Card>
      </div>
      {can("workflows:manage") && (
        <div className="mt-6">
          <h2 className="mb-3 text-[13px] font-semibold">Templates</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {(templates.data?.data ?? []).map((t) => (
              <div
                key={t.key}
                className="flex flex-col rounded-lg border border-c-border bg-c-raised p-4"
              >
                <div className="text-[13px] font-semibold">{t.name}</div>
                <p className="mt-1 flex-1 text-[12px] text-c-muted">
                  {t.description}
                </p>
                <div className="mt-3 flex items-center justify-between">
                  <span className="num text-[11px] text-c-faint">
                    {t.graph.nodes.length} steps
                  </span>
                  <Btn size="sm" busy={busy} onClick={() => create(t.key)}>
                    Use template
                  </Btn>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
      <Modal
        open={creating}
        onOpenChange={setCreating}
        title="New workflow"
        description="Starts as a draft with a manual trigger."
      >
        <div className="space-y-3">
          <Field label="Name">
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setCreating(false)}>
              Cancel
            </Btn>
            <Btn
              variant="primary"
              busy={busy}
              disabled={!name.trim()}
              onClick={() => create()}
            >
              Create
            </Btn>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export function WorkflowRunView() {
  const { id = "" } = useParams();
  const { can } = useConsole();
  const q = useV2<Run>(`/workflow-runs/${id}`);
  const [note, setNote] = useState("");
  const { busy, run } = useAction();
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  const r = q.data;
  if (!r) return <div className="skeleton h-64" />;
  const decide = async (approve: boolean) => {
    const out = await run(
      () =>
        post(`/workflow-runs/${id}/${approve ? "approve" : "reject"}`, {
          note: note || undefined,
        }),
      approve ? "Approved" : "Rejected",
    );
    if (out) q.reload();
  };
  return (
    <div>
      <Link
        to={`/app/workflows/${r.definition_id}`}
        className="mb-3 inline-flex items-center gap-1 text-[12px] text-c-muted hover:text-c-text"
      >
        <ArrowLeft className="h-3.5 w-3.5" /> Workflow
      </Link>
      <PageHeader
        eyebrow={
          <span className="num normal-case tracking-normal">{r.id}</span>
        }
        title={
          <span className="flex items-center gap-3">
            Run <StatusBadge status={r.status} />
            {r.mode === "simulate" && (
              <Badge tone="sky">simulation · nothing moved</Badge>
            )}
          </span>
        }
        description={
          <>
            Triggered by <span className="num">{r.trigger}</span> · started by{" "}
            <span className="num">{r.started_by}</span> ·{" "}
            {fmtDate(r.created_at)}
          </>
        }
      />
      {r.status === "waiting_approval" && (
        <Card className="mb-4 border-c-amber/50" title="Waiting for approval">
          {can("workflows:run") ? (
            <div className="space-y-3">
              <p className="text-[12.5px] text-c-muted">
                The person who started the run can't approve it.
              </p>
              <Field label="Note">
                <Textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </Field>
              <div className="flex gap-2">
                <Btn variant="primary" busy={busy} onClick={() => decide(true)}>
                  Approve and continue
                </Btn>
                <Btn variant="danger" busy={busy} onClick={() => decide(false)}>
                  Reject
                </Btn>
              </div>
            </div>
          ) : (
            <p className="text-[12.5px] text-c-muted">
              Someone with workflows:run must decide.
            </p>
          )}
        </Card>
      )}
      {r.error && (
        <div className="mb-4 rounded-md bg-c-red-soft px-4 py-2.5 text-[12.5px] text-c-red">
          {r.error}
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_360px]">
        <Card title="Steps" pad={false}>
          <ol>
            {(r.steps ?? []).map((s) => (
              <li
                key={s.id}
                className="border-b border-c-border/60 px-4 py-3 last:border-0"
              >
                <div className="flex items-center gap-2">
                  <span className="num w-5 text-[11px] text-c-faint">
                    {s.seq}
                  </span>
                  <span className="font-medium">{s.node_id}</span>
                  <span className="text-[11px] text-c-faint">
                    {s.node_type}
                  </span>
                  <span className="ml-auto">
                    <StatusBadge status={s.status} />
                  </span>
                </div>
                {s.error && (
                  <p className="ml-7 mt-1 text-[12px] text-c-red">{s.error}</p>
                )}
                {s.output && Object.keys(s.output).length > 0 && (
                  <div className="ml-7 mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-[11.5px] text-c-muted">
                    {Object.entries(s.output).map(([k, v]) => (
                      <span key={k}>
                        {k}:{" "}
                        {k === "payment_id" ? (
                          <IdChip id={String(v)} to={`/app/payments/${v}`} />
                        ) : (
                          <span className="num text-c-text">
                            {typeof v === "object"
                              ? JSON.stringify(v)
                              : String(v)}
                          </span>
                        )}
                      </span>
                    ))}
                  </div>
                )}
              </li>
            ))}
          </ol>
        </Card>
        <div className="space-y-4">
          <Card title="Log">
            {r.context.log?.length ? (
              <ul className="space-y-1.5 text-[12px]">
                {r.context.log.map((l, i) => (
                  <li key={i}>
                    <span className="num text-[10.5px] text-c-faint">
                      {fmtDate(l.at)}
                    </span>
                    <div>{l.message}</div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-[12px] text-c-muted">No notify steps ran.</p>
            )}
          </Card>
          <Card title="Input">
            <JsonBlock value={r.context.input ?? {}} />
          </Card>
        </div>
      </div>
    </div>
  );
}
