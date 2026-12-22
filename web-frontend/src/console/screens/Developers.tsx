import { useState } from "react";
import { KeyRound, Plus, RotateCw, Send, Webhook } from "lucide-react";

import { del, post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  Card,
  DataTable,
  EmptyState,
  Field,
  IdChip,
  Input,
  JsonBlock,
  Modal,
  PageHeader,
  SecretOnce,
  SegTabs,
  Select,
  StatusBadge,
} from "../ui";
import { fmtDate, timeAgo } from "../format";

type Key = {
  id: string;
  name: string;
  environment: string;
  prefix: string;
  role: string;
  status: string;
  created_at: string;
  last_used_at: string | null;
};
type Endpoint = {
  id: string;
  url: string;
  description: string | null;
  event_types: string[];
  enabled: boolean;
  secret_hint: string;
  created_at: string;
};
type Delivery = {
  id: string;
  endpoint_id: string;
  status: string;
  attempts: number;
  last_status_code: number | null;
  last_error: string | null;
  last_attempt_at: string | null;
  duration_ms: number | null;
  replay_of: string | null;
  created_at: string;
  event: { id: string; type: string; data: unknown };
};
type Evt = { id: string; type: string; data: unknown; created_at: string };

export default function Developers() {
  const [tab, setTab] = useState<
    "keys" | "webhooks" | "deliveries" | "events" | "docs"
  >("keys");
  const usage = useV2<{
    total_requests: number;
    total_errors: number;
    series: { date: string; requests: number; api_key_requests: number }[];
  }>("/usage?days=30");
  return (
    <div>
      <PageHeader
        title="Developers"
        description="API keys, outbound webhooks and the event log for this organization and environment."
        actions={
          usage.data && (
            <span className="num text-[12px] text-c-muted">
              {usage.data.total_requests} requests · {usage.data.total_errors}{" "}
              errors · 30d
            </span>
          )
        }
      />
      <div className="mb-3">
        <SegTabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "keys", label: "API keys" },
            { value: "webhooks", label: "Webhooks" },
            { value: "deliveries", label: "Deliveries" },
            { value: "events", label: "Events" },
            { value: "docs", label: "API reference" },
          ]}
        />
      </div>
      {tab === "keys" && <Keys />}
      {tab === "webhooks" && <Endpoints />}
      {tab === "deliveries" && <Deliveries />}
      {tab === "events" && <Events />}
      {tab === "docs" && <Docs />}
    </div>
  );
}

function Keys() {
  const { env, role } = useConsole();
  const q = useV2<{ data: Key[] }>("/api-keys");
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [keyRole, setKeyRole] = useState("developer");
  const [secret, setSecret] = useState<string | null>(null);
  const { busy, run } = useAction();
  const create = async () => {
    const r = await run(
      () => post<{ secret: string }>("/api-keys", { name, role: keyRole }),
      "Key created",
    );
    if (r) {
      setSecret(r.secret);
      setName("");
      q.reload();
    }
  };
  const rotate = async (k: Key) => {
    const r = await run(
      () => post<{ secret: string }>(`/api-keys/${k.id}/rotate`),
      "Key rotated; the old one stopped working",
    );
    if (r) {
      setSecret(r.secret);
      setOpen(true);
      q.reload();
    }
  };
  const revoke = async (k: Key) => {
    if (await run(() => post(`/api-keys/${k.id}/revoke`), "Key revoked"))
      q.reload();
  };
  return (
    <Card
      pad={false}
      title={`${env === "sandbox" ? "Test" : "Live"} keys`}
      subtitle={`Keys only work in ${env}. They're stored as hashes; the secret is shown once.`}
      actions={
        <Btn
          size="sm"
          variant="primary"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => {
            setSecret(null);
            setOpen(true);
          }}
        >
          Create key
        </Btn>
      }
    >
      <DataTable<Key>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(k) => k.id}
        empty={
          <EmptyState
            icon={<KeyRound className="h-4 w-4" />}
            title="No API keys"
            body="Create a key for your server to call the API."
          />
        }
        columns={[
          {
            key: "n",
            header: "Name",
            render: (k) => <span className="font-medium">{k.name}</span>,
          },
          {
            key: "p",
            header: "Key",
            render: (k) => (
              <span className="num text-[12px] text-c-muted">{k.prefix}…</span>
            ),
          },
          { key: "r", header: "Role", render: (k) => <Badge>{k.role}</Badge> },
          {
            key: "s",
            header: "Status",
            render: (k) => <StatusBadge status={k.status} />,
          },
          {
            key: "u",
            header: "Last used",
            render: (k) => (
              <span className="text-[12px] text-c-faint">
                {k.last_used_at ? timeAgo(k.last_used_at) : "never"}
              </span>
            ),
          },
          {
            key: "a",
            header: "",
            align: "right",
            render: (k) =>
              k.status === "active" && (
                <span className="flex justify-end gap-1">
                  <Btn
                    size="sm"
                    variant="ghost"
                    icon={<RotateCw className="h-3 w-3" />}
                    onClick={() => rotate(k)}
                  >
                    Rotate
                  </Btn>
                  <Btn size="sm" variant="danger" onClick={() => revoke(k)}>
                    Revoke
                  </Btn>
                </span>
              ),
          },
        ]}
      />
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={secret ? "Your new key" : "Create API key"}
        description={
          secret
            ? undefined
            : `A ${env === "sandbox" ? "fl_test_" : "fl_live_"} key bound to this organization and environment. It can't exceed your own role (${role}).`
        }
      >
        {secret ? (
          <div className="space-y-3">
            <SecretOnce secret={secret} label="API key" />
            <div className="flex justify-end">
              <Btn onClick={() => setOpen(false)}>Done</Btn>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <Field label="Name" hint="Where it's used, e.g. checkout-server">
              <Input value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Role">
              <Select
                value={keyRole}
                onChange={(e) => setKeyRole(e.target.value)}
              >
                {[
                  "developer",
                  "finance",
                  "risk_analyst",
                  "viewer",
                  "admin",
                ].map((r) => (
                  <option key={r}>{r}</option>
                ))}
              </Select>
            </Field>
            <div className="flex justify-end gap-2">
              <Btn variant="ghost" onClick={() => setOpen(false)}>
                Cancel
              </Btn>
              <Btn
                variant="primary"
                busy={busy}
                disabled={!name.trim()}
                onClick={create}
              >
                Create
              </Btn>
            </div>
          </div>
        )}
      </Modal>
    </Card>
  );
}

function Endpoints() {
  const q = useV2<{ data: Endpoint[]; event_types: string[] }>(
    "/webhook-endpoints",
  );
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [types, setTypes] = useState<string[]>([]);
  const [secret, setSecret] = useState<string | null>(null);
  const { busy, run } = useAction();
  const create = async () => {
    const r = await run(
      () =>
        post<{ secret: string }>("/webhook-endpoints", {
          url,
          event_types: types.length ? types : ["*"],
        }),
      "Endpoint added",
    );
    if (r) {
      setSecret(r.secret);
      setUrl("");
      setTypes([]);
      q.reload();
    }
  };
  const test = async (e: Endpoint) => {
    await run(
      () => post(`/webhook-endpoints/${e.id}/test`),
      "Test event queued; see Deliveries",
    );
  };
  const disable = async (e: Endpoint) => {
    if (await run(() => del(`/webhook-endpoints/${e.id}`), "Endpoint disabled"))
      q.reload();
  };
  const rotate = async (e: Endpoint) => {
    const r = await run(
      () =>
        post<{ secret: string }>(`/webhook-endpoints/${e.id}/rotate-secret`),
      "Signing secret rotated",
    );
    if (r) {
      setSecret(r.secret);
      setOpen(true);
    }
  };
  return (
    <Card
      pad={false}
      title="Webhook endpoints"
      subtitle="Events are signed with Flowlet-Signature: t=…,v1=HMAC-SHA256 and retried with backoff."
      actions={
        <Btn
          size="sm"
          variant="primary"
          icon={<Plus className="h-3.5 w-3.5" />}
          onClick={() => {
            setSecret(null);
            setOpen(true);
          }}
        >
          Add endpoint
        </Btn>
      }
    >
      <DataTable<Endpoint>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(e) => e.id}
        empty={
          <EmptyState
            icon={<Webhook className="h-4 w-4" />}
            title="No endpoints"
            body="Add a URL to receive payment and ledger events."
          />
        }
        columns={[
          {
            key: "u",
            header: "URL",
            render: (e) => <span className="num text-[12px]">{e.url}</span>,
          },
          {
            key: "t",
            header: "Events",
            render: (e) => (
              <span className="text-[12px] text-c-muted">
                {e.event_types.includes("*")
                  ? "all events"
                  : e.event_types.join(", ")}
              </span>
            ),
          },
          {
            key: "s",
            header: "Status",
            render: (e) => (
              <StatusBadge status={e.enabled ? "enabled" : "disabled"} />
            ),
          },
          {
            key: "k",
            header: "Secret",
            render: (e) => (
              <span className="num text-[12px] text-c-faint">
                {e.secret_hint}
              </span>
            ),
          },
          {
            key: "a",
            header: "",
            align: "right",
            render: (e) =>
              e.enabled && (
                <span className="flex justify-end gap-1">
                  <Btn
                    size="sm"
                    variant="ghost"
                    icon={<Send className="h-3 w-3" />}
                    onClick={() => test(e)}
                  >
                    Test
                  </Btn>
                  <Btn size="sm" variant="ghost" onClick={() => rotate(e)}>
                    Rotate secret
                  </Btn>
                  <Btn size="sm" variant="danger" onClick={() => disable(e)}>
                    Disable
                  </Btn>
                </span>
              ),
          },
        ]}
      />
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={secret ? "Signing secret" : "Add webhook endpoint"}
        wide={!secret}
      >
        {secret ? (
          <div className="space-y-3">
            <SecretOnce secret={secret} label="Signing secret" />
            <div className="flex justify-end">
              <Btn onClick={() => setOpen(false)}>Done</Btn>
            </div>
          </div>
        ) : (
          <div className="space-y-3">
            <Field
              label="URL"
              hint="Live endpoints must use https. Private and internal addresses are refused."
            >
              <Input
                className="num"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://example.com/webhooks/flowlet"
              />
            </Field>
            <Field label="Events" hint="None selected = all events">
              <div className="grid grid-cols-2 gap-1.5 rounded-md border border-c-border p-2">
                {(q.data?.event_types ?? []).map((t) => (
                  <label
                    key={t}
                    className="flex items-center gap-2 text-[12px]"
                  >
                    <input
                      type="checkbox"
                      checked={types.includes(t)}
                      onChange={(e) =>
                        setTypes((s) =>
                          e.target.checked
                            ? [...s, t]
                            : s.filter((x) => x !== t),
                        )
                      }
                    />
                    <span className="num">{t}</span>
                  </label>
                ))}
              </div>
            </Field>
            <div className="flex justify-end gap-2">
              <Btn variant="ghost" onClick={() => setOpen(false)}>
                Cancel
              </Btn>
              <Btn
                variant="primary"
                busy={busy}
                disabled={!url.trim()}
                onClick={create}
              >
                Add endpoint
              </Btn>
            </div>
          </div>
        )}
      </Modal>
    </Card>
  );
}

function Deliveries() {
  const [status, setStatus] = useState("");
  const q = useV2<{ data: Delivery[] }>(
    `/webhook-deliveries?limit=100${status ? `&status=${status}` : ""}`,
  );
  const [open, setOpen] = useState<Delivery | null>(null);
  const { busy, run } = useAction();
  const replay = async (d: Delivery) => {
    if (
      await run(
        () => post(`/webhook-deliveries/${d.id}/replay`),
        "Replay queued",
      )
    )
      q.reload();
  };
  return (
    <Card
      pad={false}
      title="Deliveries"
      actions={
        <Select
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          className="w-36"
          aria-label="Status"
        >
          <option value="">All</option>
          {["pending", "succeeded", "failed", "dead"].map((s) => (
            <option key={s}>{s}</option>
          ))}
        </Select>
      }
    >
      <DataTable<Delivery>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(d) => d.id}
        onRowClick={setOpen}
        empty={
          <EmptyState
            title="No deliveries"
            body="Deliveries appear when events fire for an enabled endpoint. Run `flask worker` to send them."
          />
        }
        columns={[
          {
            key: "e",
            header: "Event",
            render: (d) => (
              <span className="num text-[12px]">{d.event.type}</span>
            ),
          },
          {
            key: "s",
            header: "Status",
            render: (d) => (
              <span className="flex items-center gap-1">
                <StatusBadge status={d.status} />
                {d.replay_of && <Badge>replay</Badge>}
              </span>
            ),
          },
          {
            key: "c",
            header: "HTTP",
            render: (d) => (
              <span className="num text-[12px] text-c-muted">
                {d.last_status_code ?? "—"}
              </span>
            ),
          },
          {
            key: "a",
            header: "Attempts",
            align: "right",
            render: (d) => <span className="num">{d.attempts}</span>,
          },
          {
            key: "t",
            header: "Time",
            align: "right",
            render: (d) => (
              <span className="num text-[12px] text-c-faint">
                {d.duration_ms !== null ? `${d.duration_ms}ms` : "—"}
              </span>
            ),
          },
          {
            key: "w",
            header: "",
            align: "right",
            render: (d) => (
              <span className="text-[11px] text-c-faint">
                {timeAgo(d.created_at)}
              </span>
            ),
          },
        ]}
      />
      <Modal
        open={!!open}
        onOpenChange={(o) => !o && setOpen(null)}
        title="Delivery"
        wide
      >
        {open && (
          <div className="space-y-3 text-[12.5px]">
            <div className="flex flex-wrap gap-4">
              <span>
                Delivery <IdChip id={open.id} />
              </span>
              <span>
                Event <IdChip id={open.event.id} />
              </span>
              <StatusBadge status={open.status} />
            </div>
            {open.last_error && (
              <p className="rounded-md bg-c-red-soft px-3 py-2 text-c-red">
                {open.last_error}
              </p>
            )}
            <JsonBlock value={open.event} />
            <div className="flex justify-end">
              <Btn busy={busy} onClick={() => replay(open)}>
                Replay
              </Btn>
            </div>
          </div>
        )}
      </Modal>
    </Card>
  );
}

function Events() {
  const q = useV2<{ data: Evt[] }>("/events?limit=100");
  const [open, setOpen] = useState<Evt | null>(null);
  return (
    <Card
      pad={false}
      title="Event log"
      subtitle="Every domain event, stored with the change that caused it"
    >
      <DataTable<Evt>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(e) => e.id}
        dense
        onRowClick={setOpen}
        empty={<EmptyState title="No events yet" />}
        columns={[
          {
            key: "t",
            header: "Type",
            render: (e) => <span className="num text-[12px]">{e.type}</span>,
          },
          { key: "i", header: "Event", render: (e) => <IdChip id={e.id} /> },
          {
            key: "w",
            header: "Created",
            align: "right",
            render: (e) => (
              <span className="num text-[12px] text-c-faint">
                {fmtDate(e.created_at)}
              </span>
            ),
          },
        ]}
      />
      <Modal
        open={!!open}
        onOpenChange={(o) => !o && setOpen(null)}
        title={open?.type ?? ""}
        wide
      >
        {open && <JsonBlock value={open.data} />}
      </Modal>
    </Card>
  );
}

type Spec = {
  paths: Record<
    string,
    Record<string, { summary: string; "x-flowlet-permission"?: string }>
  >;
};

function Docs() {
  const q = useV2<Spec>("/openapi.json");
  const [filter, setFilter] = useState("");
  const entries = Object.entries(q.data?.paths ?? {})
    .flatMap(([path, ops]) =>
      Object.entries(ops).map(([method, op]) => ({ path, method, ...op })),
    )
    .filter(
      (e) =>
        !filter ||
        `${e.path} ${e.summary}`.toLowerCase().includes(filter.toLowerCase()),
    );
  const tone: Record<string, "green" | "sky" | "amber" | "red" | "neutral"> = {
    get: "sky",
    post: "green",
    patch: "amber",
    put: "amber",
    delete: "red",
  };
  return (
    <Card
      pad={false}
      title="API reference"
      subtitle={
        <>
          Generated from the running server ·{" "}
          <a
            className="text-c-sky"
            href="/api/v2/openapi.json"
            target="_blank"
            rel="noreferrer"
          >
            openapi.json
          </a>
        </>
      }
      actions={
        <Input
          className="w-56"
          placeholder="Filter…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
      }
    >
      <DataTable
        rows={entries}
        loading={q.loading}
        error={q.error}
        rowKey={(e) => e.method + e.path}
        dense
        columns={[
          {
            key: "m",
            header: "Method",
            render: (e) => (
              <Badge tone={tone[e.method]} className="num uppercase">
                {e.method}
              </Badge>
            ),
          },
          {
            key: "p",
            header: "Path",
            render: (e) => (
              <span className="num text-[12px]">/api/v2{e.path}</span>
            ),
          },
          {
            key: "s",
            header: "Summary",
            render: (e) => (
              <span className="text-[12px] text-c-muted">{e.summary}</span>
            ),
          },
          {
            key: "x",
            header: "Permission",
            render: (e) => (
              <span className="num text-[11px] text-c-faint">
                {e["x-flowlet-permission"] ?? "public"}
              </span>
            ),
          },
        ]}
      />
    </Card>
  );
}
