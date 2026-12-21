# AttackerTrail on Meko — datapack design, governance, and live-run guide

Honest status first: **live-verified 21 Dec 2026** on Meko Cloud
(YugabyteDB-backed, all checks PASS, `docs/meko-cloud-evidence.json`)
and on local open-source Meko (SQLite, `docs/meko-live-evidence.json`).
Everything below describes the implemented client
(`attackertrail/context_store.py`), also mock-tested in
`tests/test_meko.py`, plus official Meko behaviour in `RESEARCH-meko.md`. Demo mode
(`LocalContextStore`) mirrors the same model in memory and needs no key;
canonical demo scores are unchanged by the Meko-path work
(A 80.3, B 81.4 with 6/6 trail match, B baseline 45.1, C 13.8, D 50.9).

## One datapack, seven object types

All AttackerTrail context lives in one Meko datapack (default name
`attackertrail`, reused or created on startup when `MEKO_DATAPACK_ID` is
unset). Synthetic data only — no real customer information ever enters it.

| Object | Writer | Readers | Promotion | Idempotency | Retention |
|---|---|---|---|---|---|
| **Agent finding** (private memory: one agent's scored slice + evidence) | Signal Scout / Identity Analyst / Transaction Analyst / Case Historian / Risk Arbiter (`memory_add`, `agent_id` = agent) | The writing agent's namespace; cited via shared search only if metadata scope round-trips — findings are *not* the sharing mechanism | Never promoted | None on Meko (`memory_add` has no dedup: same text twice = stored twice). A retried run writes duplicate findings; harmless, they carry `case_id`/`scenario_id` metadata | Private working notes. Proposed TTL 30 days, then delete (`memory_delete_by_id`); not yet automated |
| **Attacker trail** (fingerprint token block in memory text + metadata) | Risk Arbiter, private first, on block/escalate when no trail for that fingerprint hash exists | Every agent on every future case, via `context_search` (primary) and `memory_search` fallback | **Promoted** (`memory_promote`) immediately, status `suspected` (confidence 0.70). Human Block verdict appends a new promoted `confirmed` status memory (1.00); Allow appends `disputed` (memories are immutable — status is latest-wins per fingerprint hash, resolved from the text block) | One trail per fingerprint hash: in-process registry + a `context_search` dedup check before promoting, so a fresh process against an existing datapack recognises and does not re-promote. Status updates are append-only and sequence-numbered; re-applying the same verdict writes nothing | The core asset. `suspected`: review within 30 days or it should expire. `confirmed`: keep while the tooling pattern is live, proposed 180 days, then re-validate. `disputed`: keep as a do-not-convict record, proposed 180 days. TTL enforcement is a policy today, not code |
| **Benign clearance** (known device + biometric pass + own-name payee) | Risk Arbiter on allow, private first | Case Historian + agents 1–3 (score adjustment), so the customer is not re-flagged | **Promoted** immediately | One clearance per clearance hash (device-based); deduped in-process and by recalled clearance memory before re-promoting | Proposed 90 days — devices and behaviour drift; after that the pattern must re-earn clearance |
| **Analyst feedback** (verdict + learning-weight changes) | Human analyst (`record_feedback`, `agent_id=human-analyst`) | All agents (shared layer); learning weights themselves are applied in-process per store instance | **Promoted**: written with `scope="shared"`, which now means add **and** `memory_promote` — a metadata tag alone would leave it private and invisible. Weights are applied only after the shared write succeeds, so a failed write can be retried without double-learning | One verdict per case run (engine-enforced lock); a failed Meko write leaves the verdict unrecorded and retryable, at the cost of a possible duplicate private memory if promotion was the failing step | Audit record of human decisions: proposed 1 year |
| **Playbook** (ATO knowledge documents) | Engine seeding (`seed_knowledge`, once per process) via `knowledgebase_upload_document` presigned upload → POST exact bytes → poll `knowledgebase_document_status` | Case Historian via `knowledgebase_search` / `context_search` knowledge bucket | N/A — knowledge-base documents are datapack-shared by construction. **Artifacts are not searched**, so playbooks are never stored as artifacts alone (that was a real bug, now fixed) | Content-hash addressed upload; identical document is not re-uploaded within a process (in-process cache). Across processes the same playbook may be uploaded again — server-side dedup by `content_hash` is unverified, duplicates are harmless for search but waste the 100 MB free-tier knowledge storage | Versioned policy: keep current version indefinitely; delete superseded documents (`knowledgebase_delete_document`) when a playbook changes |
| **Conversation** (decision trace: investigation input, arbiter output, reasoning = prior findings; verdict turns appended) | Engine per case run (`conversation_create` + `conversation_add_message`, `agent_id` per speaker) | Humans/auditors replaying a decision; `context_search` conversation bucket (trail-bearing hits only are cited). Meko also asynchronously extracts durable facts from saved turns into memory — that extraction is Meko's, not ours, and extracted memories do not count toward memory-add quota | N/A — conversations live in the datapack; no promotion step | `session_id` is a fresh random id per run, so each run is its own conversation (no accidental merge). A failed create is fail-closed (no invented id) and the engine records the trace locally instead | Decision-trace audit trail: proposed 90 days hot, then export artifact is the archive |
| **Artifact** (exported case file, Markdown/JSON) | Engine export (`artifact_put`, base64) | Whoever holds the content hash (`artifact_get`); judges via the exported file | N/A — versioned, content-addressed by SHA-256 | Fully idempotent: same bytes = same SHA-256 address. If the server omits the hash, the client reports the computed digest labelled `id_source="computed-sha256"` (verifiable, not invented) | **Free tier soft-expires artifacts 30 days after last access.** Treat artifacts as a cache, not an archive: re-`put` on export, and keep the canonical copy in the repo/submission. ≤5 MB per artifact on all plans |

## Governance — what is real today, and what is convention

Be precise about this in front of judges; overstating it would be worse
than the limitation.

- **One owner API key runs everything today.** All five agents, the human
  analyst path, seeding, and exports authenticate as the same datapack
  owner. `agent_id` namespaces memories and attributes authorship, and
  `memory_search` spans the current user's agent namespaces — that is the
  cross-agent sharing mechanism — but `agent_id` is **attribution, not an
  access-control boundary**. Any code holding the key can read or promote
  anything in the datapack.
- **"Private" is a metadata convention plus the promotion boundary.**
  A finding is private in the sense that it is never promoted into the
  shared knowledge layer and carries `scope="private"` metadata; the
  client scope-filters search results and never leaks known-private hits
  through an unfiltered fallback. But the metadata `scope` records
  *write intent*: a trail written private then promoted still carries
  `scope="private"` metadata, which is exactly why the Historian's recall
  goes through `context_search` without scope filtering (filtering would
  discard the promoted trail). Promotion — not the tag — is the real
  sharing boundary, and it is one-way (the private copy is removed).
- **Promotion is the governed act, enforced in code (21 Dec win round).**
  `attackertrail/governance.py` enforces the role matrix below in both
  stores before any write/promotion: contributor agents cannot write
  shared memory or promote (GovernanceError), only the Risk Arbiter
  (maintainer) promotes suspected trails/clearances, only the human
  analyst (owner) records verdicts/feedback and confirm/dispute status,
  viewers cannot write. Tests: `tests/test_governance.py`; demo:
  `python3 judge_check.py`. Honest limit remains: this is
  application-level enforcement mirroring Meko roles — Meko calls still
  run under one owner API key, so it is not yet Meko multi-member
  access control.
- **Fail-closed identity.** If `memory_add` / `conversation_create` /
  datapack creation returns no parseable id, the client raises
  `MekoError` instead of inventing one — a guessed id would make
  promotion silently target nothing while the UI claimed sharing worked.
- **Resilience without quota burn.** 429/5xx are retried at most twice
  with backoff (honouring `Retry-After`); `free_tier_limit_reached` is
  never retried (free-tier quotas are one-time lifetime allowances:
  1,000 context searches, 1,000 memory searches, 10,000 memory adds,
  1,000 conversation turns, …). Session loss (HTTP 404) triggers one
  re-initialize and one replay. Response ids are verified when present.
  Searches fetch wide (`limit=20`), dedupe and scope-filter locally, then
  cut to the requested limit, so private findings cannot crowd a
  promoted trail out of a narrow result window.

### Role matrix (target state vs today)

Meko datapack roles: `owner`, `maintainer`, `contributor` (adds
memories), `viewer` (read-only). Sharing is by email invite
(`datapack_share`) or share link.

| Actor | Needed rights | Target role | Today |
|---|---|---|---|
| Human analyst / operator | Promote feedback + status, manage datapack, delete/expire | owner | owner key |
| Risk Arbiter service | Add findings, promote trails/clearances | maintainer (promotion is owner/maintainer only) | same owner key |
| Signal / Identity / Transaction / Historian agents | Add private findings, search shared memory + knowledge | contributor | same owner key |
| Judges / auditors | Read trails, conversations, artifacts | viewer (invite or share link) | exported case files + demo mode |
| Playbook seeding | Knowledge upload | maintainer | same owner key |

Splitting into per-actor keys/invites is the production step; it needs
multiple Meko accounts or member invites and is deliberately not faked
here. Until then, the honest claim is: *one governed datapack, promotion
as the sharing boundary, agent attribution on every object*.

## YugabyteDB / Postgres mapping

Meko Cloud is built on YugabyteDB (distributed PostgreSQL). We never talk
SQL to it — MCP/REST only — but the object model maps cleanly onto
relational tables, which is the point of "Postgres inside the context":

| Meko concept | Relational equivalent |
|---|---|
| Datapack | Tenant / schema: one isolation boundary per product (`attackertrail`), row-level scoping by `datapack_id` on every table |
| Memory (private) | `memories(id, datapack_id, agent_id, author, text, metadata jsonb, embedding, created_at)` — private rows visible to the owner's namespaces |
| Promoted memory / shared knowledge | Same row moved (one-way) into the shared layer: `knowledge(id, datapack_id, text, embedding, source_memory_id)` readable by all datapack members |
| Knowledge document + chunks | `documents(id, datapack_id, filename, content_hash, status)` + `chunks(document_id, text, embedding)` with hybrid semantic + keyword (FTS) indexes |
| Conversation + messages | `conversations(id, datapack_id, agent_id, session_id unique)` + `messages(conversation_id, input, output, reasoning, metadata)`; async extraction jobs derive memory rows from turns |
| Artifact | `artifacts(content_hash primary key, datapack_id, filename, content_type, size, last_accessed_at)` + object storage for bytes; 30-day free-tier expiry is a `last_accessed_at` sweep |
| Decision trace | Conversation reasoning turns + our trace events; an append-only `traces(case_id, seq, kind, actor, summary)` shape |
| Learning weights | Derived state: replayable from promoted feedback memories; cached in-process today, a `weights(signal_key, weight, updated_by)` table in a multi-process deployment |
| Roles / sharing | `datapack_members(datapack_id, user, role)` with owner/maintainer/contributor/viewer checks on promote/share/delete |

Fingerprint recall deliberately does **not** depend on embeddings alone:
the trail's fingerprint token block is embedded in the memory text and
parsed back deterministically (hash-checked), so recall survives metadata
loss and the match is exact field-by-field, not a similarity guess.
Semantic search finds the candidate; the token block proves it.

## Local open-source Meko vs Meko Cloud

| | Meko Cloud | Local open-source |
|---|---|---|
| Endpoint | `https://mcp.mekodata.ai/mcp`, REST `https://api.mekodata.ai/api/v1` | `http://127.0.0.1:7777/mcp`, REST `http://127.0.0.1:7777/api/v1` (single binary, server+MCP+REST) |
| Config | `MEKO_API_KEY` (+ optional `MEKO_DATAPACK_ID`) | `MEKO_MCP_URL` + `MEKO_REST_BASE` overrides; localhost may run without a key, and setting `MEKO_MCP_URL` alone selects Meko mode |
| Storage | **YugabyteDB** (distributed PostgreSQL) | **SQLite** — the local build is *not* YugabyteDB, and `status()` labels it `local-oss (SQLite-backed, not YugabyteDB)` so nobody claims otherwise |
| Account / cost | Free tier, no card; lifetime quotas (see above); 10 datapack creations lifetime, deleting does not return a slot; artifacts soft-expire 30 days after last access | No account; your disk, your retention; no free-tier quotas |
| Use it for | The judged integration: shared memory across processes/machines, real promotion governance | Offline development, CI-style contract tests against a real server, quota-free rehearsal of the live check |

Demo mode is a third thing, distinct from both: an in-memory mirror of
the datapack model with TF keyword relevance, for judges with no account.
It is labelled demo/synthetic everywhere and never presented as Meko.

## TTL / retention policy (proposed, not yet automated)

| Object | Policy | Enforcement today |
|---|---|---|
| Private findings | Delete after 30 days | Manual / future sweep via `memory_get_all` + `memory_delete_by_id` |
| Suspected trail | Human review within 30 days; expire if unconfirmed | Verdict flow exists; expiry sweep not built |
| Confirmed trail / disputed record | Re-validate at 180 days | Not built |
| Benign clearance | Expire at 90 days, must re-earn | Not built |
| Feedback | Keep 1 year (audit) | Not built |
| Conversations / traces | 90 days hot; export artifact is the archive | Export exists |
| Playbooks | Current version indefinitely; delete superseded docs | Manual |
| Artifacts | Assume gone 30 days after last access (free tier); re-put on export | Client re-puts on every export |

## Exact live-run steps (secure entry, no key in chat/code)

1. Sign up free at **cloud.mekodata.ai** (no credit card).
2. Portal → **Settings → API Keys → Generate API key**. It is shown once;
   store it in the secure vault / password manager, not in a file in this
   repo, not in chat.
3. Inject it into the environment only for the run (secure entry):
   `MEKO_API_KEY=... python3 meko_live_check.py`
   (`MEKO_DATAPACK_ID` optional — an `attackertrail` datapack is reused
   or created. For a pristine run, create a fresh datapack in the portal
   and pin its id; remember free-tier datapack creations are lifetime
   counted.) The script never prints the key and redacts it from errors
   and evidence.
4. Expected: Case A runs in a subprocess (restart persistence), then a
   fresh Engine+store runs Case B shared (6/6, `source_case=case-a`,
   `parse_source=text`, decision block), Case B baseline (lower, 0/6),
   Case C negative control (allow), a knowledge search returning a
   playbook, and an artifact round-trip (or an honest "unsupported").
   Exit 0 only if every check passes; evidence lands in
   `docs/meko-live-evidence.json` — written **only** on a real run.
5. Then run the app against the same datapack:
   `MEKO_API_KEY=... python3 app.py` and confirm status shows
   `meko-cloud (YugabyteDB-backed)`.
6. Quota budget: one live check is roughly 4 case runs ≈ 20–25 searches
   and ~25 memory adds plus 8 playbook uploads (4 per process) — small
   against free-tier lifetime quotas, but do not loop it. Re-running
   against a datapack where an Allow verdict disputed the trail will
   correctly FAIL the block check; use a fresh datapack for a clean run.
7. Local rehearsal first if desired: run the open-source binary, set
   `MEKO_MCP_URL=http://127.0.0.1:7777/mcp` and
   `MEKO_REST_BASE=http://127.0.0.1:7777/api/v1`, same command. Label any
   evidence from that run as local/SQLite, not Cloud/YugabyteDB.

## Uncertainties to confirm on the first live run

These are implemented defensively (multiple response spellings accepted,
clear `MekoError` instead of silent success) but only a real key settles
them:

- **Knowledge upload contract**: tool names
  (`knowledgebase_upload_document`, `knowledgebase_document_status`) and
  the presigned flow are documented; the exact argument set
  (`filename`, `size`, `content_hash`, `content_head_base64` = first
  3072 bytes), response field names (`upload_url`/`document_id`
  spellings), POST-vs-PUT, and status strings (`ready`/`processing`/…)
  are not yet live-verified. A still-indexing document is reported
  `pending`, an unpollable one `uploaded-unverified` — never "ready".
- **Artifact get**: `artifact_get` by content hash is documented; the
  exact argument name (`content_hash`) is assumed. The live check
  reports the round-trip as unsupported rather than failing the run if
  the server does not echo the marker/hash.
- **Metadata round-trip**: whether `memory_add` metadata (scope, tags,
  fingerprint) survives promotion and search. Recall does not depend on
  it (text token block), but scope filtering behaviour changes if it is
  stripped — the client handles both.
- **Result shapes**: `structuredContent` vs text content, bucket
  sub-shapes, and id field names are all parsed defensively; the first
  live run's evidence file will show which shapes actually occur.
- **Local OSS auth/storage**: localhost-without-key and the SQLite
  backing are per the audit/docs; the binary has not been run here.
- **Promotion permissions**: `memory_promote` is owner/maintainer only;
  with the single owner key this should pass, but a contributor-key
  deployment would need the Arbiter/feedback paths on a maintainer key.
