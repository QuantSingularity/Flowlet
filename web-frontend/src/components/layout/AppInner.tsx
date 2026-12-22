import React, { lazy } from "react";
import {
  Navigate,
  Route,
  BrowserRouter as Router,
  Routes,
} from "react-router-dom";
import { Toaster } from "sonner";

import LoginScreen from "@/components/auth/LoginScreen";
import RegisterScreen from "@/components/auth/RegisterScreen";
import OnboardingFlow from "@/components/auth/OnboardingFlow";
import ProtectedRoute from "@/components/auth/ProtectedRoute";
import ConsoleLayout from "@/console/shell/ConsoleLayout";
const Overview = lazy(() => import("@/console/screens/Overview"));
const Payments = lazy(() => import("@/console/screens/Payments"));
const PaymentTrace = lazy(() => import("@/console/screens/PaymentTrace"));
const Accounts = lazy(() => import("@/console/screens/Accounts"));
const WalletDetail = lazy(() =>
  import("@/console/screens/Accounts").then((m) => ({
    default: m.WalletDetail,
  })),
);
const Ledger = lazy(() => import("@/console/screens/Ledger"));
const Reconciliation = lazy(() => import("@/console/screens/Reconciliation"));
const FraudCenter = lazy(() => import("@/console/screens/Fraud"));
const Investigation = lazy(() =>
  import("@/console/screens/Fraud").then((m) => ({ default: m.Investigation })),
);
const Compliance = lazy(() => import("@/console/screens/Compliance"));
const Workflows = lazy(() => import("@/console/screens/Workflows"));
const WorkflowRunView = lazy(() =>
  import("@/console/screens/Workflows").then((m) => ({
    default: m.WorkflowRunView,
  })),
);
const WorkflowDesigner = lazy(
  () => import("@/console/screens/WorkflowDesigner"),
);
const Developers = lazy(() => import("@/console/screens/Developers"));
const Organization = lazy(() => import("@/console/screens/Organization"));
const System = lazy(() => import("@/console/screens/System"));
import PublicRoute from "@/components/auth/PublicRoute";
import SessionWatcher from "@/components/auth/SessionWatcher";
import LoadingScreen from "@/components/layout/LoadingScreen";
import OfflineIndicator from "@/components/layout/OfflineIndicator";
import ForgotPasswordScreen from "@/components/pages/public/ForgotPasswordScreen";
import HomePage from "@/components/pages/public/HomePage";
import PaymentsPage from "@/components/pages/public/PaymentsPage";
import CompliancePage from "@/components/pages/public/CompliancePage";
import DeveloperPortalPage from "@/components/pages/public/DeveloperPortalPage";
import NotFoundPage from "@/components/pages/NotFoundPage";

import { useOnlineStatus } from "@/hooks";
import { useAuth } from "@/hooks/useAuth";

const AppInner: React.FC = () => {
  const { isLoading } = useAuth();
  const isOnline = useOnlineStatus();

  if (isLoading) return <LoadingScreen />;

  return (
    <div className="min-h-screen bg-background text-foreground">
      <Router>
        <SessionWatcher />
        {!isOnline && <OfflineIndicator />}

        <Routes>
          {/* Root: redirect to public homepage */}
          <Route path="/" element={<Navigate to="/home" replace />} />

          {/* Public marketing pages */}
          <Route path="/home" element={<HomePage />} />
          <Route path="/payments" element={<PaymentsPage />} />
          <Route path="/compliance" element={<CompliancePage />} />
          <Route path="/developer" element={<DeveloperPortalPage />} />

          {/* Auth routes - redirect to /dashboard if already logged in */}
          <Route
            path="/login"
            element={
              <PublicRoute>
                <LoginScreen />
              </PublicRoute>
            }
          />
          <Route
            path="/register"
            element={
              <PublicRoute>
                <RegisterScreen />
              </PublicRoute>
            }
          />
          <Route
            path="/onboarding"
            element={
              <PublicRoute>
                <OnboardingFlow />
              </PublicRoute>
            }
          />
          <Route
            path="/forgot-password"
            element={
              <PublicRoute>
                <ForgotPasswordScreen />
              </PublicRoute>
            }
          />

          {/* Flowlet Console (org-scoped /api/v2) */}
          <Route
            path="/app"
            element={
              <ProtectedRoute>
                <ConsoleLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Overview />} />
            <Route path="payments" element={<Payments />} />
            <Route path="payments/:id" element={<PaymentTrace />} />
            <Route path="accounts" element={<Accounts />} />
            <Route path="accounts/:id" element={<WalletDetail />} />
            <Route path="ledger" element={<Ledger />} />
            <Route path="reconciliation" element={<Reconciliation />} />
            <Route path="fraud" element={<FraudCenter />} />
            <Route path="fraud/cases/:paymentId" element={<Investigation />} />
            <Route path="compliance" element={<Compliance />} />
            <Route path="workflows" element={<Workflows />} />
            <Route path="workflows/:id" element={<WorkflowDesigner />} />
            <Route path="workflow-runs/:id" element={<WorkflowRunView />} />
            <Route path="developers" element={<Developers />} />
            <Route path="organization" element={<Organization />} />
            <Route path="system" element={<System />} />
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Route>

          {/* Former consumer screens now live in the console */}
          {[
            ["/dashboard", "/app"],
            ["/wallet", "/app/accounts"],
            ["/wallet/*", "/app/accounts"],
            ["/cards/*", "/app/accounts"],
            ["/cards", "/app/accounts"],
            ["/analytics", "/app"],
            ["/budgeting", "/app"],
            ["/financial-planning", "/app"],
            ["/chat", "/app"],
            ["/alerts", "/app/fraud"],
            ["/fraud-detection", "/app/fraud"],
            ["/security/*", "/app/organization"],
            ["/security", "/app/organization"],
            ["/workflows", "/app/workflows"],
            ["/settings", "/app/organization"],
            ["/profile", "/app/organization"],
            ["/notifications", "/app"],
          ].map(([from, to]) => (
            <Route
              key={from}
              path={from}
              element={<Navigate to={to} replace />}
            />
          ))}

          <Route path="*" element={<NotFoundPage />} />
        </Routes>

        <Toaster
          position="top-right"
          toastOptions={{
            duration: 4000,
            style: {
              background: "hsl(var(--background))",
              color: "hsl(var(--foreground))",
              border: "1px solid hsl(var(--border))",
              borderRadius: "0.75rem",
              fontSize: "13px",
            },
          }}
        />
      </Router>
    </div>
  );
};

export default AppInner;
