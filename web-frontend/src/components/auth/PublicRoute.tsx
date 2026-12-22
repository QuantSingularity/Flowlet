import React from "react";
import { Navigate } from "react-router-dom";
import LoadingScreen from "@/components/layout/LoadingScreen";
import { useAuth } from "@/hooks/useAuth";

interface PublicRouteProps {
  children: React.ReactNode;
}

const PublicRoute: React.FC<PublicRouteProps> = ({ children }) => {
  const { isAuthenticated, isLoading } = useAuth();

  if (isLoading) return <LoadingScreen />;
  if (isAuthenticated) return <Navigate to="/app" replace />;

  return <>{children}</>;
};

export default PublicRoute;
