import { useState } from "react";
import { useSearchParams } from "react-router-dom";
import { ScanSearch } from "lucide-react";

import { patch, post } from "../api";
import { useConsole } from "../useConsole";
import { useAction, useV2 } from "../hooks";
import {
  Btn,
  Card,
  DataTable,
  DetailPane,
  EmptyState,
  Field,
  Input,
  Modal,
  PageHeader,
  SegTabs,
  Select,
  SimulatedTag,
  StatusBadge,
  Textarea,
} from "../ui";
import { fmtDate, timeAgo } from "../format";

type Screening = {
  id: string;
  subject: string;
  subject_type: string;
  status: string;
  provider: string;
  simulated: boolean;
  list_version: string;
  matches: { name: string; list: string; type: string; score: number }[];
  created_at: string;
};
type CaseT = {
  id: string;
  kind: string;
  subject: string;
  subject_ref: string | null;
  reason: string;
  status: string;
  assignee: string | null;
  simulated: boolean;
  history: { at: string; by: string; event: string; note?: string }[];
  created_at: string;
};

const NEXT: Record<string, string[]> = {
  open: ["in_review", "escalated", "closed_cleared", "closed_confirmed"],
  in_review: ["escalated", "closed_cleared", "closed_confirmed", "open"],
  escalated: ["in_review", "closed_cleared", "closed_confirmed"],
};

export default function Compliance() {
  const { can } = useConsole();
  const [params, setParams] = useSearchParams();
  const [tab, setTab] = useState<"active" | "closed" | "screenings">("active");
  const cases = useV2<{ data: CaseT[] }>(
    tab === "screenings"
      ? null
      : `/compliance/cases?status=${tab === "active" ? "active" : ""}&limit=100`,
  );
  const screenings = useV2<{ data: Screening[] }>(
    tab === "screenings" ? "/compliance/screenings?limit=100" : null,
  );
  const [screenOpen, setScreenOpen] = useState(false);
  const selectedId = params.get("case");
  const selected = useV2<CaseT>(
    selectedId ? `/compliance/cases/${selectedId}` : null,
  );
  const rows = (cases.data?.data ?? []).filter(
    (c) => tab !== "closed" || c.status.startsWith("closed"),
  );

  return (
    <div>
      <PageHeader
        title="Compliance"
        description="Sanctions and PEP screening with case management."
        actions={
          can("compliance:manage") && (
            <Btn
              variant="primary"
              icon={<ScanSearch className="h-3.5 w-3.5" />}
              onClick={() => setScreenOpen(true)}
            >
              Screen a name
            </Btn>
          )
        }
      />
      <div className="mb-4 flex items-start gap-3 rounded-lg border border-c-amber/40 bg-c-amber-soft px-4 py-3 text-[12.5px] text-c-amber">
        <SimulatedTag />
        <span>
          No real screening provider is connected. Results come from a small
          fictional watchlist so you can exercise the workflow; they are not a
          compliance check. Production refuses to start in this mode.
        </span>
      </div>
      <div className="mb-3">
        <SegTabs
          value={tab}
          onChange={setTab}
          items={[
            { value: "active", label: "Active cases" },
            { value: "closed", label: "Closed" },
            { value: "screenings", label: "Screenings" },
          ]}
        />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[minmax(0,1fr)_380px]">
        <Card pad={false}>
          {tab === "screenings" ? (
            <DataTable<Screening>
              rows={screenings.data?.data}
              loading={screenings.loading}
              error={screenings.error}
              rowKey={(s) => s.id}
              empty={<EmptyState title="No screenings yet" />}
              columns={[
                {
                  key: "s",
                  header: "Subject",
                  render: (s) => (
                    <span className="font-medium">{s.subject}</span>
                  ),
                },
                {
                  key: "t",
                  header: "Type",
                  render: (s) => (
                    <span className="text-c-muted">{s.subject_type}</span>
                  ),
                },
                {
                  key: "r",
                  header: "Result",
                  render: (s) => (
                    <span className="flex items-center gap-1.5">
                      <StatusBadge status={s.status} />
                      {s.simulated && <SimulatedTag label="SIM" />}
                    </span>
                  ),
                },
                {
                  key: "m",
                  header: "Matches",
                  render: (s) => (
                    <span className="text-[12px] text-c-muted">
                      {s.matches
                        .map((m) => `${m.name} (${m.list})`)
                        .join(", ") || "—"}
                    </span>
                  ),
                },
                {
                  key: "w",
                  header: "When",
                  align: "right",
                  render: (s) => (
                    <span className="text-[12px] text-c-faint">
                      {timeAgo(s.created_at)}
                    </span>
                  ),
                },
              ]}
            />
          ) : (
            <DataTable<CaseT>
              rows={rows}
              loading={cases.loading}
              error={cases.error}
              onRetry={cases.reload}
              rowKey={(c) => c.id}
              onRowClick={(c) => setParams({ case: c.id }, { replace: true })}
              empty={
                <EmptyState
                  title={tab === "active" ? "No open cases" : "No closed cases"}
                />
              }
              columns={[
                {
                  key: "s",
                  header: "Subject",
                  render: (c) => (
                    <span className="font-medium">{c.subject}</span>
                  ),
                },
                {
                  key: "r",
                  header: "Reason",
                  className: "max-w-[320px] whitespace-normal",
                  render: (c) => (
                    <span className="line-clamp-1 text-[12px] text-c-muted">
                      {c.reason}
                    </span>
                  ),
                },
                {
                  key: "st",
                  header: "Status",
                  render: (c) => (
                    <span className="flex items-center gap-1.5">
                      <StatusBadge status={c.status} />
                      {c.simulated && <SimulatedTag label="SIM" />}
                    </span>
                  ),
                },
                {
                  key: "a",
                  header: "Assignee",
                  render: (c) => (
                    <span className="text-[12px] text-c-muted">
                      {c.assignee ?? "—"}
                    </span>
                  ),
                },
                {
                  key: "w",
                  header: "Opened",
                  align: "right",
                  render: (c) => (
                    <span className="text-[12px] text-c-faint">
                      {timeAgo(c.created_at)}
                    </span>
                  ),
                },
              ]}
            />
          )}
        </Card>
        <CaseDetail
          c={selectedId ? selected.data : null}
          loading={selected.loading}
          onClose={() => setParams({}, { replace: true })}
          onChanged={() => {
            selected.reload();
            cases.reload();
          }}
        />
      </div>
      <ScreenDialog
        open={screenOpen}
        onOpenChange={setScreenOpen}
        onDone={(caseId) => {
          setTab(caseId ? "active" : "screenings");
          if (caseId) setParams({ case: caseId });
          cases.reload();
          screenings.reload();
        }}
      />
    </div>
  );
}

function CaseDetail({
  c,
  loading,
  onChanged,
  onClose,
}: {
  c: CaseT | null;
  loading: boolean;
  onChanged: () => void;
  onClose: () => void;
}) {
  const { can } = useConsole();
  const [status, setStatus] = useState("");
  const [note, setNote] = useState("");
  const [assignee, setAssignee] = useState("");
  const { busy, run } = useAction();
  if (!c) {
    return (
      <DetailPane
        open={false}
        title="Case"
        onClose={onClose}
        placeholder={
          loading ? (
            <div className="skeleton h-32" />
          ) : (
            <p className="text-[13px] text-c-muted">Select a case.</p>
          )
        }
      >
        {null}
      </DetailPane>
    );
  }
  const options = NEXT[c.status] ?? [];
  const save = async () => {
    const r = await run(
      () =>
        patch(`/compliance/cases/${c.id}`, {
          status: status || undefined,
          note: note || undefined,
          assignee: assignee || undefined,
        }),
      "Case updated",
    );
    if (r) {
      setStatus("");
      setNote("");
      setAssignee("");
      onChanged();
    }
  };
  return (
    <DetailPane open title={c.subject} onClose={onClose}>
      <p className="mb-2 text-[12px] text-c-faint">{c.reason}</p>
      <div className="mb-3 flex items-center gap-2">
        <StatusBadge status={c.status} />
        {c.simulated && <SimulatedTag />}
      </div>
      {can("compliance:manage") && options.length > 0 && (
        <div className="mb-4 space-y-3">
          <Field label="Move to">
            <Select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Keep {c.status.replace(/_/g, " ")}</option>
              {options.map((o) => (
                <option key={o} value={o}>
                  {o.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Assignee">
            <Input
              value={assignee}
              onChange={(e) => setAssignee(e.target.value)}
              placeholder={c.assignee ?? "email or name"}
            />
          </Field>
          <Field
            label="Note"
            hint={status.startsWith("closed") ? "Required to close" : undefined}
          >
            <Textarea value={note} onChange={(e) => setNote(e.target.value)} />
          </Field>
          <Btn
            variant="primary"
            className="w-full"
            busy={busy}
            disabled={
              (!status && !note && !assignee) ||
              (status.startsWith("closed") && !note)
            }
            onClick={save}
          >
            Save
          </Btn>
        </div>
      )}
      <div className="border-t border-c-border pt-3">
        <div className="mb-2 text-[10.5px] uppercase tracking-wider text-c-faint">
          History
        </div>
        <ol className="space-y-2">
          {[...c.history].reverse().map((h, i) => (
            <li key={i} className="text-[12px]">
              <div className="flex justify-between gap-2">
                <span>{h.event}</span>
                <span className="num text-[10.5px] text-c-faint">
                  {fmtDate(h.at)}
                </span>
              </div>
              <div className="num text-[10.5px] text-c-faint">{h.by}</div>
              {h.note && <p className="mt-0.5 text-c-muted">{h.note}</p>}
            </li>
          ))}
        </ol>
      </div>
    </DetailPane>
  );
}

function ScreenDialog({
  open,
  onOpenChange,
  onDone,
}: {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  onDone: (caseId: string | null) => void;
}) {
  const [subject, setSubject] = useState("");
  const [type, setType] = useState("person");
  const { busy, run } = useAction();
  const submit = async () => {
    const r = await run(() =>
      post<{ screening: Screening; case: CaseT | null }>("/compliance/screen", {
        subject,
        subject_type: type,
      }),
    );
    if (r) {
      onOpenChange(false);
      setSubject("");
      onDone(r.case?.id ?? null);
    }
  };
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="Screen a name"
      description="Checks the simulated watchlist. A potential match opens a case."
    >
      <div className="space-y-3">
        <Field label="Name">
          <Input value={subject} onChange={(e) => setSubject(e.target.value)} />
        </Field>
        <Field label="Type">
          <Select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="person">Person</option>
            <option value="business">Business</option>
          </Select>
        </Field>
        <div className="flex justify-end gap-2">
          <Btn variant="ghost" onClick={() => onOpenChange(false)}>
            Cancel
          </Btn>
          <Btn
            variant="primary"
            busy={busy}
            disabled={!subject.trim()}
            onClick={submit}
          >
            Screen
          </Btn>
        </div>
      </div>
    </Modal>
  );
}
