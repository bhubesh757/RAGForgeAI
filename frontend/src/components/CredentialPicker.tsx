import { Link } from "react-router-dom";

import { CredentialStatus } from "@/components/CredentialStatus";
import { Select } from "@/components/ui/input";
import { ACCOUNT_API_KEYS_PATH } from "@/config/constants";
import { builtinLabel } from "@/lib/credentials";
import type { LlmProvider, ProjectLlmProvider, Secret } from "@/types/api";

interface CredentialPickerProps {
  id: string;
  describedBy?: string;
  invalid?: boolean;
  /** Selected provider (project-aware entries carry built-in/personal key info). */
  provider: LlmProvider | ProjectLlmProvider | undefined;
  /** "" = automatic; a UUID = personal key; an UPPER_CASE name = project secret. */
  value: string;
  secrets: Secret[];
  onChange: (value: string) => void;
}

function isProjectProvider(p: LlmProvider | ProjectLlmProvider): p is ProjectLlmProvider {
  return "credential_source" in p;
}

/** Automatic option label: what automatic resolution will pick for this provider. */
function automaticLabel(provider: ProjectLlmProvider | undefined): string {
  if (!provider) return "Automatic";
  const defaultKey = provider.personal_keys?.find((k) => k.is_default);
  if (defaultKey) return `Automatic (your default key “${defaultKey.label}”)`;
  if (provider.builtin) return builtinLabel(provider);
  return "Automatic";
}

/**
 * Key picker for LLM configs: built-in/automatic, the user's personal keys for the provider,
 * then project secrets; with an "Add a key…" link and the resolved source.
 */
export function CredentialPicker({
  id,
  describedBy,
  invalid,
  provider,
  value,
  secrets,
  onChange,
}: CredentialPickerProps) {
  const projectProvider = provider && isProjectProvider(provider) ? provider : undefined;
  const personalKeys = projectProvider?.personal_keys ?? [];
  const known =
    value === "" ||
    personalKeys.some((k) => k.id === value) ||
    secrets.some((s) => s.name === value);

  return (
    <div className="flex flex-col gap-1.5">
      <Select
        id={id}
        aria-describedby={describedBy}
        aria-invalid={invalid || undefined}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">{automaticLabel(projectProvider)}</option>
        {personalKeys.length > 0 ? (
          <optgroup label="My API keys">
            {personalKeys.map((k) => (
              <option key={k.id} value={k.id}>
                {k.label}
                {k.preview ? ` (${k.preview})` : ""}
                {k.is_default ? " — default" : ""}
              </option>
            ))}
          </optgroup>
        ) : null}
        {secrets.length > 0 ? (
          <optgroup label="Project secrets">
            {secrets.map((s) => (
              <option key={s.id} value={s.name}>
                {s.name}
              </option>
            ))}
          </optgroup>
        ) : null}
        {known ? null : <option value={value}>{value} (unavailable)</option>}
      </Select>
      <div className="flex flex-wrap items-center justify-between gap-2">
        {projectProvider ? (
          <CredentialStatus provider={projectProvider} explicitCredential={value} />
        ) : (
          <span className="text-xs text-muted-foreground">
            {provider ? "" : "Select a provider to choose one of your keys."}
          </span>
        )}
        <Link className="text-xs text-primary hover:underline" to={ACCOUNT_API_KEYS_PATH}>
          Add a key…
        </Link>
      </div>
    </div>
  );
}
