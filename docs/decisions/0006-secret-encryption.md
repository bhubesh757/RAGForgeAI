# ADR 0006 — Project secrets encrypted at rest

Status: accepted (2026-11-29), v0.2

Context: users need to bring their own provider keys (for example a Gemini key) from the UI, and flows
reference them by name. Provider keys were previously only read from the process environment, and
`secret_config_fields` redaction only protects traces, not storage.

Decision:
- Secrets are per project (`project_secrets`), named `^[A-Z][A-Z0-9_]{0,63}$`, and encrypted with
  AES-256-GCM (`cryptography`). The associated data is `"{project_id}:{name}"`, so a ciphertext cannot be
  moved to another project or another name without failing authentication.
- The data key is `RAGFORGE_SECRETS_ENCRYPTION_KEY` (urlsafe base64 of 32 random bytes) when set. When it is
  not set, the key is derived with HKDF-SHA256 from the JWT secret (`info=ragforge-secrets-v1`). The fallback
  keeps local development working but couples secret decryption to the JWT secret.
- Values are write-only. No endpoint returns a value; `SecretOut` carries only a masked `preview` (last four
  characters, only for values of at least 12 characters). Node configs reference a secret by its **name**
  (`credential` field); the flow validator rejects raw values in config.
- Each row stores `key_version` (currently 1) so a future rotation can tell which key produced a ciphertext.
- Provider code resolves credentials per project (`app/secrets/credentials.py`): an explicit `credential`
  name, else the conventional secret for the provider (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`,
  `OPENAI_API_KEY`), else the server-side environment key.

Consequences and caveats:
- **Rotation is not automated.** Changing `RAGFORGE_SECRETS_ENCRYPTION_KEY` (or the JWT secret when no
  explicit key is set) makes existing secrets undecryptable. There is no re-encryption job yet; rotating
  requires re-entering the secrets. Set the key explicitly in production before storing real keys.
- Production refuses to start with the built-in development JWT secret and no explicit encryption key.
- A compromised server process can decrypt everything it can read; this is encryption at rest against
  database leaks, not a hardware security boundary.
