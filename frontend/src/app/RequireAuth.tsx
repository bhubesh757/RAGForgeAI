import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router-dom";

import { ErrorState, LoadingState } from "@/components/ui/states";
import { queryKeys } from "@/hooks/queryKeys";
import { authApi } from "@/services/authApi";
import { useAuthStore } from "@/stores/authStore";

/** Gate for authenticated routes: redirects to login and loads the current user. */
export function RequireAuth() {
  const token = useAuthStore((s) => s.token);
  const setUser = useAuthStore((s) => s.setUser);
  const location = useLocation();
  const me = useQuery({ queryKey: queryKeys.me, queryFn: authApi.me, enabled: token !== null });

  useEffect(() => {
    if (me.data) setUser(me.data);
  }, [me.data, setUser]);

  if (!token) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (me.isLoading) return <LoadingState label="Loading your workspace" />;
  if (me.error) {
    return (
      <div className="p-6">
        <ErrorState error={me.error} onRetry={() => void me.refetch()} />
      </div>
    );
  }
  return <Outlet />;
}
