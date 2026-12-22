import { useV2 } from "../hooks";
import {
  Btn,
  Card,
  ErrorState,
  PageHeader,
  SimulatedTag,
  Stat,
  StatusBadge,
} from "../ui";
import { pct } from "../format";

type Status = {
  jobs: Record<string, number>;
  webhook_deliveries: Record<string, number>;
  ledger: { ok: boolean; issues: unknown[] };
  fraud_model: {
    mode: string;
    version?: string;
    training_source?: string;
    reason?: string;
  };
  providers: Record<string, { available: boolean; simulated: boolean }>;
  api: {
    requests: number;
    p50_ms: number | null;
    p95_ms: number | null;
    error_rate: number | null;
    process_uptime_seconds: number;
  };
  screening_provider: { name: string; simulated: boolean };
};

export default function System() {
  const q = useV2<Status>("/system/status");
  const health = useV2<{ status: string; database: string }>("/system/health");
  if (q.error) return <ErrorState error={q.error} onRetry={q.reload} />;
  const s = q.data;
  const up = s ? Math.round(s.api.process_uptime_seconds / 60) : 0;
  return (
    <div>
      <PageHeader
        title="System"
        description="Live status of the services this organization depends on. API latency is measured by this server process over the last 15 minutes."
        actions={
          <Btn
            size="sm"
            onClick={() => {
              q.reload();
              health.reload();
            }}
          >
            Refresh
          </Btn>
        }
      />
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-[repeat(auto-fit,minmax(150px,1fr))] [&>:last-child:nth-child(odd)]:col-span-2 sm:[&>:last-child:nth-child(odd)]:col-span-1">
        <Stat
          loading={health.loading}
          label="API"
          value={<StatusBadge status={health.data?.status ?? "unavailable"} />}
          hint={`up ${up} min (this process)`}
        />
        <Stat
          loading={health.loading}
          label="Database"
          value={
            <StatusBadge status={health.data?.database ?? "unavailable"} />
          }
        />
        <Stat
          loading={q.loading}
          label="API p95"
          value={
            s?.api.p95_ms !== null && s?.api.p95_ms !== undefined
              ? `${s.api.p95_ms}ms`
              : "—"
          }
          hint={
            s
              ? `${s.api.requests} requests · ${pct(s.api.error_rate)} 5xx`
              : undefined
          }
        />
        <Stat
          loading={q.loading}
          label="Ledger"
          value={
            <StatusBadge
              status={s ? (s.ledger.ok ? "ok" : "failed") : undefined}
            />
          }
          hint={
            s && !s.ledger.ok
              ? `${s.ledger.issues.length} issue(s)`
              : "balanced, projections match"
          }
        />
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card
          title="Background jobs"
          subtitle="Run `flask worker` to process them"
        >
          <dl className="space-y-2 text-[13px]">
            {s &&
              Object.entries(s.jobs).map(([k, v]) => (
                <div key={k} className="flex justify-between">
                  <dt className="capitalize text-c-muted">{k}</dt>
                  <dd
                    className={`num ${k === "dead" && v ? "text-c-red" : ""}`}
                  >
                    {v}
                  </dd>
                </div>
              ))}
          </dl>
        </Card>
        <Card title="Webhook deliveries">
          <dl className="space-y-2 text-[13px]">
            {s &&
              Object.entries(s.webhook_deliveries).map(([k, v]) => (
                <div key={k} className="flex justify-between">
                  <dt className="capitalize text-c-muted">{k}</dt>
                  <dd
                    className={`num ${k === "dead" && v ? "text-c-red" : ""}`}
                  >
                    {v}
                  </dd>
                </div>
              ))}
          </dl>
        </Card>
        <Card title="Dependencies">
          <dl className="space-y-2.5 text-[13px]">
            {s &&
              Object.entries(s.providers).map(([name, p]) => (
                <div key={name} className="flex items-center justify-between">
                  <dt className="text-c-muted">Payments · {name}</dt>
                  <dd className="flex items-center gap-1.5">
                    {p.simulated && <SimulatedTag label="SIM" />}
                    <StatusBadge status={p.available ? "active" : "disabled"} />
                  </dd>
                </div>
              ))}
            {s && (
              <>
                <div className="flex items-center justify-between">
                  <dt className="text-c-muted">Fraud scoring</dt>
                  <dd className="text-[12px]">
                    {s.fraud_model.mode === "model"
                      ? `model ${s.fraud_model.version ?? ""}`
                      : "rules only"}
                  </dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-c-muted">Sanctions screening</dt>
                  <dd className="flex items-center gap-1.5">
                    {s.screening_provider.simulated && (
                      <SimulatedTag label="SIM" />
                    )}
                    <span className="text-[12px]">
                      {s.screening_provider.name}
                    </span>
                  </dd>
                </div>
              </>
            )}
          </dl>
        </Card>
      </div>
    </div>
  );
}
