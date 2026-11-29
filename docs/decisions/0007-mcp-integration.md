# ADR 0007 — MCP as both server and client

Status: accepted (2026-11-29), v0.2

Context: RAGForge flows and knowledge bases should be usable from tools such as Claude Code and Claude
Desktop, and flows should be able to call tools hosted by other MCP servers. The Model Context Protocol
(JSON-RPC 2.0 over HTTP) is the common denominator.

Decision:
- **Server.** RAGForge exposes `POST /api/v1/mcp` (streamable HTTP, JSON responses; no SSE stream, so
  `GET` returns 405). It implements `initialize`, `notifications/initialized`, `ping`, `tools/list` and
  `tools/call`. Authentication is `Authorization: Bearer rfk_...` with the `mcp` scope; the project is the
  key's project. Tools: `list_knowledge_bases`, `search_knowledge_base`, `ask`, `list_deployments`,
  `invoke_deployment`. The connection snippet (`GET /projects/{id}/mcp/connection`) prints the
  `claude mcp add --transport http` command.
- **Client.** Projects register external MCP servers (`/projects/{id}/mcp-servers`). A flow can use a
  `tools.mcp_tool` node, and the `orchestration.agent` node can offer a server's tools to the model
  (tool names are prefixed `mcp_<server-slug>_<tool>`, truncated to 64 characters). Credentials for a
  server are a project secret name, never a value.
- **Outbound SSRF guard.** Only `http`/`https` targets are accepted. Loopback, private, link-local and
  metadata addresses are rejected unless `RAGFORGE_MCP_ALLOW_PRIVATE_NETWORKS` is true (default true in
  development and test, false in production). See docs/security.md.
- Both directions reuse the same project tenancy checks as the REST API; invisible resources return 404.

Consequences:
- API keys are the only credential for the server; they are shown once and stored hashed (see security.md).
- Tool calls from a model are untrusted input. The agent node caps steps (`max_steps`) and records every
  tool call in the run trace.
- Only the subset of MCP needed by Claude Code and Claude Desktop is implemented. Resources, prompts,
  sampling and SSE responses are out of scope for v0.2.
