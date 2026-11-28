import { QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { createBrowserRouter, RouterProvider } from "react-router-dom";

import { createQueryClient } from "@/app/queryClient";
import { routes } from "@/app/routes";
import { onUnauthorized } from "@/services/http";
import { useAuthStore } from "@/stores/authStore";

/** Router basename follows Vite's `base` (e.g. "/RAGForgeAI/" on GitHub Pages, "/" locally). */
const router = createBrowserRouter(routes, { basename: import.meta.env.BASE_URL });

/** Root component: query cache, session expiry handling and routing. */
export function App() {
  const [queryClient] = useState(createQueryClient);

  useEffect(() => {
    // Any 401 means the token is missing/expired: drop the session; RequireAuth redirects to login.
    onUnauthorized(() => {
      useAuthStore.getState().signOut();
      queryClient.clear();
    });
    return () => onUnauthorized(null);
  }, [queryClient]);

  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
