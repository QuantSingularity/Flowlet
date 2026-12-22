import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import LoadingScreen from "@/components/layout/LoadingScreen";
import { useAuth } from "@/hooks/useAuth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requiredRole?: string;
}

const ProtectedRoute: React.FC<ProtectedRouteProps> = ({
  children,
  requiredRole,
}) => {
  const { isAuthenticated, isLoading, user } = useAuth();
  const { pathname, search } = useLocation();

  if (isLoading) return <LoadingScreen />;
  if (!isAuthenticated) {
    // Remember the page so sign-in can bring the user straight back to it.
    return (
      <Navigate
        to={`/login?next=${encodeURIComponent(pathname + search)}`}
        replace
      />
    );
  }
  if (requiredRole && user?.role !== requiredRole)
    return <Navigate to="/app" replace />;

  return <>{children}</>;
};

export default ProtectedRoute;
