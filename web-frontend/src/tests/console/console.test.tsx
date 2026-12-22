import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import {
  render,
  screen,
  waitFor,
  fireEvent,
  within,
} from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { Provider } from "react-redux";

import { store } from "@/store";
import { TokenManager } from "@/lib/api/client";
import { formatAmount, riskTone } from "@/console/format";
import { newIdempotencyKey, selection, v2, V2Error } from "@/console/api";
import { RiskChip, StatusBadge, Money } from "@/console/ui";
import ConsoleLayout from "@/console/shell/ConsoleLayout";
import Payments from "@/console/screens/Payments";
import Overview from "@/console/screens/Overview";
import Reconciliation from "@/console/screens/Reconciliation";

type Handler = (url: string, init: RequestInit) => unknown;

function mockApi(routes: Record<string, Handler | unknown>) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fn = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = String(input);
    calls.push({ url, init });
    const key = Object.keys(routes)
      .sort((a, b) => b.length - a.length)
      .find((k) => {
        const [method, path] = k.includes(" ") ? k.split(" ") : ["GET", k];
        return (
          (init.method ?? "GET") === method && url.startsWith(`/api/v2${path}`)
        );
      });
    if (!key)
      return new Response(
        JSON.stringify({ error: { code: "NOT_MOCKED", message: url } }),
        { status: 404 },
      );
    const value = routes[key];
    const body =
      typeof value === "function" ? (value as Handler)(url, init) : value;
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fn);
  return calls;
}

const OWNER = [
  "payments:read",
  "payments:create",
  "payments:refund",
  "wallets:read",
  "wallets:manage",
  "ledger:read",
  "ledger:reverse",
  "recon:run",
  "fraud:read",
  "fraud:decide",
  "compliance:read",
  "compliance:manage",
  "workflows:read",
  "workflows:manage",
  "workflows:run",
  "developers:manage",
  "org:manage",
  "audit:read",
];

function orgRoutes(permissions = OWNER, role = "owner") {
  return {
    "/orgs/current": {
      organization: { id: "org_1", name: "Acme Marketplace" },
      environment: "sandbox",
      role,
      permissions,
      user: { id: "u1", email: "ops@acme.test", name: "Ops Person" },
    },
    "/orgs": { data: [{ id: "org_1", name: "Acme Marketplace", role }] },
  };
}

function renderConsole(path: string, element: React.ReactNode, child = "") {
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/app" element={<ConsoleLayout />}>
            <Route index element={element} />
            {child && <Route path={child} element={element} />}
          </Route>
        </Routes>
      </MemoryRouter>
    </Provider>,
  );
}

beforeEach(() => {
  localStorage.clear();
  TokenManager.setAccessToken("header.payload.sig");
});
afterEach(() => {
  vi.unstubAllGlobals();
  document.documentElement.className = "";
});

describe("money and risk formatting", () => {
  it("groups decimal strings without float conversion", () => {
    expect(formatAmount("1234567.89")).toBe("1,234,567.89");
    expect(formatAmount("-50.00")).toBe("−50.00");
    expect(formatAmount("12345678901234567.01")).toBe(
      "12,345,678,901,234,567.01",
    );
    expect(formatAmount(null)).toBe("—");
  });
  it("bands risk scores consistently", () => {
    expect(riskTone(10)).toBe("green");
    expect(riskTone(40)).toBe("amber");
    expect(riskTone(75)).toBe("red");
  });
  it("renders shared chips", () => {
    render(
      <>
        <RiskChip score={7} />
        <StatusBadge status="requires_review" />
        <Money amount="10.5" currency="EUR" />
      </>,
    );
    expect(screen.getByText("07")).toBeInTheDocument();
    expect(screen.getByText("requires review")).toBeInTheDocument();
    expect(screen.getByText("EUR")).toBeInTheDocument();
  });
});

describe("v2 client", () => {
  it("sends token, org, environment and idempotency headers", async () => {
    const calls = mockApi({ "POST /payments": { id: "pay_1" } });
    selection.setOrg("org_9");
    selection.setEnv("live");
    await v2("/payments", {
      method: "POST",
      body: { a: 1 },
      idempotencyKey: "k-1",
    });
    const h = calls[0].init.headers as Record<string, string>;
    expect(h.Authorization).toBe("Bearer header.payload.sig");
    expect(h["X-Flowlet-Org"]).toBe("org_9");
    expect(h["X-Flowlet-Environment"]).toBe("live");
    expect(h["Idempotency-Key"]).toBe("k-1");
  });
  it("surfaces API error codes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async () =>
          new Response(
            JSON.stringify({
              error: { code: "INSUFFICIENT_FUNDS", message: "Not enough" },
            }),
            { status: 422 },
          ),
      ),
    );
    await expect(v2("/x")).rejects.toMatchObject({
      code: "INSUFFICIENT_FUNDS",
      status: 422,
    } satisfies Partial<V2Error>);
  });
  it("makes unique idempotency keys", () => {
    expect(newIdempotencyKey()).not.toBe(newIdempotencyKey());
  });
});

describe("console shell", () => {
  it("recovers when the remembered workspace belongs to another user", async () => {
    localStorage.setItem("flowlet_console_org", "org_of_previous_user");
    const calls = mockApi({
      ...orgRoutes(),
      "/metrics/overview": {
        currencies: [],
        series: [],
        pending_reviews: 0,
        fraud: null,
        jobs: { queued: 0, running: 0, dead: 0 },
        api: { requests: 0, p95_ms: null },
      },
    });
    renderConsole("/app", <Overview />);
    expect(
      await screen.findByText(
        "No payments in this window",
        {},
        { timeout: 3000 },
      ),
    ).toBeInTheDocument();
    const header = (u: string) =>
      (
        calls.find((c) => c.url.endsWith(u))!.init.headers as Record<
          string,
          string
        >
      )["X-Flowlet-Org"];
    expect(header("/api/v2/orgs")).toBeUndefined();
    expect(header("/api/v2/orgs/current")).toBe("org_1");
  });

  it("shows the sandbox ribbon and only the nav a role may use", async () => {
    mockApi({
      ...orgRoutes(
        [
          "payments:read",
          "wallets:read",
          "ledger:read",
          "fraud:read",
          "compliance:read",
          "workflows:read",
        ],
        "viewer",
      ),
      "/metrics/overview": {
        currencies: [],
        series: [],
        pending_reviews: 0,
        fraud: null,
        jobs: { queued: 0, running: 0, dead: 0 },
        api: { requests: 0, p95_ms: null },
      },
    });
    renderConsole("/app", <Overview />);
    expect(
      await screen.findByText(/Sandbox · test data only/),
    ).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Console" });
    // The nav fills in once the workspace's permissions load.
    expect(await within(nav).findByText("Payments")).toBeInTheDocument();
    expect(within(nav).queryByText("Developers")).not.toBeInTheDocument();
    expect(within(nav).queryByText("Reconciliation")).not.toBeInTheDocument();
    expect(
      await screen.findByText("No payments in this window"),
    ).toBeInTheDocument();
    expect(document.documentElement.classList.contains("console-theme")).toBe(
      true,
    );
  });

  it("opens the menu drawer from the top bar and closes it after navigating", async () => {
    mockApi({
      ...orgRoutes(),
      "/metrics/overview": {
        currencies: [],
        series: [],
        pending_reviews: 0,
        fraud: null,
        jobs: { queued: 0, running: 0, dead: 0 },
        api: { requests: 0, p95_ms: null },
      },
    });
    renderConsole("/app", <Overview />);
    const nav = await screen.findByRole("navigation", { name: "Console" });
    expect(nav).toHaveAttribute("data-open", "false");
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    expect(nav).toHaveAttribute("data-open", "true");
    fireEvent.keyDown(window, { key: "Escape" });
    expect(nav).toHaveAttribute("data-open", "false");
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    fireEvent.click(await within(nav).findByText("Payments"));
    await waitFor(() => expect(nav).toHaveAttribute("data-open", "false"));
  });

  it("shows a bottom bar with the destinations a role may use", async () => {
    mockApi({
      ...orgRoutes(["payments:read", "wallets:read"], "viewer"),
      "/metrics/overview": {
        currencies: [],
        series: [],
        pending_reviews: 0,
        fraud: null,
        jobs: { queued: 0, running: 0, dead: 0 },
        api: { requests: 0, p95_ms: null },
      },
    });
    renderConsole("/app", <Overview />);
    const quick = await screen.findByRole("navigation", { name: "Quick" });
    // The bar fills in once the workspace's permissions load.
    expect(
      await within(quick).findByRole("link", { name: /Payments/ }),
    ).toBeInTheDocument();
    expect(
      within(quick).getByRole("link", { name: /Overview/ }),
    ).toBeInTheDocument();
    expect(
      within(quick).queryByRole("link", { name: /Fraud/ }),
    ).not.toBeInTheDocument();
    expect(
      within(quick).getByRole("button", { name: "More" }),
    ).toBeInTheDocument();
  });

  it("remembers the overview date range", async () => {
    const calls = mockApi({
      ...orgRoutes(),
      "/metrics/overview": {
        currencies: [],
        series: [],
        pending_reviews: 0,
        fraud: null,
        jobs: { queued: 0, running: 0, dead: 0 },
        api: { requests: 0, p95_ms: null },
      },
    });
    const first = renderConsole("/app", <Overview />);
    fireEvent.click(await screen.findByRole("tab", { name: "90d" }));
    await waitFor(() =>
      expect(calls.some((c) => c.url.includes("days=90"))).toBe(true),
    );
    first.unmount();
    calls.length = 0;
    renderConsole("/app", <Overview />);
    expect(await screen.findByRole("tab", { name: "90d" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await waitFor(() =>
      expect(
        calls.some((c) => c.url.includes("/metrics/overview?days=90")),
      ).toBe(true),
    );
  });

  it("shows an error state instead of fake data when the API fails", async () => {
    mockApi({
      ...orgRoutes(),
      "/metrics/overview": () => {
        throw new Error("boom");
      },
    });
    renderConsole("/app", <Overview />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("payments", () => {
  it("lists payments and creates one with an idempotency key", async () => {
    const calls = mockApi({
      ...orgRoutes(),
      "/payments": {
        data: [
          {
            id: "pay_abc123",
            type: "deposit",
            status: "succeeded",
            amount: "100.00",
            currency: "EUR",
            risk_score: 12,
            provider: "sandbox",
            created_at: new Date().toISOString(),
          },
        ],
      },
      "/wallets": {
        data: [
          {
            id: "wal_1",
            label: "Alice",
            owner_ref: "cust_1",
            currency: "EUR",
            balance: "0.00",
            status: "active",
          },
        ],
        total: 1,
      },
      "POST /payments": {
        id: "pay_new",
        type: "deposit",
        status: "succeeded",
        amount: "25.00",
        currency: "EUR",
      },
    });
    renderConsole("/app/payments", <Payments />, "payments");
    expect(await screen.findByText("pay_abc123")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /New payment/ }));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() =>
      expect(
        within(dialog).getByRole("option", { name: /Alice/ }),
      ).toBeInTheDocument(),
    );
    const selects = within(dialog).getAllByRole("combobox");
    fireEvent.change(selects[1], { target: { value: "wal_1" } });
    fireEvent.change(within(dialog).getByPlaceholderText("0.00"), {
      target: { value: "25.00" },
    });
    fireEvent.click(
      within(dialog).getByRole("button", { name: "Create payment" }),
    );
    await waitFor(() =>
      expect(calls.some((c) => c.init.method === "POST")).toBe(true),
    );
    const post = calls.find((c) => c.init.method === "POST")!;
    expect(
      (post.init.headers as Record<string, string>)["Idempotency-Key"],
    ).toMatch(/^console-/);
    expect(JSON.parse(String(post.init.body))).toMatchObject({
      type: "deposit",
      wallet_id: "wal_1",
      amount: "25.00",
      currency: "EUR",
      metadata: { simulate: "succeed" },
    });
  });

  it("rejects malformed amounts before sending", async () => {
    mockApi({
      ...orgRoutes(),
      "/payments": { data: [] },
      "/wallets": {
        data: [
          {
            id: "wal_1",
            label: "Alice",
            owner_ref: "c",
            currency: "EUR",
            balance: "0.00",
            status: "active",
          },
        ],
        total: 1,
      },
    });
    renderConsole("/app/payments?new=1", <Payments />, "payments");
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByPlaceholderText("0.00"), {
      target: { value: "12.3.4" },
    });
    expect(
      within(dialog).getByText(/Use a positive decimal/),
    ).toBeInTheDocument();
    expect(
      within(dialog).getByRole("button", { name: "Create payment" }),
    ).toBeDisabled();
  });

  it("renders a reconciliation run with the backend's nested summary", async () => {
    const run = {
      id: "rec_1",
      provider: "sandbox",
      status: "completed",
      started_by: "user:1",
      started_at: new Date().toISOString(),
      finished_at: new Date().toISOString(),
      summary: {
        counts: { matched: 3, amount_mismatch: 1 },
        needs_attention: 1,
      },
    };
    mockApi({
      ...orgRoutes(),
      "/reconciliation/runs/rec_1": {
        ...run,
        items: [
          {
            id: "it_1",
            kind: "amount_mismatch",
            payment_id: "pay_1",
            external_ref: "sbx_1",
            internal_amount: "10.00",
            provider_amount: "12.00",
            currency: "EUR",
            detail: "Flowlet 10.00 vs provider 12.00 EUR",
            resolution: "open",
            resolved_by: null,
            note: null,
          },
        ],
      },
      "/reconciliation/runs": { data: [run] },
    });
    renderConsole("/app/reconciliation", <Reconciliation />, "reconciliation");
    // Workspace, run list and run detail load one after another.
    expect(
      await screen.findByText("needs attention", {}, { timeout: 3000 }),
    ).toBeInTheDocument();
    expect(screen.getByText("matched")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Resolve" })).toBeInTheDocument();
  });
});
