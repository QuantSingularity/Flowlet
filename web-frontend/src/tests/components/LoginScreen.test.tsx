import { describe, it, expect, vi, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Provider } from "react-redux";
import { MemoryRouter } from "react-router-dom";
import { configureStore } from "@reduxjs/toolkit";
import LoginScreen from "@/components/auth/LoginScreen";
import authReducer from "@/store/authSlice";
import uiReducer from "@/store/uiSlice";
import BrandLogo from "@/components/brand/BrandLogo";
import { authService } from "@/lib/api/authService";

vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return { ...actual, useNavigate: () => vi.fn() };
});

const createStore = (signedIn = false) =>
  configureStore({
    reducer: { auth: authReducer, ui: uiReducer },
    preloadedState: signedIn
      ? {
          auth: {
            ...authReducer(undefined, { type: "init" }),
            isAuthenticated: true,
          },
        }
      : undefined,
  });

afterEach(() => vi.restoreAllMocks());

const renderLogin = () =>
  render(
    <Provider store={createStore()}>
      <MemoryRouter>
        <LoginScreen />
      </MemoryRouter>
    </Provider>,
  );

describe("LoginScreen", () => {
  it("renders email and password fields", () => {
    renderLogin();
    expect(screen.getByLabelText(/email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
  });

  it("does not prefill or advertise credentials", () => {
    renderLogin();
    expect(screen.queryByText("demo@flowlet.com")).not.toBeInTheDocument();
    expect(screen.getByLabelText(/email/i)).toHaveValue("");
  });

  it("toggles password visibility", async () => {
    renderLogin();
    const passwordInput = screen.getByLabelText(/password/i);
    expect(passwordInput).toHaveAttribute("type", "password");

    const toggleBtn = screen.getByRole("button", { name: "" });
    await userEvent.click(toggleBtn);
    expect(passwordInput).toHaveAttribute("type", "text");
  });

  it("shows validation error for invalid email", async () => {
    renderLogin();
    const emailInput = screen.getByLabelText(/email/i);
    await userEvent.clear(emailInput);
    await userEvent.type(emailInput, "not-an-email");
    fireEvent.submit(screen.getByRole("button", { name: /sign in/i }));
    await waitFor(() => {
      expect(screen.getByText(/valid email/i)).toBeInTheDocument();
    });
  });

  it("has a link to register page", () => {
    renderLogin();
    const registerLink = screen.getByRole("link", { name: /create account/i });
    expect(registerLink).toHaveAttribute("href", "/register");
  });

  it("has a link to forgot password page", () => {
    renderLogin();
    const forgotLink = screen.getByRole("link", { name: /forgot password/i });
    expect(forgotLink).toHaveAttribute("href", "/forgot-password");
  });

  it("offers one-click demo sign-in when the backend lists demo accounts", async () => {
    const account = {
      key: "demo",
      label: "Demo analyst",
      email: "demo@flowlet.example",
      password: "FlowletDemo!2026",
      description: "Admin of the Lumen Pay demo workspace",
    };
    vi.spyOn(authService, "getDemoAccounts").mockResolvedValue([account]);
    const login = vi.spyOn(authService, "login").mockResolvedValue({
      user: { id: "u1", email: account.email } as never,
      access_token: "t",
    });
    renderLogin();
    const button = await screen.findByRole("button", {
      name: /sign in as demo analyst/i,
    });
    expect(
      screen.getByText(/demo@flowlet.example · FlowletDemo!2026/),
    ).toBeInTheDocument();
    await userEvent.click(button);
    await waitFor(() =>
      expect(login).toHaveBeenCalledWith({
        email: account.email,
        password: account.password,
      }),
    );
  });
});

describe("BrandLogo", () => {
  const renderLogo = (signedIn: boolean) =>
    render(
      <Provider store={createStore(signedIn)}>
        <MemoryRouter>
          <BrandLogo />
        </MemoryRouter>
      </Provider>,
    );

  it("links to the home page when signed out", () => {
    renderLogo(false);
    expect(
      screen.getByRole("link", { name: /flowlet, go to home page/i }),
    ).toHaveAttribute("href", "/home");
  });

  it("links to the console overview when signed in", () => {
    renderLogo(true);
    expect(
      screen.getByRole("link", { name: /flowlet, go to overview/i }),
    ).toHaveAttribute("href", "/app");
  });
});
