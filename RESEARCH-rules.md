# ContextCon: Remember Everything — Official Rules Research

Researched: 2026-12-19 (IST). Official sources only (HackerEarth). No sign-in/registration/submission performed.

## Sources
- https://www.hackerearth.com/lp/challenges/contextcon (landing page; crawled 2026-12-19 13:24 UTC)
- https://www.hackerearth.com/challenges/hackathon/contextcon-remember-everything/ (same content)
- Dashboard https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/dashboard/3084b9b/team/ — fetched text only: "Please login to view this page" (not signed in, per instructions)

## Overview (verbatim)
- "One agent's learning becomes every agent's advantage."
- "Meko gives your agents one universal, governed context. It connects through a single MCP endpoint to the tools you already use, scores every retrieval for relevance, explains what is missing, and learns over time. Start free, build from anywhere, and show us what agents can do when they stop forgetting."
- "Each project gets a **datapack**: all its context in one governed, isolated environment, shared by every agent and human working on it."
- Context parts named: Conversations, Memory (private → shared), Knowledge, Decision traces, Artifacts. Endpoint: "ONE MCP / REST ENDPOINT · context_search · memory · knowledge · traces". Clients: "Claude, Cursor, Codex, Any MCP client, Your agents".
- Presenting sponsor: Yugabyte (YugabyteDB / Meko).

## Eligibility / team / cost (verbatim FAQ)
- Who: "Developers from anywhere in the world, aged 18 or older. Students, professionals and indie builders are all welcome."
- Cost: "No. The hackathon is free to enter, and you can start on Meko for free."
- Team: "Build solo or in a team of up to four people." (Timeline: "form a team of 1–4"; footer: "ONLINE & GLOBAL · FREE TO ENTER · TEAMS OF 1–4")
- Online: "Yes. ContextCon is fully virtual, so you can build and submit from anywhere."
- Registration needs: "Name, email, company, LinkedIn profile and GitHub profile."
- Support: support@hackerearth.com

## Meko requirement (verbatim)
- FAQ "Do I have to use Meko?" → "Yes. Every project must use Meko as its context layer. You can pair it with any model and any MCP client. Claude, Cursor and Codex are supported today."
- Themes intro: "Every project uses Meko as its context layer."
- Timeline: "get free Meko access and start building."

## Timeline / deadlines (verbatim)
1. "Nov 7, 2026 — Registration opens & build begins. Sign up, form a team of 1–4, get free Meko access and start building."
2. "Jan 17, 2027 — Submissions due. Demo video, repository and documentation, 11:59 PM PT."
   - Conversion: Sun 2027-01-17 23:59 PST = Mon 2027-01-18 13:29 IST = 2027-01-18 07:59 UTC.
3. "Jan 18–24, 2027 — Judging. Yugabyte experts review every submission."
4. "Date TBD — Final Demo Day. Finalists demo their builds live to the judges, online." ("Final Demo Day date to be announced")
5. "Feb 2027 — Winners announced. Results shared live online and on this page."

## Prizes ($10,000 total, verbatim)
"Five awards, open to every theme. Solo builders and teams compete for the same prizes."
- Grand prize $4,000 — "Best overall build. The project that best shows collective memory in action: agents that learn, share and improve over time."
- Runner-up (2nd place) $2,500 — "Open to all themes."
- Second runner-up (3rd place) $1,500 — "Open to all themes."
- Best use of shared memory $1,000 — "Agents that build on each other's learning, with a clear decision-trace story."
- People's choice $1,000 — "The project the community votes for."

## Judging criteria / weights (verbatim)
- **Use of Meko — 30%**
  - "Using all parts of the context - conversations, memory, learning, knowledge, artifacts, and decision tracing"
  - "Blending the use of data infrastructure, Postgres inside the context"
  - "Sharing context and collaboration to improve it"
- **Impact & usefulness — 25%** — "A real problem, solved for real users."
- **Technical execution — 20%** — "Working demo, code quality and architecture."
- **Innovation — 15%** — "A fresh take on multi-agent memory and shared context."
- **Presentation — 10%** — "Clear demo video and documentation."

## What to submit (verbatim checklist)
1. "**Recorded demo** — A link to a video walkthrough of your project, under 5 minutes."
2. "**GitHub repository** — Public or open-source code with setup instructions."
3. "**Documentation optional** — Architecture, how you use Meko, and any token or relevance metrics you measured."
- No live demo link, presentation deck, or other deliverable is listed on the public page (finalists demo live on Final Demo Day, date TBD). Note tension: timeline says "Demo video, repository and documentation" while checklist labels documentation "optional".

## The 8 briefs / themes (verbatim as shown on public page)
Intro: "Eight challenges. Context is the king! Pick one theme and give your agents the power of relevant context." / "Six domain challenges and two open challenges you can take into any domain. Every project uses Meko as its context layer. Open a brief to see the full problem, objectives, Meko features and what to deliver."

1. **01 Coding agents and ADLC — "One Memory, Every Coding Agent"**
   "Teach the standard once. Every coding agent follows it."
   Bullets: Codify the project · Work across tools · Learn once, apply everywhere · Run the lifecycle
2. **02 Agentic support — "Never Solve It Twice"**
   "If one agent fixed it yesterday, every agent knows it today."
   Bullets: Search before solving · Learn from every fix · Learn from people · Prove it
3. **03 Agentic fraud detection — "Remember the Attacker"**
   "Account takeover leaves a trail. Make sure your agents share it."
   Bullets: Share signals · Connect the dots · Remember past attacks · Explain every decision
4. **04 Agentic marketing — "Campaigns That Know the Customer"**
   "Every agent on the campaign team works from the same customer context."
   Bullets: Unify customer context · Coordinate agents · Learn from results · Govern context
5. **05 Financial planning — "The Planner That Remembers"**
   "Good advice depends on knowing your whole story, and remembering it."
   Bullets: Remember the person · Plan across areas · Adapt over time · Explain the advice
6. **06 Medical record management — "Patient Context, Governed"**
   "The right context, for the right clinician, with a full audit trail."
   Bullets: Organise the record · Coordinate care agents · Separate access · Audit everything
7. **07 Best auditability — "Show Your Work"** (open challenge)
   "Anyone should be able to answer \"why did the agent do that?\" in 2 minutes."
   Bullets: Trace end to end · Make it readable · Span several agents · Replay and resume
8. **08 Token efficiency — "Do More With Fewer Tokens"** (open challenge)
   "Share memory, send less. Measure the difference yourself."
   Bullets: Build a real multi-agent task · Measure a baseline · Measure with Meko · Keep quality equal

## Gaps / uncertainties (not in fetched official text)
- **Full brief text missing**: each theme has a "Read the full brief" control; the full problem/objectives/Meko features/what-to-deliver content is behind interactive (JS/modal) UI and was NOT present in the fetched page text, nor indexed in official search results. Needs live-browser click-through on the landing page (no login apparently required for briefs) or the signed-in dashboard.
- **Submission form fields/format unknown**: dashboard requires login ("Please login to view this page"); exact fields (title, description, theme selection, video/repo/doc link fields, etc.) not visible publicly.
- **No detailed rules/T&Cs on public page**: nothing fetched on IP/licensing, originality/pre-existing code, multiple submissions, disqualification, prize payment/tax, People's Choice voting mechanics, or synthetic-data requirements for medical/financial themes (such claims appear only on non-official sites — unverified, excluded per official-only instruction).
- **Resource center** section heading present ("Get building faster") but its links/content were not in fetched text — Meko signup/docs/Discord links unknown from official fetch.
- Registration closing date not stated separately from submission deadline; Final Demo Day date TBD.
- Documentation: "optional" in checklist vs listed in timeline submission line — treat as effectively expected (also 10% Presentation: "Clear demo video and documentation").
