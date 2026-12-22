import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { configureStore } from "@reduxjs/toolkit";
import RegisterScreen from "@/components/auth/RegisterScreen";
import authReducer from "@/store/authSlice";
import uiReducer from "@/store/uiSlice";

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useNavigate: () => vi.fn() };
});

const renderRegister = () =>
  render(
    <Provider
      store={configureStore({ reducer: { auth: authReducer, ui: uiReducer } })}
    >
      <MemoryRouter>
        <RegisterScreen />
      </MemoryRouter>
    </Provider>,
  );

describe("RegisterScreen", () => {
  it("shows the getting-started steps beside the form", () => {
    renderRegister();
    const steps = screen.getByRole("list", { name: "How it works" });
    expect(steps).toHaveTextContent("Create your workspace");
    expect(steps).toHaveTextContent("Explore the sandbox");
    expect(steps).toHaveTextContent("Go live");
    expect(
      screen.getByRole("heading", { name: "Create your account" }),
    ).toBeInTheDocument();
  });

  it("keeps the form fields and a link to sign in", () => {
    renderRegister();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login",
    );
  });
});
