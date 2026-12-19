# ContextCon — Requirements Checklist (verified 19 Dec 2026, official HackerEarth page)

Source: https://www.hackerearth.com/lp/challenges/contextcon (see RESEARCH-rules.md)
Full per-theme brief text is behind interactive modals — NOT yet retrieved; needs live-browser click-through before submission. Submission form fields login-walled — unknown.

## Hard requirements
- [ ] Use Meko as the context layer (verbatim: "Every project must use Meko as its context layer. You can pair it with any model and any MCP client.")
- [ ] Pick ONE of 8 themes. Chosen: **03 Agentic fraud detection — "Remember the Attacker"** (share signals · connect the dots · remember past attacks · explain every decision). Rationale: account-takeover trail is inherently multi-agent + memory + audit; lets us also showcase decision tracing (Best shared memory prize) and token metrics without changing theme.
- [ ] Solo OK (teams 1–4), 18+, free, virtual. Monu registered solo.
- [ ] Submit by **17 Jan 2027 11:59 PM PT** (18 Jan 1:29 PM IST). DO NOT submit without monu approval.
- [ ] Deliverable 1: recorded demo video link, under 5 minutes.
- [ ] Deliverable 2: GitHub repository, public/open-source, with setup instructions.
- [ ] Deliverable 3: documentation (labeled optional; treat as required) — architecture, how Meko is used, token/relevance metrics measured.

## Judging (design targets)
- Use of Meko 30%: use ALL context parts — conversations, memory, learning, knowledge, artifacts, decision tracing; Postgres inside the context; sharing/collaboration improving context.
- Impact & usefulness 25%: real problem, real users (account-takeover fraud teams).
- Technical execution 20%: working demo, code quality, architecture.
- Innovation 15%: fresh take on multi-agent memory.
- Presentation 10%: clear demo video + documentation.
- Prizes: Grand $4,000 / 2nd $2,500 / 3rd $1,500 / Best use of shared memory $1,000 / People's choice $1,000.

## Verification passes (record in VERIFICATION.md)
- Pass 1: feature-by-feature vs this checklist + theme bullets.
- Pass 2: independent re-check (fresh agent) vs checklist, run app + tests, no invented metrics.

## Line-by-line match (monu instruction 19 Dec: full focus, match full description)
To be completed with evidence in VERIFICATION.md + README compliance table:
Theme 03 bullets: share signals / connect the dots / remember past attacks / explain every decision.
Meko 30%: conversations / memory / learning / knowledge / artifacts / decision tracing / Postgres inside context (via Meko/YugabyteDB datapack) / sharing & collaboration.
Impact 25% / Technical 20% / Innovation 15% / Presentation 10% (video <5min + docs).
Deliverables: demo video link, public GitHub repo w/ setup, documentation w/ Meko usage + measured metrics.
