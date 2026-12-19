# Meko research — ContextCon: Remember Everything

Researched 2026-12-19 from official sources only (docs.mekodata.ai, mekodata.ai, hackerearth.com). No account created, no sign-in, nothing installed. Anything not verified on an official page is marked **UNVERIFIED**.

## What Meko is

- Meko is Yugabyte's "context engine for agentic applications" — a shared, governed data layer giving multiple agents persistent memory, shared knowledge, conversation history, and decision traces, built on YugabyteDB (distributed PostgreSQL). It sits outside any single model/tool, so agents in different clients (Claude Code, Cursor, Codex, custom agents) share one context store.
- Official domain is **mekodata.ai** (docs at docs.mekodata.ai, cloud portal at cloud.mekodata.ai) — not meko.ai.
- Three deployment modes: **Meko Cloud** (hosted, free tier), **open source** local binary (Apache 2.0, github.com/yugabyte/meko, no account needed; Linux x64/arm64 or macOS 14+ Apple Silicon), and **BYOC** (own AWS/EKS; FAQ calls BYOC "on our roadmap for enterprise" while docs mention it — treat BYOC availability as **UNVERIFIED**/enterprise-only).
- Memory extraction uses mem0 under the hood (per official FAQ); Meko adds graph memory, shared knowledge base, conversation persistence, selective sharing, observability.

## Core concepts

- **Datapack** = unit of isolation / project workspace. Holds memory, knowledge base, conversations, decision traces, artifacts. Shared by many users and agents. One MCP URL for all datapacks; select via `datapack_id` argument on each tool call (no per-datapack URLs).
- **Memory**: durable facts/preferences/decisions. Starts **private** to the user; **promoting** a memory moves it into the datapack's shared knowledge layer (one-way, removes private copy) so every member's agents can retrieve it. Alternatively mark "keep as memory" to stay private.
- **Knowledge base**: uploaded documents (PDF, TXT, MD, JSON, CSV, XML, HTML) indexed for hybrid semantic+keyword search; agents can also add knowledge over MCP.
- **Conversations**: saved chat turns; Meko asynchronously extracts durable facts from saved turns into memory automatically.
- **Decision traces / artifacts**: reasoning/token traces; versioned file outputs (content-addressed by SHA-256).
- **Roles** on a datapack: `owner`, `maintainer`, `contributor` (adds memories), `viewer` (read-only). Sharing is by email invite (`datapack_share`) or share link; invite pending until accepted.
- **Agents**: `agent_id` namespaces memories per agent/client, but `memory_search` spans the current user's agent namespaces in the datapack (agent_id is trace attribution, not a filter) — this is the cross-agent sharing mechanism. Omitting `agent_id` on datapack creation uses the account's default agent.
- **context_search**: one call searching personal memory + shared knowledge + past conversations in parallel, returning separate buckets plus a `match_quality` band and `agent_hint` (what's missing).

## API surface (verified)

Meko is **MCP-first**. Memory add/search, conversation capture, and knowledge search exist **only on the MCP server**; the REST API covers datapack management, file upload, artifacts, and memory promotion.

### 1. MCP server (primary)

- URL: `https://mcp.mekodata.ai/mcp` (same for every user/datapack)
- Auth: API key as `Authorization: Bearer mko_tkn_...` plus a `User-Agent` header (rejected if missing). OAuth (URL-only, no key) works for clients with a custom-connector flow; CLI/IDE clients using a localhost callback currently fail OAuth — use API key there.
- 34 documented tools. Key ones:
  - `context_search` — inputs: `query, conversation_id, agent_id, datapack_id, limit, force_source` (`auto|memory|knowledge_base|conversation`)
  - `memory_add` — `text, conversation_id, agent_id, run_id, metadata, messages, datapack_id`. Stored verbatim, **no dedup** (same text twice = stored twice).
  - `memory_search` — `query, agent_id, limit (default 10), datapack_id, run_id`; semantic+keyword+entity ranking, ordered by `score`.
  - `memory_get_all` (paged, page_size ≤100), `memory_get_by_id`, `memory_update`, `memory_delete_by_id`, `memory_delete_all`
  - `memory_promote` — `memory_ids, agent_id, datapack_id`; owner/maintainer only; one-way into shared knowledge.
  - `conversation_create` (`agent_id, session_id` dedup key, `datapack_id, title`), `conversation_add_message` (`conversation_id, input, output, agent_id, reasoning, plan, metadata, seed, datapack_id`; triggers async memory extraction), `conversation_get/list/update/delete`, `track_token_usage`
  - `knowledgebase_search`, `knowledgebase_upload_document` (returns presigned URL; agent POSTs file bytes; 5-min window; exact size/SHA-256), `knowledgebase_document_status`, `knowledgebase_delete_document`
  - `datapack_create/describe/search/list/update/delete`, `datapack_share` (`email, role, datapack_id`), `datapack_share_revoke`
  - `artifact_put` (`filename, content_base64, content_type, datapack_id`), `artifact_get` (by content hash)
  - `selflearning_status/query_log/shortfalls/verify` (search-quality to-dos; owner/maintainer)
- Do **not** send retired tool-level `scope` arguments (breaking change v2.1.0).
- Official MCP client config example (from docs, e.g. Cursor `mcp.json`):

```json
{
  "mcpServers": {
    "meko": {
      "url": "https://mcp.mekodata.ai/mcp",
      "headers": {
        "Authorization": "Bearer <paste-your-api-key>",
        "User-Agent": "meko-mcp-installer/1.0"
      }
    }
  }
}
```

### 2. REST API (Datapack API)

- Base URL: `https://api.mekodata.ai/api/v1`
- OpenAPI 3.1 spec (public, no credential): `https://api.mekodata.ai/openapi.json`
- Auth: same API key, `Authorization: Bearer mko_tkn_...` + mandatory `User-Agent`. Portal-created keys can read and write. Some operations don't accept API keys (Cognito/OIDC token only) — check `BearerAuth`/`PATAuth` and `x-meko-required-scope` in the OpenAPI doc.
- `GET /health` — no key needed (User-Agent required).
- Verified endpoints:
  - `POST /datapacks` (create; `name` required, 3–60 chars, unique per account; optional `description`, `agent_id`)
  - `GET /datapacks?limit=100` (list; pagination via `cursor`, filters `sort`, `q`, `name`, `grant=owner|shared`)
  - `GET /datapacks/{datapack_id}` (details incl. `memory_count`, `collective_memory_count`, `knowledge_count`)
  - `PATCH /datapacks/{datapack_id}` (rename/description, owner only)
  - `PATCH /datapacks/{datapack_id}/conversation-search-opt-out` (`{"opted_out": true}`)
  - `PATCH /datapacks/{datapack_id}/member-invites` (`{"enabled": true}`, owner only)
  - `POST /datapacks/{datapack_id}/share` (invite; mentioned in docs)
  - `DELETE /datapacks/{datapack_id}` (owner only, permanent, 202; does **not** return a creation slot)
  - `POST /datapacks/{datapack_id}/knowledge-bases/upload-url` (presigned upload; `filename`, `size`, `content_hash` SHA-256)
  - `DELETE /datapacks/{datapack_id}/knowledge-bases/documents/{document_id}`
  - `GET /memories?datapack_id=...&scope=learnings` (list private/waiting memories; ids at `data.memories[].id`)
  - `POST /promote-memories` (`{"datapack_id": "...", "memory_ids": ["..."]}`; owner/maintainer)
  - `POST /keep-as-memory` (same body; keep private)
  - `POST /datapacks/{datapack_id}/artifacts` (`filename`, `content_type`, `content_base64`; ≤5 MB)
  - `GET /datapacks/{datapack_id}/artifacts/{content_hash}`
- Errors: `{"data": null, "error": {"code": "...", "message": "..."}}`. Rate limits: 60 req/min per key (burst 10), 10 req/s per IP (burst 20).
- Official example (create datapack):

```sh
curl -sS -X POST "https://api.mekodata.ai/api/v1/datapacks" \
  -H "Authorization: Bearer $MEKO_API_KEY" \
  -H "User-Agent: my-app/1.0" \
  -H "Content-Type: application/json" \
  -d '{"name":"obligations","description":"Loan obligation documents"}'
# 201 -> {"data": {"datapack_id": "...", "agent_id": "...", "name": "obligations"}}
```

```sh
# Promote a private memory into shared knowledge
curl -sS -X POST "https://api.mekodata.ai/api/v1/promote-memories" \
  -H "Authorization: Bearer $MEKO_API_KEY" \
  -H "User-Agent: my-app/1.0" \
  -H "Content-Type: application/json" \
  -d "{\"datapack_id\":\"$DATAPACK_ID\",\"memory_ids\":[\"$MEMORY_ID\"]}"
```

### 3. SDKs

- **No general-purpose Python or JS SDK found in official docs.** Programmatic use = register the MCP server with your framework's MCP client (LangChain/LangGraph/Python etc. via MCP), or call REST directly.
- Only released framework package (per docs llms.txt): **Temporal plugin** — `temporal-meko` on PyPI (Python ≥3.11) and `@yugabytedb/temporal-meko` on npm (Node ≥20.3). Reads key from `MEKO_API_KEY`.
- `@yugabytedb/meko-mcp` (npm) is a client **installer** for Claude Code/Cursor/Codex/etc., not an SDK.
- Local open-source mode: single `meko` binary (server+MCP+REST on `http://127.0.0.1:7777`, REST at `/api/v1`) plus `meko-cli`. **Not installed/tested here.**

## Pricing / free tier (official FAQ + MCP reference)

- **Free**: $0, no credit card. 10 datapacks (lifetime creation count — deleting doesn't free a slot), 100 MB knowledge storage, 5 MB max file, community support.
- **Standard**: $25/month. 50 datapacks, 5 GB knowledge storage, 50 MB max file, email support.
- **Pro**: custom pricing, unlimited datapacks, SSO, RBAC team sharing.
- Free-tier usage quotas are **one-time lifetime allowances** (don't reset): 1,000 conversation turns, 10,000 memory adds, 1,000 memory searches, 1,000 knowledge-base searches, 1,000 context searches, 2,000 searchable conversation turns, 10M Workbench tokens. At limit, tool returns `free_tier_limit_reached` until upgrade. (Extracted memories from saved turns don't count toward memory adds.)
- Artifacts: ≤5 MB each on all plans; Free tier soft-expires artifacts 30 days after last access.

## How monu gets an API key

1. Sign up free at **cloud.mekodata.ai** (no credit card).
2. In the portal: **Settings > API Keys > Generate API key**, name it for the client. Key starts with `mko_tkn_`, shown **once** — copy/download immediately.
3. Use it as `Authorization: Bearer <key>` (+ `User-Agent`) for both MCP (`https://mcp.mekodata.ai/mcp`) and REST (`https://api.mekodata.ai/api/v1`). Docs examples use env var `MEKO_API_KEY`.
4. Create a datapack in the portal or via `POST /datapacks` / `datapack_create`, save `datapack_id`, pass it on tool calls.

## Hackathon-specific (official HackerEarth page)

- ContextCon: Remember Everything, presented by Yugabyte, hosted on HackerEarth. Registration/build from **Nov 7, 2026**; submissions due **Jan 17, 2027, 11:59 PM PT**; judging Jan 18–24, 2027; winners Feb 2027. Free entry, teams 1–4, worldwide, 18+, students welcome.
- "Sign up, form a team of 1–4, **get free Meko access** and start building." FAQ: "the hackathon is free to enter, and you can start on Meko for free." No special credits/promo code mentioned on the official page — free access appears to be the standard free tier. Extra credits via Discord were claimed only by a third-party site (**UNVERIFIED**, not on official pages checked).
- Every project must use Meko as its context layer; any model + any MCP client allowed.
- 8 themes: coding agents/ADLC, agentic support, fraud detection, marketing, financial planning, medical records, auditability, token efficiency.
- Prizes $10,000: grand $4,000, runner-up $2,500, second runner-up $1,500, best shared memory $1,000, people's choice $1,000.
- Judging: Use of Meko 30% (all parts: conversations, memory, learning, knowledge, artifacts, decision tracing; Postgres inside context; sharing/collaboration), impact 25%, technical execution 20%, innovation 15%, presentation 10%.
- Submit: demo video <5 min, public/open-source GitHub repo with setup instructions, optional docs with token/relevance metrics.
- Registration needs: name, email, company, LinkedIn, GitHub.

## Uncertainties / unverified

- No Python/JS SDK verified — plan on MCP client (e.g. Python `mcp` library / LangChain MCP adapter) + REST calls. Exact MCP transport details (streamable HTTP) not confirmed from pages read; verify against live tool list once a key exists.
- Whether hackathon participants get quota boosts/credits beyond free tier: **UNVERIFIED** (official page only says free access/free tier).
- BYOC availability contradictory between FAQ (roadmap) and docs — irrelevant for hackathon; use Meko Cloud.
- Free-tier lifetime quotas (esp. 1,000 context/memory searches) are a real constraint for a demo-heavy build — budget searches, prefer `context_search` (counts separately), and note extracted memories don't count as adds.
- Tool count differs across doc versions (34 documented currently; older release notes say 23-tool default surface) — confirm actual tool list after connecting.
- Pricing page itself (mekodata.ai/pricing) not opened; figures above from official FAQ + MCP reference quotas table.

## Sources

- https://docs.mekodata.ai/ (docs home)
- https://docs.mekodata.ai/concepts/what-is-meko/
- https://docs.mekodata.ai/reference/mcp-server/
- https://docs.mekodata.ai/reference/datapack-api/
- https://docs.mekodata.ai/use-meko/connect/
- https://docs.mekodata.ai/use-meko/connect/connect-programmatically/
- https://docs.mekodata.ai/use-meko/connect/temporal/
- https://docs.mekodata.ai/concepts/memory/
- https://mekodata.ai/faq/
- https://www.hackerearth.com/lp/challenges/contextcon
- https://github.com/yugabyte/meko (open-source repo, referenced by official docs)
