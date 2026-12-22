import { describe, it, expect } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { Provider } from "react-redux";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { configureStore } from "@reduxjs/toolkit";

import ProtectedRoute from "@/components/auth/ProtectedRoute";
import PublicRoute from "@/components/auth/PublicRoute";
import SessionWatcher from "@/components/auth/SessionWatcher";
import authReducer from "@/store/authSlice";
import uiReducer from "@/store/uiSlice";
import { SESSION_EXPIRED_EVENT, safeNext } from "@/lib/api/session";

const store = (signedIn: boolean) =>
  configureStore({
    reducer: { auth: authReducer, ui: uiReducer },
    preloadedState: {
      auth: {
        ...authReducer(undefined, { type: "init" }),
        isAuthenticated: signedIn,
        isLoading: false,
      },
    },
  });

function Where() {
  const l = useLocation();
  return <p data-testid="where">{l.pathname + l.search}</p>;
}

const app = (signedIn: boolean, path: string) =>
  render(
    <Provider store={store(signedIn)}>
      <MemoryRouter initialEntries={[path]}>
        <SessionWatcher />
        <Routes>
          <Route
            path="/login"
            element={
              <PublicRoute>
                <Where />
              </PublicRoute>
            }
          />
          <Route
            path="/app/*"
            element={
              <ProtectedRoute>
                <Where />
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    </Provider>,
  );

describe("returning after sign-in", () => {
  it("sends a signed-out visitor to sign-in with the page to come back to", () => {
    app(false, "/app/ledger?entry=je_1");
    expect(screen.getByTestId("where")).toHaveTextContent(
      "/login?next=%2Fapp%2Fledger%3Fentry%3Dje_1",
    );
  });

  it("goes back to that page once signed in", () => {
    app(true, "/login?next=%2Fapp%2Fledger%3Fentry%3Dje_1");
    expect(screen.getByTestId("where")).toHaveTextContent(
      "/app/ledger?entry=je_1",
    );
  });

  it("signs out and keeps the page when the session can't be renewed", () => {
    app(true, "/app/fraud");
    expect(screen.getByTestId("where")).toHaveTextContent("/app/fraud");
    act(() => {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    });
    expect(screen.getByTestId("where")).toHaveTextContent(
      "/login?next=%2Fapp%2Ffraud",
    );
  });

  it("only returns to pages inside Flowlet", () => {
    expect(safeNext("/app/ledger")).toBe("/app/ledger");
    expect(safeNext("//evil.example/x")).toBe("/app");
    expect(safeNext("/\\evil.example")).toBe("/app");
    expect(safeNext("https://evil.example")).toBe("/app");
    expect(safeNext(null)).toBe("/app");
  });
});
