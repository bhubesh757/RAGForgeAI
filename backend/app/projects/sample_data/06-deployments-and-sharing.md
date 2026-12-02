# Deployments, sharing and MCP

A deployment publishes a pinned flow version. It can be paused, resumed or re-pinned to another
version, which is how you roll back.

## API access

Callers use a project API key (`Authorization: Bearer rfk_...`) with the `invoke` scope.
`POST /public/deployments/{slug}/invoke` runs the flow once; `POST /public/deployments/{slug}/chat`
keeps a conversation so follow-up questions work. Keys are hashed, can be revoked, and have a
per-key rate limit.

## Public chat and the website widget

Turn on sharing for a deployment to get a hosted chat page and a one-line script snippet that
adds a chat bubble to any website. Visitors do not need an account. Conversations are stored on
the server so the assistant remembers earlier questions, and owners can read transcripts. Limits
protect your LLM budget: a per-minute rate limit, a daily message cap and a kill switch. Rotating
the link makes the old link stop working immediately. Anyone with the link can chat; the link is
not locked to a domain.

## MCP

RAGForge exposes an MCP server, so Claude Code and other MCP clients can list knowledge bases,
search them and invoke deployments with a project API key that has the `mcp` scope. Flows can also
call external MCP servers through the MCP tool node.
