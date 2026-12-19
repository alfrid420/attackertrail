# Design — AttackerTrail (ContextCon theme 03: Agentic fraud detection, "Remember the Attacker")

## One-liner
A team of fraud-investigation agents that share one governed memory (Meko datapack): when an attacker returns weeks later against a different victim, the agents recognize the trail from shared memory and stop the takeover before money moves — with a full, replayable audit of who knew what, when.

## Why this wins (mapped to judging)
- Use of Meko 30%: uses every context part — memory (agent signals, private→promoted shared), knowledge (fraud playbook docs), conversations (analyst Q&A turns saved), artifacts (exported case file), decision tracing (every verdict step), learning (analyst feedback reweights signals), sharing/collaboration (5 agents + human on one datapack).
- Impact 25%: account takeover is a real, costly fraud problem; cross-case attacker memory is the gap siloed tools miss.
- Technical 20%: working zero-dependency app, tests, clean layered architecture, real Meko MCP+REST client.
- Innovation 15%: memory provenance graph, contradiction detection between agents, cross-case attacker fingerprint recall, measured token savings vs no-shared-memory baseline.
- Presentation 10%: <2-min demo path, seeded scenarios, docs + metrics.

## Agents
1. Signal Scout — device/IP/velocity signals.
2. Identity Analyst — credential, SIM, recovery-channel changes.
3. Transaction Analyst — payee, amount, drain pattern.
4. Case Historian — searches shared memory for prior attacker fingerprints (the memory moment).
5. Risk Arbiter — weighs evidence, flags contradictions, proposes verdict; human approves/blocks.

## Demo story (seeded, synthetic)
- Case A (Day 0): ATO attempt on victim A; agents investigate, learn attacker fingerprint, promote to shared memory. Money blocked by human verdict.
- Case B (Day 23): new victim, new IP — but device/behavior fingerprint matches Case A memory (suspected trail until human Block confirms; Allow disputes; hash-deduplicated). Historian recalls it via context_search, parsing the fingerprint from memory text. Baseline mode (no shared-memory reads; Meko baseline skips searches entirely) misses the link. Case C benign lookalike clears; Case D partial trail (3/6) escalates. Token/context cost measured three ways (full-file vs siloed-slice vs shared) from actual payloads, run-order stated.

## Architecture (zero-dependency Python 3.10+ stdlib only)
- `app.py` — entrypoint, stdlib http.server, serves UI + JSON API.
- `attackertrail/context_store.py` — ContextStore interface; LocalContextStore (demo mode: memory add/search w/ keyword scoring, knowledge, conversations, artifacts, traces, promote, learning weights; sqlite3 or in-memory+JSON) and MekoContextStore (real: MCP JSON-RPC streamable-HTTP to https://mcp.mekodata.ai/mcp tools context_search/memory_add/memory_promote/conversation_*/artifact_put/knowledgebase_search; REST https://api.mekodata.ai/api/v1 for datapacks/artifacts/promote; env MEKO_API_KEY, MEKO_DATAPACK_ID, User-Agent header; graceful fallback + clear status if key absent).
- `attackertrail/agents.py` — 5 agents, deterministic scoring analyzers (no LLM key needed; optional LLM hook documented, not required).
- `attackertrail/engine.py` — investigation orchestration, contradiction detection, provenance graph, decision trace, token/context measurement (baseline vs shared-memory, from actual payload sizes, labeled estimate chars/4).
- `attackertrail/scenarios.py` — seeded synthetic cases A/B/C/D, fraud playbook knowledge docs; fingerprint.py text-embedded trail tokens.
- `static/` — polished single-page UI (vanilla JS/CSS): run case, agent cards, timeline replay, provenance graph (SVG), contradictions, metrics, human verdict, export case artifact.
- `tests/` — unittest: store, agents/scoring, contradiction, engine end-to-end, token metric, HTTP API, Meko client payloads via mock transport.
- README.md (setup, demo script, Meko setup), docs/SUBMISSION.md (draft submission text), docs/DEMO-SCRIPT.md (<5 min), VERIFICATION.md.

## Honesty rules
- Synthetic data labeled synthetic. Metrics only from actual runs. Demo mode clearly labeled; Meko mode status shown in UI. No claim of live Meko test until monu provides key via secure flow.
