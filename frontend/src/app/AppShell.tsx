import * as DropdownMenu from "@radix-ui/react-dropdown-menu";
import { useQueryClient } from "@tanstack/react-query";
import { KeyRound, LogOut, UserCircle2 } from "lucide-react";
import { Link, Outlet, useNavigate } from "react-router-dom";

import { ThemeToggle } from "@/components/ThemeToggle";
import { ACCOUNT_API_KEYS_PATH } from "@/config/constants";
import { useAuthStore } from "@/stores/authStore";

/** Top-level chrome: brand, account menu, and the routed content area. */
export function AppShell() {
  const user = useAuthStore((s) => s.user);
  const signOut = useAuthStore((s) => s.signOut);
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const logout = () => {
    signOut();
    queryClient.clear();
    navigate("/login");
  };

  return (
    <div className="flex h-full flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-surface focus:p-2"
      >
        Skip to content
      </a>
      <header className="flex h-12 shrink-0 items-center gap-3 border-b border-border bg-surface px-4">
        <Link to="/" className="flex items-center gap-2 font-semibold">
          <span
            className="grid size-6 place-items-center rounded-md bg-primary text-xs text-primary-foreground"
            aria-hidden
          >
            R
          </span>
          RAGForge
        </Link>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          <DropdownMenu.Root>
            <DropdownMenu.Trigger
              className="flex items-center gap-2 rounded-md px-2 py-1 text-sm hover:bg-muted"
              aria-label="Account menu"
            >
              <UserCircle2 className="size-5" aria-hidden />
              <span className="hidden sm:inline">{user?.display_name ?? "Account"}</span>
            </DropdownMenu.Trigger>
            <DropdownMenu.Portal>
              <DropdownMenu.Content
                align="end"
                sideOffset={6}
                className="z-50 min-w-48 rounded-md border border-border bg-surface p-1 text-sm shadow-lg"
              >
                {user ? (
                  <DropdownMenu.Label className="px-2 py-1.5 text-xs text-muted-foreground">
                    {user.email}
                  </DropdownMenu.Label>
                ) : null}
                <DropdownMenu.Item
                  onSelect={() => navigate(ACCOUNT_API_KEYS_PATH)}
                  className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 outline-none data-[highlighted]:bg-muted"
                >
                  <KeyRound className="size-4" aria-hidden /> My API keys
                </DropdownMenu.Item>
                <DropdownMenu.Item
                  onSelect={logout}
                  className="flex cursor-pointer items-center gap-2 rounded px-2 py-1.5 outline-none data-[highlighted]:bg-muted"
                >
                  <LogOut className="size-4" aria-hidden /> Sign out
                </DropdownMenu.Item>
              </DropdownMenu.Content>
            </DropdownMenu.Portal>
          </DropdownMenu.Root>
        </div>
      </header>
      <main id="main" className="min-h-0 flex-1 overflow-hidden">
        <Outlet />
      </main>
    </div>
  );
}
