import React from "react";
import { Navigate, useSearchParams } from "react-router-dom";
import LoadingScreen from "@/components/layout/LoadingScreen";
import { useAuth } from "@/hooks/useAuth";
import { safeNext } from "@/lib/api/session";

interface PublicRouteProps {
  children: React.ReactNode;
}

const PublicRoute: React.FC<PublicRouteProps> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();
  const [params] = useSearchParams();

  if (isLoading) return <LoadingScreen />;
  if (isAuthenticated)
    return <Navigate to={safeNext(params.get("next"))} replace />;

  return <>{children}</>;
};

export default PublicRoute;
