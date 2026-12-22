import { useState } from "react";
import { UserPlus } from "lucide-react";

import { del, patch, post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Badge,
  Btn,
  Card,
  DataTable,
  EmptyState,
  Field,
  Input,
  Modal,
  PageHeader,
  SegTabs,
  Select,
} from "../ui";
import { fmtDate } from "../format";

type Member = {
  id: string;
  user_id: string;
  email: string;
  name: string;
  role: string;
  created_at: string;
};
type Audit = {
  id: string;
  actor_type: string;
  actor_id: string;
  action: string;
  target_type: string | null;
  target_id: string | null;
  summary: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
};
const ROLES = [
  "owner",
  "admin",
  "finance",
  "risk_analyst",
  "developer",
  "viewer",
];
const ROLE_HINT: Record<string, string> = {
  owner: "Everything, including members and billing-level settings",
  admin: "Everything except transferring ownership",
  finance: "Payments, refunds, wallets, reversals, reconciliation",
  risk_analyst: "Fraud decisions and compliance cases",
  developer: "API keys, webhooks, workflows, sandbox payments",
  viewer: "Read-only",
};

export default function Organization() {
  const { org, can, permissions, role, env } = useConsole();
  const [tab, setTab] = useState<"members" | "audit" | "access">("members");
  return (
    <div>
      <PageHeader
        title={org?.name ?? "Organization"}
        description={`Members, roles and the audit trail. You're ${role} in ${env}.`}
      />
      <div className="mb-3">
        <SegTabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "members", label: "Members" },
            ...(can("audit:read")
              ? [{ value: "audit" as const, label: "Audit log" }]
              : []),
            { value: "access", label: "Your access" },
          ]}
        />
      </div>
      {tab === "members" && <Members />}
      {tab === "audit" && <AuditLog />}
      {tab === "access" && (
        <Card title="Your permissions" subtitle={`Role: ${role}`}>
          <div className="flex flex-wrap gap-1.5">
            {permissions.map((p) => (
              <Badge key={p} className="num">
                {p}
              </Badge>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}

function Members() {
  const { can } = useConsole();
  const q = useV2<{ data: Member[] }>("/orgs/members");
  const [open, setOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("viewer");
  const { busy, run } = useAction();
  const manage = can("org:manage");
  const invite = async () => {
    if (
      await run(() => post("/orgs/members", { email, role }), "Member added")
    ) {
      setOpen(false);
      setEmail("");
      q.reload();
    }
  };
  const change = async (m: Member, r: string) => {
    if (
      await run(
        () => patch(`/orgs/members/${m.id}`, { role: r }),
        "Role updated",
      )
    )
      q.reload();
  };
  const remove = async (m: Member) => {
    if (await run(() => del(`/orgs/members/${m.id}`), "Member removed"))
      q.reload();
  };
  return (
    <Card
      pad={false}
      title="Members"
      actions={
        manage && (
          <Btn
            size="sm"
            variant="primary"
            icon={<UserPlus className="h-3.5 w-3.5" />}
            onClick={() => setOpen(true)}
          >
            Add member
          </Btn>
        )
      }
    >
      <DataTable<Member>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(m) => m.id}
        empty={<EmptyState title="No members" />}
        columns={[
          {
            key: "n",
            header: "Member",
            render: (m) => (
              <div>
                <div className="font-medium">{m.name || m.email}</div>
                <div className="text-[11.5px] text-c-faint">{m.email}</div>
              </div>
            ),
          },
          {
            key: "r",
            header: "Role",
            render: (m) =>
              manage ? (
                <Select
                  aria-label={`Role for ${m.email}`}
                  value={m.role}
                  onChange={(e) => change(m, e.target.value)}
                  className="w-40"
                >
                  {ROLES.map((r) => (
                    <option key={r}>{r}</option>
                  ))}
                </Select>
              ) : (
                <Badge>{m.role}</Badge>
              ),
          },
          {
            key: "h",
            header: "Can",
            render: (m) => (
              <span className="text-[12px] text-c-muted">
                {ROLE_HINT[m.role]}
              </span>
            ),
          },
          {
            key: "j",
            header: "Joined",
            render: (m) => (
              <span className="text-[12px] text-c-faint">
                {fmtDate(m.created_at, false)}
              </span>
            ),
          },
          {
            key: "a",
            header: "",
            align: "right",
            render: (m) =>
              manage && (
                <Btn
                  size="sm"
                  variant="ghost"
                  busy={busy}
                  onClick={() => remove(m)}
                >
                  Remove
                </Btn>
              ),
          },
        ]}
      />
      <Modal
        open={open}
        onOpenChange={setOpen}
        title="Add member"
        description="The person needs a Flowlet account with this email."
      >
        <div className="space-y-3">
          <Field label="Email">
            <Input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Field label="Role" hint={ROLE_HINT[role]}>
            <Select value={role} onChange={(e) => setRole(e.target.value)}>
              {ROLES.filter((r) => r !== "owner").map((r) => (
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
              disabled={!email.includes("@")}
              onClick={invite}
            >
              Add
            </Btn>
          </div>
        </div>
      </Modal>
    </Card>
  );
}

function AuditLog() {
  const [action, setAction] = useState("");
  const q = useV2<{ data: Audit[] }>(
    `/audit?limit=200${action ? `&action=${encodeURIComponent(action)}` : ""}`,
  );
  return (
    <Card
      pad={false}
      title="Audit log"
      subtitle="Append-only record of sensitive actions"
      actions={
        <Input
          className="w-56"
          placeholder="Filter by action, e.g. payment.refunded"
          value={action}
          onChange={(e) => setAction(e.target.value.trim())}
        />
      }
    >
      <DataTable<Audit>
        rows={q.data?.data}
        loading={q.loading}
        error={q.error}
        onRetry={q.reload}
        rowKey={(a) => a.id}
        dense
        empty={<EmptyState title="No audit events" />}
        columns={[
          {
            key: "w",
            header: "When",
            render: (a) => (
              <span className="num text-[12px] text-c-muted">
                {fmtDate(a.created_at)}
              </span>
            ),
          },
          {
            key: "a",
            header: "Action",
            render: (a) => <span className="num text-[12px]">{a.action}</span>,
          },
          {
            key: "who",
            header: "Actor",
            render: (a) => (
              <span className="num text-[12px] text-c-muted">
                {a.actor_type}:{a.actor_id?.slice(0, 14)}
              </span>
            ),
          },
          {
            key: "t",
            header: "Target",
            render: (a) => (
              <span className="num text-[12px] text-c-muted">
                {a.target_type
                  ? `${a.target_type} ${a.target_id?.slice(0, 16) ?? ""}`
                  : "—"}
              </span>
            ),
          },
          {
            key: "s",
            header: "Detail",
            className: "max-w-[360px] whitespace-normal",
            render: (a) => (
              <span className="line-clamp-1 num text-[11px] text-c-faint">
                {JSON.stringify(a.summary)}
              </span>
            ),
          },
        ]}
      />
    </Card>
  );
}
