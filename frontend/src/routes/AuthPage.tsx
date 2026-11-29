import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { ThemeToggle } from "@/components/ThemeToggle";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { authApi } from "@/services/authApi";
import { errorMessage } from "@/services/http";
import { useAuthStore } from "@/stores/authStore";

/** Matches backend `min_password_length`. */
const MIN_PASSWORD_LENGTH = 8;

/** Sign-in and registration form (mode chosen by route). */
export function AuthPage({ mode }: { mode: "login" | "register" }) {
  const token = useAuthStore((s) => s.token);
  const signIn = useAuthStore((s) => s.signIn);
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      mode === "login"
        ? authApi.login({ email, password })
        : authApi.register({ email, password, display_name: displayName }),
    onSuccess: (result) => {
      signIn(result.access_token, result.user);
      navigate(from, { replace: true });
    },
  });

  if (token) return <Navigate to={from} replace />;

  const isRegister = mode === "register";
  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <main className="relative flex min-h-full items-center justify-center p-4">
      <ThemeToggle className="absolute top-3 right-3" />
      <Card className="w-full max-w-sm p-6">
        <div className="mb-6 flex flex-col gap-1">
          <span className="text-sm font-semibold text-primary">RAGForge</span>
          <h1 className="text-xl font-semibold">
            {isRegister ? "Create your account" : "Sign in"}
          </h1>
          <p className="text-sm text-muted-foreground">
            {isRegister
              ? "A personal workspace is created for you."
              : "Build, run and inspect RAG workflows."}
          </p>
        </div>
        <form onSubmit={submit} className="flex flex-col gap-4">
          {isRegister ? (
            <Field id="display_name" label="Name">
              <Input
                id="display_name"
                autoComplete="name"
                required
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </Field>
          ) : null}
          <Field id="email" label="Email">
            <Input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Field
            id="password"
            label="Password"
            hint={isRegister ? `At least ${MIN_PASSWORD_LENGTH} characters.` : undefined}
          >
            <Input
              id="password"
              type="password"
              aria-describedby={isRegister ? "password-desc" : undefined}
              autoComplete={isRegister ? "new-password" : "current-password"}
              required
              minLength={isRegister ? MIN_PASSWORD_LENGTH : undefined}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
          {mutation.error ? (
            <p role="alert" className="text-sm text-danger">
              {errorMessage(mutation.error)}
            </p>
          ) : null}
          <Button type="submit" disabled={mutation.isPending}>
            {mutation.isPending ? "Please wait…" : isRegister ? "Create account" : "Sign in"}
          </Button>
        </form>
        <p className="mt-4 text-center text-sm text-muted-foreground">
          {isRegister ? "Already have an account? " : "New to RAGForge? "}
          <Link
            className="font-medium text-primary hover:underline"
            to={isRegister ? "/login" : "/register"}
            state={location.state}
          >
            {isRegister ? "Sign in" : "Create an account"}
          </Link>
        </p>
      </Card>
    </main>
  );
}
