// Chart colours validated with the dataviz palette checker (dark surface #111B2E, light #FFFFFF).
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { useChartColors } from "./chartColors";
import { formatAmount } from "./format";

function TooltipBox({
  active,
  payload,
  label,
  money,
}: {
  active?: boolean;
  payload?: { name: string; value: number | string; color: string }[];
  label?: string;
  money?: string;
}) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-md border border-c-border bg-c-raised px-3 py-2 text-[12px] shadow-lg">
      <div className="mb-1 text-c-faint">{label}</div>
      {payload.map((p) => (
        <div key={p.name} className="flex items-center gap-2">
          <span className="h-0.5 w-3 rounded" style={{ background: p.color }} />
          <span className="text-c-muted">{p.name}</span>
          <span className="num ml-auto text-c-text">
            {money ? `${formatAmount(String(p.value))} ${money}` : p.value}
          </span>
        </div>
      ))}
    </div>
  );
}

const shortDate = (d: string) => {
  const dt = new Date(`${d}T00:00:00`);
  return Number.isNaN(dt.getTime())
    ? d
    : dt.toLocaleDateString(undefined, { month: "short", day: "numeric" });
};

/** Payments per day, failed stacked on top; a legend names both series. */
export function PaymentsBars({
  data,
}: {
  data: { date: string; ok: number; failed: number }[];
}) {
  const c = useChartColors();
  return (
    <div>
      <div
        className="mb-2 flex gap-4 text-[11px] text-c-muted"
        aria-hidden="true"
      >
        <span className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-sm"
            style={{ background: c.primary }}
          />
          Other outcomes
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-sm"
            style={{ background: c.failed }}
          />
          Failed
        </span>
      </div>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart
          data={data}
          margin={{ top: 4, right: 4, left: -18, bottom: 0 }}
          barCategoryGap="18%"
        >
          <CartesianGrid vertical={false} stroke={c.grid} />
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tick={{ fill: c.axis, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: c.axis, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: c.grid, opacity: 0.5 }}
            content={<TooltipBox />}
            labelFormatter={shortDate}
          />
          <Bar
            maxBarSize={36}
            dataKey="ok"
            name="Other outcomes"
            stackId="a"
            fill={c.primary}
          />
          <Bar
            maxBarSize={36}
            dataKey="failed"
            name="Failed"
            stackId="a"
            fill={c.failed}
            radius={[3, 3, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

/** Settled volume in one currency (never summed across currencies). */
export function VolumeArea({
  data,
  currency,
}: {
  data: { date: string; value: number }[];
  currency: string;
}) {
  const c = useChartColors();
  return (
    <ResponsiveContainer width="100%" height={200}>
      <AreaChart data={data} margin={{ top: 4, right: 4, left: -6, bottom: 0 }}>
        <defs>
          <linearGradient id="vol" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={c.primary} stopOpacity={0.28} />
            <stop offset="100%" stopColor={c.primary} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} stroke={c.grid} />
        <XAxis
          dataKey="date"
          tickFormatter={shortDate}
          tick={{ fill: c.axis, fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          minTickGap={24}
        />
        <YAxis
          tick={{ fill: c.axis, fontSize: 11 }}
          axisLine={false}
          tickLine={false}
          tickFormatter={(v) => formatAmount(String(v))}
        />
        <Tooltip
          cursor={{ stroke: c.axis, strokeWidth: 1 }}
          content={<TooltipBox money={currency} />}
          labelFormatter={shortDate}
        />
        <Area
          type="monotone"
          dataKey="value"
          name={`Settled ${currency}`}
          stroke={c.primary}
          strokeWidth={2}
          fill="url(#vol)"
          activeDot={{ r: 4, stroke: c.surface, strokeWidth: 2 }}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}

/** Screened vs flagged per day for the Fraud Center. */
export function FlagBars({
  data,
}: {
  data: { date: string; review: number; block: number; screened: number }[];
}) {
  const c = useChartColors();
  const rows = data.map((d) => ({
    date: d.date,
    allowed: d.screened - d.review - d.block,
    flagged: d.review + d.block,
  }));
  return (
    <div>
      <div
        className="mb-2 flex gap-4 text-[11px] text-c-muted"
        aria-hidden="true"
      >
        <span className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-sm"
            style={{ background: c.primary }}
          />
          Allowed
        </span>
        <span className="flex items-center gap-1.5">
          <span
            className="h-2 w-2 rounded-sm"
            style={{ background: c.failed }}
          />
          Review or block
        </span>
      </div>
      <ResponsiveContainer width="100%" height={180}>
        <BarChart
          data={rows}
          margin={{ top: 4, right: 4, left: -18, bottom: 0 }}
          barCategoryGap="18%"
        >
          <CartesianGrid vertical={false} stroke={c.grid} />
          <XAxis
            dataKey="date"
            tickFormatter={shortDate}
            tick={{ fill: c.axis, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: c.axis, fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip
            cursor={{ fill: c.grid, opacity: 0.5 }}
            content={<TooltipBox />}
            labelFormatter={shortDate}
          />
          <Bar
            maxBarSize={36}
            dataKey="allowed"
            name="Allowed"
            stackId="a"
            fill={c.primary}
          />
          <Bar
            maxBarSize={36}
            dataKey="flagged"
            name="Review or block"
            stackId="a"
            fill={c.failed}
            radius={[3, 3, 0, 0]}
          />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
