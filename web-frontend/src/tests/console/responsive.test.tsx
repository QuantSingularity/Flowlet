import { describe, it, expect, vi } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";

vi.mock("@/hooks/useResponsive", () => ({
  useResponsive: () => ({
    isMobile: true,
    isTablet: false,
    isDesktop: false,
    width: 375,
  }),
}));

import { DataTable, DetailPane } from "@/console/ui";

type Row = { id: string; amount: string; status: string };
const rows: Row[] = [
  { id: "pay_1", amount: "10.00", status: "succeeded" },
  { id: "pay_2", amount: "4.50", status: "failed" },
];
const columns = [
  { key: "id", header: "Payment", render: (r: Row) => r.id },
  { key: "amount", header: "Amount", render: (r: Row) => r.amount },
  { key: "status", header: "Status", render: (r: Row) => r.status },
  {
    key: "actions",
    header: "",
    render: () => <button type="button">Refund</button>,
  },
];

describe("phone layouts", () => {
  it("renders table rows as labelled cards", () => {
    const onRowClick = vi.fn();
    render(
      <DataTable
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        onRowClick={onRowClick}
      />,
    );
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    const items = within(screen.getByRole("list")).getAllByRole("listitem");
    expect(items).toHaveLength(2);
    expect(within(items[0]).getByText("pay_1")).toBeInTheDocument();
    expect(within(items[0]).getByText("Amount")).toBeInTheDocument();
    expect(within(items[0]).getByText("10.00")).toBeInTheDocument();
    expect(
      within(items[0]).getByRole("button", { name: "Refund" }),
    ).toBeInTheDocument();
    fireEvent.click(within(items[1]).getByText("pay_2"));
    expect(onRowClick).toHaveBeenCalledWith(rows[1]);
  });

  it("shows the empty state as cards too", () => {
    render(
      <DataTable
        columns={columns}
        rows={[]}
        rowKey={(r) => r.id}
        empty={<p>No payments</p>}
      />,
    );
    expect(screen.getByText("No payments")).toBeInTheDocument();
  });

  it("opens a detail pane as a closable sheet", () => {
    const onClose = vi.fn();
    render(
      <DetailPane open title="Entry je_1" onClose={onClose}>
        <p>Lines</p>
      </DetailPane>,
    );
    const sheet = screen.getByRole("dialog", { name: "Entry je_1" });
    expect(within(sheet).getByText("Lines")).toBeInTheDocument();
    fireEvent.click(within(sheet).getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalled();
  });
});
