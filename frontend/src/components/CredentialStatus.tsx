import { KeyRound, Server, TriangleAlert, UserRound } from "lucide-react";
import { Link } from "react-router-dom";

import { ACCOUNT_API_KEYS_PATH } from "@/config/constants";
import { builtinLabel, isPersonalKeyRef } from "@/lib/credentials";
import type { ProjectLlmProvider } from "@/types/api";

/** Which key will be used: an explicit choice, else the provider's automatic `credential_source`. */
export function CredentialStatus({
  provider,
  explicitCredential,
}: {
  provider: ProjectLlmProvider;
  /** Personal key ID or secret name chosen explicitly, if any. */
  explicitCredential?: string;
}) {
  let content;
  if (explicitCredential && isPersonalKeyRef(explicitCredential)) {
    const key = provider.personal_keys?.find((k) => k.id === explicitCredential);
    content = (
      <>
        <UserRound className="size-3.5 text-success" aria-hidden />
        {key ? `Using your key “${key.label}”` : "Selected personal key is unavailable"}
      </>
    );
  } else if (explicitCredential) {
    content = (
      <>
        <KeyRound className="size-3.5 text-success" aria-hidden />
        Using project secret <code className="font-mono">{explicitCredential}</code>
      </>
    );
  } else if (provider.credential_source === "personal_key") {
    const key = provider.personal_keys?.find((k) => k.is_default);
    content = (
      <>
        <UserRound className="size-3.5 text-success" aria-hidden /> Key: your default key
        {key ? ` “${key.label}”` : ""}
      </>
    );
  } else if (provider.credential_source === "project_secret") {
    content = (
      <>
        <KeyRound className="size-3.5 text-success" aria-hidden /> Key: project secret
      </>
    );
  } else if (provider.credential_source === "server") {
    content = (
      <>
        <Server className="size-3.5 text-success" aria-hidden />
        Key: {provider.builtin ? builtinLabel(provider) : "server key"}
      </>
    );
  } else if (provider.configured || provider.local_demo) {
    content = <>No key needed{provider.local_demo ? " (local demo)" : ""}</>;
  } else {
    content = (
      <>
        <TriangleAlert className="size-3.5 text-warning" aria-hidden /> Not configured.{" "}
        <Link className="text-primary hover:underline" to={ACCOUNT_API_KEYS_PATH}>
          Add your API key
        </Link>
      </>
    );
  }
  return (
    <p
      data-testid="credential-status"
      className="flex flex-wrap items-center gap-1 text-xs text-muted-foreground"
    >
      {content}
    </p>
  );
}
