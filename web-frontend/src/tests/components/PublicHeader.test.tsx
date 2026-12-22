import { describe, it, expect } from "vitest";
import { fireEvent, render, screen, within } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { configureStore } from "@reduxjs/toolkit";
import PublicHeader from "@/components/public/PublicHeader";
import authReducer from "@/store/authSlice";
import uiReducer from "@/store/uiSlice";

const renderHeader = () =>
  render(
    <Provider
      store={configureStore({ reducer: { auth: authReducer, ui: uiReducer } })}
    >
      <MemoryRouter initialEntries={["/payments"]}>
        <PublicHeader />
      </MemoryRouter>
    </Provider>,
  );

describe("PublicHeader", () => {
  it("opens and closes the mobile menu", () => {
    renderHeader();
    expect(
      screen.queryByRole("navigation", { name: "Mobile" }),
    ).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }));
    const menu = screen.getByRole("navigation", { name: "Mobile" });
    expect(
      within(menu).getByRole("link", { name: "Developers" }),
    ).toHaveAttribute("href", "/developer");
    expect(
      within(menu).getByRole("link", { name: "Get started" }),
    ).toHaveAttribute("href", "/register");
    fireEvent.click(screen.getByRole("button", { name: "Close menu" }));
    expect(
      screen.queryByRole("navigation", { name: "Mobile" }),
    ).not.toBeInTheDocument();
  });

  it("marks the current page", () => {
    renderHeader();
    const main = screen.getByRole("navigation", { name: "Main" });
    expect(
      within(main).getByRole("link", { name: "Payments" }),
    ).toHaveAttribute("aria-current", "page");
  });
});
