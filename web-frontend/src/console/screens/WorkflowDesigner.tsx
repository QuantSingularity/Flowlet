import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  addEdge,
  Background,
  Controls,
  Handle,
  MarkerType,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from "@xyflow/react";
import {
  AlertTriangle,
  ArrowLeft,
  Banknote,
  Bell,
  CheckCircle2,
  Clock,
  Flag,
  GitFork,
  Globe,
  Play,
  Rocket,
  Save,
  Split,
  UserCheck,
  Variable,
} from "lucide-react";

import { post, put } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  ErrorState,
  Field,
  Input,
  Modal,
  Select,
  StatusBadge,
  Textarea,
} from "../ui";
import { timeAgo } from "../format";
import { cn } from "@/lib/utils";
import type { Definition, Graph, Run } from "./Workflows";

const KINDS: {
  type: string;
  label: string;
  icon: typeof Flag;
  hint: string;
  defaults: Record<string, unknown>;
}[] = [
  {
    type: "condition",
    label: "Condition",
    icon: Split,
    hint: "Branch on an expression",
    defaults: { expression: "decimal(input.amount) > decimal('100')" },
  },
  {
    type: "set",
    label: "Set variable",
    icon: Variable,
    hint: "Compute a value",
    defaults: { assign: { note: "'checked'" } },
  },
  {
    type: "approval",
    label: "Approval",
    icon: UserCheck,
    hint: "Pause for a person",
    defaults: { approver_role: "finance", message: "Please approve" },
  },
  {
    type: "payment",
    label: "Transfer",
    icon: Banknote,
    hint: "Move money (with a limit)",
    defaults: {
      source_wallet_id: "{{ input.source_wallet_id }}",
      dest_wallet_id: "{{ input.dest_wallet_id }}",
      amount: "input.amount",
      currency: "EUR",
      max_amount: "100.00",
    },
  },
  {
    type: "delay",
    label: "Delay",
    icon: Clock,
    hint: "Wait before continuing",
    defaults: { seconds: 3600 },
  },
  {
    type: "http_request",
    label: "HTTP request",
    icon: Globe,
    hint: "Call an allowlisted URL",
    defaults: { method: "POST", url: "https://" },
  },
  {
    type: "notify",
    label: "Notify",
    icon: Bell,
    hint: "Write to the run log",
    defaults: { message: "Run {{ vars }}" },
  },
  {
    type: "end",
    label: "End",
    icon: CheckCircle2,
    hint: "Finish the run",
    defaults: {},
  },
];
const META: Record<string, { icon: typeof Flag; label: string }> = {
  trigger: { icon: Flag, label: "Trigger" },
  ...Object.fromEntries(
    KINDS.map((k) => [k.type, { icon: k.icon, label: k.label }]),
  ),
};

type NData = {
  kind: string;
  config: Record<string, unknown>;
  invalid?: boolean;
};

function summary(kind: string, c: Record<string, unknown>): string {
  switch (kind) {
    case "trigger":
      return c.type === "event" ? `on ${c.event}` : "manual run";
    case "condition":
      return String(c.expression ?? "");
    case "payment":
      return `${c.amount} ${c.currency} · max ${c.max_amount}`;
    case "approval":
      return `by ${c.approver_role || "any runner"}`;
    case "delay":
      return `${c.seconds}s`;
    case "http_request":
      return `${c.method ?? "POST"} ${c.url}`;
    case "notify":
      return String(c.message ?? "");
    case "set":
      return Object.keys((c.assign as object) ?? {}).join(", ");
    default:
      return "";
  }
}

function FlowNode({ id, data, selected }: NodeProps) {
  const d = data as unknown as NData;
  const m = META[d.kind] ?? META.notify;
  const Icon = m.icon;
  return (
    <div
      className={cn(
        "w-[210px] rounded-lg border bg-c-surface px-3 py-2 shadow-sm",
        selected
          ? "border-c-sky ring-2 ring-c-sky/30"
          : d.invalid
            ? "border-c-red"
            : "border-c-border",
        d.kind === "trigger" && "border-l-[3px] border-l-c-green",
      )}
    >
      {d.kind !== "trigger" && (
        <Handle type="target" position={Position.Left} />
      )}
      <div className="flex items-center gap-2">
        <Icon
          className={cn(
            "h-3.5 w-3.5",
            d.kind === "payment"
              ? "text-c-green"
              : d.kind === "approval"
                ? "text-c-amber"
                : "text-c-sky",
          )}
        />
        <span className="text-[12px] font-semibold text-c-text">{m.label}</span>
        <span className="num ml-auto text-[10px] text-c-faint">{id}</span>
      </div>
      <div className="mt-1 truncate num text-[10.5px] text-c-muted">
        {summary(d.kind, d.config)}
      </div>
      {d.kind === "condition" ? (
        <>
          <Handle
            id="true"
            type="source"
            position={Position.Right}
            style={{ top: "35%" }}
          />
          <Handle
            id="false"
            type="source"
            position={Position.Right}
            style={{ top: "75%" }}
          />
          <span className="absolute -right-8 top-[22%] text-[9px] text-c-green">
            true
          </span>
          <span className="absolute -right-8 top-[62%] text-[9px] text-c-red">
            false
          </span>
        </>
      ) : (
        d.kind !== "end" && <Handle type="source" position={Position.Right} />
      )}
    </div>
  );
}
const nodeTypes = { flow: FlowNode };

function toFlow(g: Graph): { nodes: Node[]; edges: Edge[] } {
  return {
    nodes: g.nodes.map((n, i) => ({
      id: n.id,
      type: "flow",
      position: n.position ?? { x: i * 240, y: 80 },
      data: { kind: n.type, config: n.config ?? {} },
    })),
    edges: g.edges.map((e, i) => ({
      id: `e${i}-${e.source}-${e.target}`,
      source: e.source,
      target: e.target,
      sourceHandle: e.branch ?? undefined,
      label: e.branch ?? undefined,
      markerEnd: { type: MarkerType.ArrowClosed },
      style: { strokeWidth: 1.5 },
    })),
  };
}

function toGraph(nodes: Node[], edges: Edge[]): Graph {
  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      type: (n.data as unknown as NData).kind,
      config: (n.data as unknown as NData).config,
      position: { x: Math.round(n.position.x), y: Math.round(n.position.y) },
    })),
    edges: edges.map((e) => ({
      source: e.source,
      target: e.target,
      branch: e.sourceHandle ?? null,
    })),
  };
}

function ConfigPanel({
  node,
  onChange,
  onDelete,
  triggerEvents,
  readOnly,
}: {
  node: Node | null;
  onChange: (cfg: Record<string, unknown>) => void;
  onDelete: () => void;
  triggerEvents: string[];
  readOnly: boolean;
}) {
  if (!node)
    return (
      <p className="p-4 text-[12.5px] text-c-muted">
        Select a step to configure it. Drag from a step's right edge to connect
        it to the next one.
      </p>
    );
  const d = node.data as unknown as NData;
  const c = d.config;
  const set = (k: string, v: unknown) => onChange({ ...c, [k]: v });
  const text = (k: string, label: string, hint?: string, mono = true) => (
    <Field label={label} hint={hint}>
      <Input
        disabled={readOnly}
        className={mono ? "num" : ""}
        value={String(c[k] ?? "")}
        onChange={(e) => set(k, e.target.value)}
      />
    </Field>
  );
  return (
    <div className="space-y-3 p-4">
      <div className="flex items-center justify-between">
        <span className="text-[13px] font-semibold">{META[d.kind]?.label}</span>
        <span className="num text-[11px] text-c-faint">{node.id}</span>
      </div>
      {d.kind === "trigger" && (
        <>
          <Field label="Starts">
            <Select
              disabled={readOnly}
              value={String(c.type ?? "manual")}
              onChange={(e) =>
                onChange(
                  e.target.value === "manual"
                    ? { type: "manual" }
                    : { type: "event", event: triggerEvents[0] },
                )
              }
            >
              <option value="manual">Manually (console or API)</option>
              <option value="event">On an event</option>
            </Select>
          </Field>
          {c.type === "event" && (
            <Field label="Event">
              <Select
                disabled={readOnly}
                value={String(c.event)}
                onChange={(e) => set("event", e.target.value)}
              >
                {triggerEvents.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </Select>
            </Field>
          )}
        </>
      )}
      {d.kind === "condition" &&
        text(
          "expression",
          "Expression",
          "e.g. decimal(payment.amount) >= decimal('5000'). Use input.*, payment.*, vars.*",
        )}
      {d.kind === "set" && (
        <Field label="Assignments (JSON)" hint='{"name": "expression"}'>
          <Textarea
            disabled={readOnly}
            className="num"
            defaultValue={JSON.stringify(c.assign ?? {}, null, 2)}
            onBlur={(e) => {
              try {
                set("assign", JSON.parse(e.target.value));
              } catch {
                /* keep last valid */
              }
            }}
          />
        </Field>
      )}
      {d.kind === "approval" && (
        <>
          <Field label="Approver role">
            <Select
              disabled={readOnly}
              value={String(c.approver_role ?? "")}
              onChange={(e) =>
                set("approver_role", e.target.value || undefined)
              }
            >
              <option value="">Anyone who can run workflows</option>
              {["finance", "risk_analyst", "admin", "owner"].map((r) => (
                <option key={r}>{r}</option>
              ))}
            </Select>
          </Field>
          {text("message", "Message", "Supports {{ expressions }}", false)}
        </>
      )}
      {d.kind === "payment" && (
        <>
          {text(
            "source_wallet_id",
            "From wallet",
            "Wallet id or {{ input.source_wallet_id }}",
          )}
          {text("dest_wallet_id", "To wallet")}
          {text("amount", "Amount expression", "e.g. input.amount or '25.00'")}
          <div className="grid grid-cols-2 gap-2">
            {text("currency", "Currency")}
            {text("max_amount", "Max per run", "Hard limit")}
          </div>
          <p className="rounded-md bg-c-bg px-2.5 py-2 text-[11px] text-c-faint">
            Runs through PaymentService: fraud screening, wallet limits, ledger
            and an idempotency key per run and step.
          </p>
        </>
      )}
      {d.kind === "delay" && (
        <Field label="Seconds">
          <Input
            disabled={readOnly}
            className="num"
            type="number"
            min={1}
            max={604800}
            value={Number(c.seconds ?? 60)}
            onChange={(e) => set("seconds", Number(e.target.value))}
          />
        </Field>
      )}
      {d.kind === "http_request" && (
        <>
          <Field label="Method">
            <Select
              disabled={readOnly}
              value={String(c.method ?? "POST")}
              onChange={(e) => set("method", e.target.value)}
            >
              <option>POST</option>
              <option>GET</option>
            </Select>
          </Field>
          {text(
            "url",
            "URL",
            "https only; the host must be on WORKFLOW_HTTP_ALLOWLIST",
          )}
        </>
      )}
      {d.kind === "notify" &&
        text("message", "Message", "Supports {{ expressions }}", false)}
      {!readOnly && d.kind !== "trigger" && (
        <Btn variant="danger" size="sm" onClick={onDelete}>
          Remove step
        </Btn>
      )}
    </div>
  );
}

function Designer() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { can } = useConsole();
  const def = useV2<
    Definition & {
      versions: {
        id: string;
        number: number;
        published_by: string;
        published_at: string;
      }[];
    }
  >(`/workflows/${id}`);
  const meta = useV2<{ trigger_events: string[] }>("/workflow-templates");
  const runs = useV2<{ data: Run[] }>(`/workflows/${id}/runs?limit=10`);
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [problems, setProblems] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  const [runOpen, setRunOpen] = useState<null | "simulate" | "live">(null);
  const [input, setInput] = useState("{\n  \n}");
  const { busy, run } = useAction();
  const readOnly = !can("workflows:manage");
  const { fitView } = useReactFlow();

  useEffect(() => {
    if (def.data?.draft_graph) {
      const f = toFlow(def.data.draft_graph);
      setNodes(f.nodes);
      setEdges(f.edges);
      setDirty(false);
      requestAnimationFrame(() => fitView({ padding: 0.15 }));
    }
  }, [def.data, setNodes, setEdges, fitView]);

  const invalidIds = useMemo(
    () =>
      new Set(
        problems
          .map((p) => /^Node (\S+):/.exec(p)?.[1])
          .filter(Boolean) as string[],
      ),
    [problems],
  );
  const shown = useMemo(
    () =>
      nodes.map((n) => ({
        ...n,
        data: { ...n.data, invalid: invalidIds.has(n.id) },
      })),
    [nodes, invalidIds],
  );

  const onConnect = useCallback(
    (c: Connection) => {
      setEdges((es) =>
        addEdge(
          {
            ...c,
            label: c.sourceHandle ?? undefined,
            markerEnd: { type: MarkerType.ArrowClosed },
            style: { strokeWidth: 1.5 },
          },
          es,
        ),
      );
      setDirty(true);
    },
    [setEdges],
  );

  const addNode = (kind: (typeof KINDS)[number]) => {
    let n = 1;
    while (nodes.some((x) => x.id === `${kind.type}_${n}`)) n++;
    const nid = `${kind.type}_${n}`;
    const maxX = Math.max(0, ...nodes.map((x) => x.position.x));
    setNodes((ns) => [
      ...ns,
      {
        id: nid,
        type: "flow",
        position: { x: maxX + 250, y: 80 + (ns.length % 3) * 30 },
        data: { kind: kind.type, config: { ...kind.defaults } },
      },
    ]);
    setSelected(nid);
    setDirty(true);
  };

  const sel = nodes.find((n) => n.id === selected) ?? null;
  const updateConfig = (cfg: Record<string, unknown>) => {
    setNodes((ns) =>
      ns.map((n) =>
        n.id === selected ? { ...n, data: { ...n.data, config: cfg } } : n,
      ),
    );
    setDirty(true);
  };
  const removeSelected = () => {
    setNodes((ns) => ns.filter((n) => n.id !== selected));
    setEdges((es) =>
      es.filter((e) => e.source !== selected && e.target !== selected),
    );
    setSelected(null);
    setDirty(true);
  };

  const save = async (quiet = false) => {
    const r = await run(
      () =>
        put<{ problems: string[] }>(`/workflows/${id}/draft`, {
          graph: toGraph(nodes, edges),
        }),
      quiet ? undefined : "Draft saved",
    );
    if (r) {
      setProblems(r.problems);
      setDirty(false);
    }
    return r;
  };
  const publish = async () => {
    const saved = await save(true);
    if (!saved) return;
    if (saved.problems.length) return;
    const v = await run(
      () => post<{ number: number }>(`/workflows/${id}/publish`),
      "Published",
    );
    if (v) def.reload();
  };
  const start = async () => {
    let parsed: unknown = {};
    try {
      parsed = JSON.parse(input || "{}");
    } catch {
      setProblems(["Run input isn't valid JSON"]);
      return;
    }
    if (runOpen === "simulate" && dirty) await save(true);
    const r = await run(() =>
      post<Run>(`/workflows/${id}/runs`, { mode: runOpen, input: parsed }),
    );
    if (r) {
      setRunOpen(null);
      navigate(`/app/workflow-runs/${r.id}`);
    }
  };

  if (def.error) return <ErrorState error={def.error} onRetry={def.reload} />;
  const d = def.data;
  if (!d) return <div className="skeleton h-[560px]" />;

  return (
    <div className="-mx-4 -mt-5 flex flex-col sm:-mx-6 sm:-mt-6 lg:-mb-8 lg:h-[calc(100dvh-72px)]">
      <div className="flex flex-wrap items-center gap-2 border-b border-c-border px-4 py-2.5 sm:gap-3 sm:px-5">
        <Link
          to="/app/workflows"
          className="text-c-muted hover:text-c-text"
          aria-label="Back to workflows"
        >
          <ArrowLeft className="h-4 w-4" />
        </Link>
        <span className="text-[14px] font-semibold">{d.name}</span>
        <StatusBadge status={d.status} />
        {d.versions[0] && <Badge>v{d.versions[0].number}</Badge>}
        {dirty && (
          <span className="text-[11px] text-c-amber">unsaved changes</span>
        )}
        <div className="flex w-full flex-wrap items-center gap-2 sm:ml-auto sm:w-auto">
          {!readOnly && (
            <Btn
              size="sm"
              icon={<Save className="h-3.5 w-3.5" />}
              busy={busy}
              onClick={() => save()}
            >
              Save draft
            </Btn>
          )}
          {can("workflows:run") && (
            <Btn
              size="sm"
              icon={<Play className="h-3.5 w-3.5" />}
              onClick={() => setRunOpen("simulate")}
            >
              Simulate
            </Btn>
          )}
          {can("workflows:run") && d.active_version_id && (
            <Btn size="sm" onClick={() => setRunOpen("live")}>
              Run live
            </Btn>
          )}
          {!readOnly && (
            <Btn
              size="sm"
              variant="primary"
              icon={<Rocket className="h-3.5 w-3.5" />}
              busy={busy}
              onClick={publish}
            >
              Publish
            </Btn>
          )}
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
        {!readOnly && (
          <aside
            className="console-scroll flex shrink-0 gap-1 overflow-x-auto border-b border-c-border bg-c-raised p-2 lg:block lg:w-[170px] lg:overflow-y-auto lg:border-b-0 lg:border-r lg:p-3"
            aria-label="Step palette"
          >
            <div className="mb-2 hidden text-[10.5px] uppercase tracking-wider text-c-faint lg:block">
              Add a step
            </div>
            {KINDS.map((k) => (
              <button
                key={k.type}
                onClick={() => addNode(k)}
                className="flex shrink-0 items-start gap-2 rounded-md border border-c-border px-2 py-1.5 text-left hover:bg-c-hover lg:mb-1 lg:w-full lg:border-0"
              >
                <k.icon className="mt-0.5 h-3.5 w-3.5 text-c-sky" />
                <span>
                  <span className="block whitespace-nowrap text-[12.5px]">
                    {k.label}
                  </span>
                  <span className="hidden text-[10.5px] text-c-faint lg:block">
                    {k.hint}
                  </span>
                </span>
              </button>
            ))}
          </aside>
        )}
        <div className="relative h-[60dvh] min-w-0 shrink-0 lg:h-auto lg:flex-1 lg:shrink">
          <ReactFlow
            nodes={shown}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={(c) => {
              onNodesChange(c);
              if (
                c
                  .toArray()
                  .some((x) => x.type === "position" || x.type === "remove")
              )
                setDirty(true);
            }}
            onEdgesChange={(c) => {
              onEdgesChange(c);
              if (c.toArray().some((x) => x.type === "remove")) setDirty(true);
            }}
            onConnect={readOnly ? undefined : onConnect}
            onNodeClick={(_, n) => setSelected(n.id)}
            onPaneClick={() => setSelected(null)}
            nodesDraggable={!readOnly}
            nodesConnectable={!readOnly}
            fitView
            proOptions={{ hideAttribution: true }}
            deleteKeyCode={readOnly ? null : ["Backspace", "Delete"]}
          >
            <Background gap={22} size={1} color="var(--c-border)" />
            <Controls showInteractive={false} />
          </ReactFlow>
          {problems.length > 0 && (
            <div className="absolute bottom-3 left-3 right-3 max-h-40 overflow-y-auto rounded-md border border-c-red/40 bg-c-raised p-3 text-[12px] shadow-lg">
              <div className="mb-1 flex items-center gap-1.5 font-medium text-c-red">
                <AlertTriangle className="h-3.5 w-3.5" /> {problems.length}{" "}
                problem(s) to fix before publishing
              </div>
              <ul className="space-y-0.5 text-c-muted">
                {problems.map((p, i) => (
                  <li key={i}>• {p}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
        <aside
          className="console-scroll shrink-0 border-t border-c-border bg-c-raised lg:w-[270px] lg:overflow-y-auto lg:border-l lg:border-t-0"
          aria-label="Step settings"
        >
          <ConfigPanel
            node={sel}
            onChange={updateConfig}
            onDelete={removeSelected}
            triggerEvents={meta.data?.trigger_events ?? []}
            readOnly={readOnly}
          />
          <div className="border-t border-c-border p-4">
            <div className="mb-2 flex items-center gap-1.5 text-[10.5px] uppercase tracking-wider text-c-faint">
              <GitFork className="h-3 w-3" /> Versions
            </div>
            {d.versions.length === 0 ? (
              <p className="text-[12px] text-c-muted">Not published yet.</p>
            ) : (
              <ul className="space-y-1 text-[12px]">
                {d.versions.map((v) => (
                  <li key={v.id} className="flex justify-between">
                    <span>
                      v{v.number}
                      {v.id === d.active_version_id && (
                        <span className="ml-1 text-c-green">active</span>
                      )}
                    </span>
                    <span className="text-c-faint">
                      {timeAgo(v.published_at)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <div className="mb-2 mt-4 text-[10.5px] uppercase tracking-wider text-c-faint">
              Runs
            </div>
            {(runs.data?.data ?? []).length === 0 ? (
              <p className="text-[12px] text-c-muted">No runs yet.</p>
            ) : (
              <ul className="space-y-1 text-[12px]">
                {runs.data!.data.map((r) => (
                  <li key={r.id}>
                    <Link
                      to={`/app/workflow-runs/${r.id}`}
                      className="flex items-center justify-between hover:text-c-sky"
                    >
                      <StatusBadge status={r.status} />
                      <span className="text-c-faint">
                        {r.mode === "simulate" ? "sim · " : ""}
                        {timeAgo(r.created_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </aside>
      </div>
      <Modal
        open={runOpen !== null}
        onOpenChange={(o) => !o && setRunOpen(null)}
        title={runOpen === "simulate" ? "Simulate run" : "Run live"}
        description={
          runOpen === "simulate"
            ? "Evaluates every step with this input. No money moves and nothing is sent."
            : "Runs the published version. Payments, approvals and HTTP calls happen for real in this environment."
        }
      >
        <div className="space-y-3">
          <Field label="Input (JSON)" hint="Available to steps as input.*">
            <Textarea
              className="num min-h-[140px]"
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
          </Field>
          <div className="flex justify-end gap-2">
            <Btn variant="ghost" onClick={() => setRunOpen(null)}>
              Cancel
            </Btn>
            <Btn variant="primary" busy={busy} onClick={start}>
              {runOpen === "simulate" ? "Simulate" : "Start run"}
            </Btn>
          </div>
        </div>
      </Modal>
    </div>
  );
}

export default function WorkflowDesigner() {
  return (
    <ReactFlowProvider>
      <Designer />
    </ReactFlowProvider>
  );
}
