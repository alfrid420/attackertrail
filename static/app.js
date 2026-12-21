"use strict";
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g,
  (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

let selectedScenario = "case-a";
let selectedMode = "shared";
let currentCase = null;
let busy = false;

async function api(path, options = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 15000);
  let res;
  try {
    res = await fetch(path, {...options, signal: ctrl.signal});
  } catch (e) {
    throw new Error(e && e.name === "AbortError"
      ? "The server took too long to answer. Please try again."
      : "Could not reach the server. Please try again.");
  } finally { clearTimeout(timer); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
const post = (path, body) => api(path, {
  method: "POST", headers: {"Content-Type": "application/json"},
  body: JSON.stringify(body)});

function setStatus(msg, isError) {
  const el = $("#status-line");
  el.textContent = msg || "";
  el.classList.toggle("error", !!isError);
}

async function loadStatus() {
  try {
    const s = await api("/api/status");
    const badge = $("#mode-badge");
    if (s.mode === "meko") {
      badge.textContent = `● Meko datapack: ${s.datapack}`;
      badge.className = "badge badge-meko";
    } else {
      badge.textContent = "● Demo mode — no key needed";
      badge.className = "badge badge-demo";
    }
  } catch (e) { setStatus("Could not reach the server: " + e.message, true); }
}

async function loadScenarios() {
  const {scenarios} = await api("/api/scenarios");
  $("#scenarios").innerHTML = scenarios.map((s) => `
    <button class="scenario ${s.id === selectedScenario ? "active" : ""}"
            data-id="${esc(s.id)}" aria-pressed="${s.id === selectedScenario}">
      <div class="short">${esc(s.short)}</div>
    </button>`).join("");
  document.querySelectorAll(".scenario").forEach((btn) =>
    btn.addEventListener("click", () => {
      selectedScenario = btn.dataset.id;
      document.querySelectorAll(".scenario").forEach((b) => {
        const on = b.dataset.id === selectedScenario;
        b.classList.toggle("active", on);
        b.setAttribute("aria-pressed", String(on));
      });
    }));
}

document.querySelectorAll(".mode-btn").forEach((btn) =>
  btn.addEventListener("click", () => {
    selectedMode = btn.dataset.mode;
    document.querySelectorAll(".mode-btn").forEach((b) => {
      const on = b.dataset.mode === selectedMode;
      b.classList.toggle("active", on);
      b.setAttribute("aria-checked", String(on));
    });
    $("#mode-hint").textContent = selectedMode === "shared"
      ? "Agents share one memory (Meko)."
      : "No shared memory. Watch Day 23 miss the link.";
  }));

function scoreColor(score) {
  return score >= 70 ? "var(--danger)" : score >= 45 ? "var(--warn)" : "var(--ok)";
}

function renderAgents(agents) {
  $("#agents").innerHTML = agents.map((a) => `
    <article class="agent" id="agent-${esc(a.agent_id)}">
      <div class="icon">${esc(a.icon)}</div>
      <div class="name">${esc(a.name)}</div>
      <div class="role">${esc(a.role)}</div>
      <div class="score" style="color:${scoreColor(a.score)}">${a.score}<small>/100</small></div>
      <p class="finding">${esc(a.finding)}</p>
      ${a.evidence && a.evidence.length ? `<ul>${a.evidence.map((e) =>
        `<li>${esc(e.label)} (${esc(e.strength)})</li>`).join("")}</ul>` : ""}
      ${a.cited && a.cited.length ? `<div class="cited">read: ${a.cited.map((c) =>
        `${esc(c.memory_id)} · rel ${esc(c.relevance)}`).join("<br>")}</div>` : ""}
      ${a.memory_adjustment ? `<div class="cited">memory adjustment ${a.memory_adjustment.points > 0 ? "+" : ""}${esc(a.memory_adjustment.points)}: ${esc(a.memory_adjustment.explanation)}</div>` : ""}
      ${a.knowledge_cited && a.knowledge_cited.length ? `<div class="cited">playbook: ${
        a.knowledge_cited.map((k) => esc(k.title)).join("; ")}</div>` : ""}
      <div class="cited">wrote: ${esc(a.memory_id)} (private)</div>
    </article>`).join("");
}

function renderFeed(trace) {
  $("#feed").innerHTML = trace.map((t) => `
    <li class="k-${esc(t.kind)}">
      <span class="kind">#${t.seq} ${esc(t.kind)}</span> · ${esc(t.actor)}<br>
      ${esc(t.summary)}
    </li>`).join("");
}

function renderGraph(prov) {
  const kinds = {agent: "#ffb454", human: "#4dd0a6", case: "#e8edf7",
                 memory: "#6cb8ff", "shared-memory": "#4dd0a6",
                 knowledge: "#c792ea"};
  const cols = {agent: 90, human: 90, case: 90, memory: 330,
                "shared-memory": 330, knowledge: 330};
  const rows = {};
  const pos = {};
  const nodes = prov.nodes.filter((n) => n.kind !== "case");
  nodes.forEach((n) => {
    const col = (n.kind === "agent" || n.kind === "human") ? "left" : "right";
    rows[col] = (rows[col] || 0) + 1;
    pos[n.id] = {x: cols[n.kind] || 330, y: 26 + (rows[col] - 1) * 44, node: n};
  });
  const height = Math.max(rows.left || 0, rows.right || 0) * 44 + 30;
  const edges = prov.edges.filter((e) => pos[e.from] && pos[e.to]).map((e) => {
    const a = pos[e.from], b = pos[e.to];
    const mid = (a.x + b.x) / 2;
    return `<path d="M${a.x} ${a.y} C ${mid} ${a.y}, ${mid} ${b.y}, ${b.x} ${b.y}"
      fill="none" stroke="#b9a888" stroke-width="1.4" opacity="0.85"/>
      <text x="${mid}" y="${(a.y + b.y) / 2 - 3}" fill="#5d6d68" font-size="9.5"
        text-anchor="middle">${esc(e.label)}</text>`;
  }).join("");
  const circles = Object.values(pos).map(({x, y, node}) => `
    <circle cx="${x}" cy="${y}" r="7" fill="${kinds[node.kind] || "#93a1bb"}"/>
    <text x="${x + (x < 200 ? -12 : 12)}" y="${y + 4}" fill="#0d2b2e" font-size="11.5"
      text-anchor="${x < 200 ? "end" : "start"}">${esc(node.label.slice(0, 34))}</text>`).join("");
  $("#graph").innerHTML =
    `<svg viewBox="0 0 560 ${height}" role="img" aria-label="Provenance graph">${edges}${circles}</svg>`;
}


const TRAIL_SIGNS = ["Device","Typing","Mouse","Mule network","02:14 session","Recovery path"];
// Sign chips come from the engine's per-field result, in fingerprint-field
// order (device, typing, mouse, mule network, session hour, recovery path).
// fields is [] when nothing matched (e.g. Day 23 before Day 0, or baseline),
// so those cases honestly show 0 of 6. A blocked case with no field match
// just saved its trail: show the signs as saved, not matched.
function signStates(c){
  const fields = (c && c.fingerprint && c.fingerprint.fields) || [];
  if(fields.length) return fields.map((f)=> f.match ? "on" : "off");
  const saved = !!(c && c.fingerprint_trail && c.recommendation === "block");
  return TRAIL_SIGNS.map(()=> saved ? "saved" : "off");
}
function signsHtml(states, delayStep){
  return TRAIL_SIGNS.map((label,i)=>{
    const st = states[i] || "off";
    const cls = st === "on" ? "sign on" : st === "saved" ? "sign saved" : "sign";
    const mark = st === "on" ? "✓ " : st === "saved" ? "◆ " : "";
    return `<span class="${cls}" style="animation-delay:${i*delayStep}ms">${mark}${label}</span>`;
  }).join("");
}
function renderSigns(c){
  const el=$("#trail-signs"); if(!el) return;
  el.innerHTML = signsHtml(signStates(c), 90);
}

function renderCase(c, animate = true) {
  currentCase = c;
  $("#case-title").textContent = `${c.title} — ${c.mode} mode`;
  $("#case-summary").textContent = c.summary;
  const why = c.mode === "baseline"
    ? "No memory, so the Day 0 link is missed."
    : c.fingerprint.matched_fields >= 4
    ? `Same trail as Day 0 — ${c.fingerprint.matched_fields} of 6 signs match.`
    : c.fingerprint.matched_fields >= 2
    ? `Only ${c.fingerprint.matched_fields} of 6 signs match. A human decides.`
    : c.recommendation === "allow"
    ? "Real customer. Her own device and account clear her."
    : "Attack stopped. The trail is saved for next time.";
  const big = $("#big-verdict");
  big.className = `big-verdict ${c.recommendation}`;
  $("#big-word").textContent = c.recommendation.toUpperCase();
  $("#big-risk").textContent = c.risk_score;
  $("#big-why").textContent = why;
  const fpFields = c.fingerprint.fields || [];
  $("#fp-dots").innerHTML = Array.from({length: c.fingerprint.total_fields},
    (_, i) => { const on = fpFields.length ? !!fpFields[i].match
                                             : i < c.fingerprint.matched_fields;
      return `<span class="fp-dot ${on ? "on" : ""}">${on ? "✓" : ""}</span>`; }).join("");
  $("#fp-text").textContent =
    `${c.fingerprint.matched_fields} of ${c.fingerprint.total_fields} signs match` +
    (c.fingerprint.status ? ` (${c.fingerprint.status})` : "");
  document.querySelectorAll(".timeline li").forEach((li) =>
    li.classList.toggle("active", li.id === `step-${c.scenario_id}`));
  const tl = document.getElementById(`tl-${c.scenario_id}`);
  if (tl && c.mode === "shared") {
    tl.textContent = `${c.recommendation.toUpperCase()} · risk ${c.risk_score}`;
    tl.className = `tl-result ${c.recommendation}`;
    document.getElementById(`step-${c.scenario_id}`).classList.add("done");
  }
  const pill = $("#risk-pill");
  pill.className = `risk-pill risk-${c.recommendation}`;
  pill.textContent = `Recommend ${c.recommendation.toUpperCase()} · risk ${c.risk_score}/100`;

  $("#metrics").classList.remove("hidden");
  $("#metrics-note").classList.remove("hidden");
  $("#token-bars").classList.remove("hidden");
  $("#m-risk").textContent = `${c.risk_score}/100`;
  $("#m-risk").style.color = scoreColor(c.risk_score);
  $("#m-fingerprint").textContent =
    `${c.fingerprint.matched_fields}/${c.fingerprint.total_fields} fields` +
    (c.fingerprint.source_case ? ` ← ${c.fingerprint.source_case}` : "") +
    (c.fingerprint.status ? ` (${c.fingerprint.status})` : "") +
    (c.fingerprint_trail && c.fingerprint.matched_fields === 0
      ? ` · trail ${c.fingerprint_trail.status}` : "");
  $("#m-tokens").textContent =
    `${c.metrics.baseline_tokens_est} → ${c.metrics.shared_tokens_est}`;
  $("#m-savings").textContent = `${c.metrics.savings_pct_est}% fewer`;
  const max = c.metrics.baseline_tokens_est || 1;
  requestAnimationFrame(() => {
    $("#bar-baseline").style.width = "100%";
    $("#bar-shared").style.width =
      `${Math.max(3, 100 * c.metrics.shared_tokens_est / max)}%`;
  });
  $("#bar-baseline-n").textContent = c.metrics.baseline_tokens_est;
  $("#bar-shared-n").textContent = c.metrics.shared_tokens_est;

  renderSigns(c);
  renderAgents(c.agents);
  $("#contradictions").innerHTML = (c.contradictions || []).map((x) =>
    `<div class="contradiction">⚠ <strong>Contradiction — ${esc(x.type)}:</strong>
     ${esc(x.summary)}</div>`).join("");
  renderFeed(c.trace);
  renderGraph(c.provenance);

  $("#verdict-panel").classList.remove("hidden");
  $("#verdict-result").textContent = c.human_verdict
    ? `Saved: ${c.human_verdict.decision.toUpperCase()} (locked)` : "";
  document.querySelectorAll("[data-decision]").forEach((btn) =>
    (btn.disabled = !!c.human_verdict));
  $("#export-md").href = `/api/export/${c.case_id}?format=md`;
  $("#export-json").href = `/api/export/${c.case_id}?format=json`;

  // Replay: light agent cards in sequence, reveal the trace step by step.
  const cards = c.agents.map((a) => document.getElementById(`agent-${a.agent_id}`));
  const items = [...document.querySelectorAll("#feed li")];
  if (!animate) {
    cards.forEach((el) => el && el.classList.add("lit"));
    items.forEach((el) => el.classList.add("show"));
    return;
  }
  cards.forEach((el, i) => setTimeout(() => el && el.classList.add("lit"), 250 + i * 420));
  items.forEach((el, i) => setTimeout(() => el.classList.add("show"), 200 + i * 160));
}

async function runCase(scenarioId, mode) {
  setStatus("Agents are checking…");
  const c = await post("/api/run", {scenario_id: scenarioId, mode});
  renderCase(c);
  const fp = c.fingerprint.matched_fields;
  setStatus(fp >= 4
    ? `Trail recognized: ${fp} of 6 signs match.`
    : fp >= 2
    ? `Partial match: ${fp} of 6 signs. Human decides.`
    : `${c.recommendation.toUpperCase()} · risk ${c.risk_score}/100.`);
  return c;
}

async function guard(fn) {
  if (busy) return;
  busy = true;
  document.querySelectorAll("#run,#reset,[data-decision]").forEach((b) => (b.disabled = true));
  try { await fn(); }
  catch (e) { setStatus(e.message, true); }
  finally {
    busy = false;
    document.querySelectorAll("#run,#reset,[data-decision]").forEach((b) => (b.disabled = false));
    if (currentCase && currentCase.human_verdict) {
      document.querySelectorAll("[data-decision]").forEach((btn) =>
        (btn.disabled = true));
    }
  }
}

$("#run").addEventListener("click", () =>
  guard(() => runCase(selectedScenario, selectedMode)));

$("#reset").addEventListener("click", () => { stopStory(); guard(async () => {
  await post("/api/reset", {});
  await loadStatus();
  document.querySelectorAll(".timeline li").forEach((li) => li.classList.remove("active", "done"));
  ["case-a", "case-b", "case-c"].forEach((id) => {
    const el = document.getElementById(`tl-${id}`);
    if (el) { el.textContent = {"case-a":"trail saved","case-b":"recognized?","case-c":"not blocked"}[id] || "—"; el.className = "tl-result"; }
  });
  $("#big-verdict").className = "big-verdict hidden";
  const ts=$("#trail-signs"); if(ts) ts.innerHTML="";
  setStatus("Memory cleared. Run the story again.");
}); });

document.querySelectorAll("[data-decision]").forEach((btn) =>
  btn.addEventListener("click", () => guard(async () => {
    if (!currentCase) return;
    const updated = await post("/api/verdict", {
      case_id: currentCase.case_id, decision: btn.dataset.decision,
      note: $("#verdict-note").value.trim()});
    renderCase(updated, false);
    const changed = updated.human_verdict.learning.weights_changed;
    const transition = updated.human_verdict.trail_transition;
    $("#verdict-result").textContent =
      `Saved: ${btn.dataset.decision.toUpperCase()}. ` +
      (transition ? transition.summary + ". " : "") +
      `Agents learned from ${Object.keys(changed).length} signal(s). ` +
      "Full detail is in Details for judges.";
  })));

loadStatus();
loadScenarios().catch((e) => setStatus(e.message, true));

/* --- Presentation v3: genre-4 paper movie + recorded storytelling narration (engine untouched) --- */
const NARRATION_SRC = "/static/storytelling-a-detective.mp3"; // Final voice A: detective true-story (chosen by monu)
const narration = new Audio(NARRATION_SRC); narration.preload = "auto";
let narrationOk = true;
narration.addEventListener("error", ()=>{ narrationOk=false; });
// Single-owner voice playback: every start/stop bumps voiceGen, so a stale
// async start (double tap, Next, mute toggle) can never seek/replay over
// the current one — that restart race repeated narration fragments.
let voiceGen = 0, utteranceId = 0, lastVoiceTap = 0;
function voiceTapGuard(){
  const now = Date.now();
  if(now - lastVoiceTap < 450) return false; // ignore duplicate taps
  lastVoiceTap = now; return true;
}
function stopAllVoice(){
  voiceGen++; utteranceId++;
  narration.pause();
  if("speechSynthesis" in window) speechSynthesis.cancel();
}
const REDUCED = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
// Muted dwell per step (ms): sums to ~30s. Voice cues end at 37.9s (~38s).
const MUTED_DWELLS = [3600,3600,3400,4000,5400,4400,5000];
// Captions carry no risk numbers: risk, signs and stamps are derived from
// the actual engine result for each step in deriveView() below.
const STEPS = [
 {caption:"Day 0. A stranger reaches for the money. He thinks no one noticed.",
  voice:"On day zero, a stranger slipped into someone else's account, and reached for the money. He thought no one noticed.", cue:0,
  hacker:["The hacker","Day 0 · stealing"], victimSub:"account stolen",
  agents:"watch", run:["case-a","shared"]},
 {caption:"But five agents were watching. They saved his trail.",
  voice:"But five agents were watching. Quietly, they saved his trail, every little sign, in one shared memory.", cue:7.4,
  hacker:["The hacker","trail saved"], victimSub:"trail saved in memory",
  agents:"watch", run:["case-a","shared"]},
 {caption:"Day 23. A new victim. A new address. Something feels familiar…",
  voice:"Twenty-three days later, a new victim. A new address. And yet, something felt familiar.", cue:15.1,
  hacker:["The hacker","Day 23 · returns"], victimSub:"new victim · looks normal",
  agents:"watch", run:["case-b","shared"], deferRender:true},
 {caption:"One by one, the signs are checked…",
  voice:"One by one, the signs matched. Six of six. Same attacker.", cue:21.4,
  hacker:["The hacker","recognized"], victimSub:"protected",
  agents:"recall", run:["case-b","shared"]},
 {caption:"The agents decide…",
  voice:"This time, the money never moved. Blocked, before payout.", cue:26.3,
  hacker:["The hacker","caught"], victimSub:"payout blocked ✓",
  agents:"recall", run:["case-b","shared"]},
 {caption:"Without memory, what happens?",
  voice:"Without memory, they would have missed him.", cue:30.3,
  hacker:["The hacker","slips past"], victimSub:"payout at risk",
  agents:"dim", run:["case-b","baseline"]},
 {caption:"Day 24. A real customer arrives. He returned. They remembered.",
  voice:"The next day, a real customer was allowed through. He returned. They remembered.", cue:32.7,
  hacker:["The hacker","gone"], victimSub:"safe ✓",
  agents:"watch", run:["case-c","shared"]},
];
let storyStep = 0, storyPlaying = false, storyPaused = false, voiceOn = false;
let storyToken = 0, stepCache = {}, storyStarted = false;
let recordedMode = false, ttsMode = false;
let stepTimingRestart = false, pendingVoiceRestart = false;

function stepResult(i){
  const step = STEPS[i];
  return step && step.run ? stepCache[step.run.join(":")] || null : null;
}
// Risk / signs / stamp / result caption for a step, from the real result.
function deriveView(i, result){
  const step = STEPS[i];
  const view = {caption: step.caption, risk: null,
                signs: TRAIL_SIGNS.map(()=> "off"), stamp: "", stampCls: ""};
  if(i === 2){ view.risk = "checking"; return view; } // hold Day-23 reveal
  if(!result) return view;
  view.risk = result.risk_score;
  if(i > 0) view.signs = signStates(result);
  const matched = result.fingerprint.matched_fields;
  const rec = result.recommendation;
  if(i === 1 && !result.fingerprint_trail)
    view.caption = "But five agents were watching.";
  if(i === 3)
    view.caption = `${matched} of 6 signs match.` +
      (matched >= 4 ? " Same attacker."
       : matched >= 2 ? " A human must decide." : " No clear link.");
  if(i === 4){
    view.caption = rec === "block"
      ? `This time, the money never moves. Blocked before payout. Risk ${result.risk_score}.`
      : `The agents recommend ${rec}. Risk ${result.risk_score}.`;
    view.stamp = rec === "block" ? "BLOCKED" : rec.toUpperCase();
    view.stampCls = rec === "block" ? "block" : rec === "allow" ? "allow" : "esc";
  }
  if(i === 5){
    view.caption = matched === 0
      ? `Without memory, they would have missed him. Risk ${result.risk_score}.`
      : `Without memory, only ${matched} of 6 signs match. Risk ${result.risk_score}.`;
    view.stamp = matched === 0 ? "MISSED" : rec.toUpperCase();
    view.stampCls = "esc";
  }
  if(i === 6){
    view.caption = rec === "allow"
      ? "Day 24. A real customer is allowed. He returned. They remembered."
      : `Day 24. The agents recommend ${rec}. Risk ${result.risk_score}.`;
    view.stamp = rec === "allow" ? "ALLOWED" : rec.toUpperCase();
    view.stampCls = rec === "allow" ? "allow" : rec === "block" ? "block" : "esc";
  }
  return view;
}
function renderStep(i){
  storyStep = Math.max(0, Math.min(STEPS.length-1, i));
  const step = STEPS[storyStep];
  const view = deriveView(storyStep, stepResult(storyStep));
  const scene = $("#scene"); scene.dataset.step = String(storyStep+1);
  $("#story-caption").textContent = view.caption;
  $("#step-count").textContent = `Step ${storyStep+1} of ${STEPS.length}`;
  $("#story-progress").style.width = `${100*(storyStep+1)/STEPS.length}%`;
  $("#risk-fill").style.width =
    view.risk === "checking" ? "38%" : view.risk == null ? "0%" : `${view.risk}%`;
  $("#risk-num").textContent =
    view.risk === "checking" ? "checking…" : view.risk == null ? "—" : view.risk;
  $("#hacker-label").textContent = step.hacker[0];
  $("#hacker-sub").textContent = step.hacker[1];
  $("#victim-label").textContent = "Victim";
  $("#victim-sub").textContent = step.victimSub;
  const analystSub = $("#analyst-sub");
  if(analystSub) analystSub.textContent =
    ["watching","trail saved","checking…","same attacker!","blocked ✓",
     "missed without memory","cleared ✓"][storyStep];
  const custSub = $("#customer-sub");
  if(custSub) custSub.textContent = storyStep === 6 ? "allowed ✓" : "Day 24";
  const stamp = $("#scene-stamp");
  stamp.textContent = view.stamp || "";
  stamp.className = "scene-stamp" + (view.stamp ? ` show ${view.stampCls}` : "");
  const signsEl = $("#scene-signs");
  if(signsEl) signsEl.innerHTML = signsHtml(view.signs, 160);
  const atStep = storyStep;
  document.querySelectorAll(".agent-node").forEach((node, idx)=>{
    node.classList.remove("watch","recall","dim");
    const apply = ()=>{ if(storyStep === atStep)
      node.classList.add(step.agents === "dim" ? "dim"
                         : step.agents === "recall" ? "recall" : "watch"); };
    if(REDUCED || step.agents === "dim") apply();
    else setTimeout(apply, idx * (step.agents === "recall" ? 260 : 180));
  });
}

function pickVoice(){
  if(!("speechSynthesis" in window)) return null;
  const voices = speechSynthesis.getVoices();
  const deep = /deep|male|david|daniel|george|christopher|eric|guy/i;
  return voices.find(v=>/en[-_]US/i.test(v.lang) && deep.test(v.name))
      || voices.find(v=>/en[-_]US/i.test(v.lang))
      || voices.find(v=>/^en/i.test(v.lang) && deep.test(v.name))
      || voices.find(v=>/^en/i.test(v.lang)) || voices[0] || null;
}
function speak(text){
  return new Promise((resolve)=>{
    if(!voiceOn) return resolve(false);
    if(!("speechSynthesis" in window)){
      setStatus("Voice is not available in this browser — captions tell the story.");
      voiceOn = false; updateMuteBtn(); return resolve(false);
    }
    const myId = ++utteranceId;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    const v = pickVoice(); if(v) u.voice = v;
    u.lang = v ? v.lang : "en-US"; u.rate = 0.92; u.pitch = 0.95; // storytelling fallback pacing
    let done=false; const finish=()=>{ if(!done){done=true; resolve(true);} };
    u.onend = finish; u.onerror = finish;
    setTimeout(finish, 14000);
    // Brief gap after cancel: speaking immediately can stutter/repeat the
    // previous utterance in some browsers. Stale utterances never speak.
    setTimeout(()=>{ if(myId === utteranceId && voiceOn) speechSynthesis.speak(u);
                      else finish(); }, 150);
  });
}
const sleep = (ms)=>new Promise(r=>setTimeout(r,ms));
async function dwell(ms, token){
  let waited = 0;
  while(waited < ms){
    if(token !== storyToken) return false;
    if(!storyPaused){ await sleep(80); waited += 80; }
    else await sleep(120);
  }
  return token === storyToken;
}
function failStory(e){
  // A failed run stops the movie with an honest caption — never assert
  // risk numbers or stamps we did not actually get from the engine.
  narration.pause();
  if("speechSynthesis" in window) speechSynthesis.cancel();
  recordedMode = false; ttsMode = false;
  storyPlaying = false; storyPaused = false; updatePauseBtn();
  $("#story-caption").textContent =
    "Something went wrong, so the story stopped. Tap “Hear the story” to try again.";
  setStatus(e && e.message ? e.message : "The story could not run.", true);
}
async function enterStep(i, token){
  renderStep(i);
  const step = STEPS[i];
  const key = step.run.join(":");
  if(!stepCache[key]){
    try{
      stepCache[key] = await post("/api/run",
        {scenario_id: step.run[0], mode: step.run[1]});
    }catch(e){
      if(token === storyToken) failStory(e);
      return false;
    }
    if(token !== storyToken) return false;
    renderStep(i); // now with the real risk / signs / stamp
  }
  if(!step.deferRender) renderCase(stepCache[key], false);
  return token === storyToken;
}
async function startVoiceAt(i, resume){
  const gen = ++voiceGen;
  utteranceId++; // any pending TTS utterance is now stale
  if("speechSynthesis" in window) speechSynthesis.cancel();
  recordedMode = false; ttsMode = false;
  try{
    narration.pause();
    if(narration.readyState < 2){ // wait until seekable, else seeks reset to 0
      await Promise.race([
        new Promise(r=>narration.addEventListener("canplay", r, {once:true})),
        sleep(3000)]);
      if(gen !== voiceGen) return false;
    }
    const cue = STEPS[i].cue;
    const nextCue = (i + 1 < STEPS.length) ? STEPS[i+1].cue : 37.9;
    const pos = narration.currentTime;
    // Resume keeps the current position inside this step; only seek when
    // starting a step or when the position is outside it. Re-seeking on
    // every tap was replaying fragments like "On day zero… on day…".
    if(!resume || pos < cue - 0.3 || pos >= nextCue){
      if(Math.abs(pos - cue) > 0.35) narration.currentTime = cue;
    }
    await narration.play();
    if(gen !== voiceGen || !voiceOn){ narration.pause(); return false; }
    recordedMode = true;
    return true;
  }catch(e){
    if(gen !== voiceGen) return false;
    narrationOk = false;
    if("speechSynthesis" in window){
      ttsMode = true;
      setStatus("Recorded narration could not play — using browser voice instead.");
      return true;
    }
    voiceOn = false; updateMuteBtn();
    setStatus("Voice is not available in this browser — captions tell the story.");
    return false;
  }
}
// Wait out one step. Voice mode follows the narration cue clock; turning
// voice off mid-step falls through to the muted dwell (no long hang), and
// turning it back on restarts this step's timing from its cue.
async function waitStep(i, token){
  const nextCue = (i + 1 < STEPS.length) ? STEPS[i+1].cue : 37.9;
  const voiceBudget = (nextCue - STEPS[i].cue) * 1000 + 6000;
  let mutedWaited = 0, voiceWaited = 0;
  let ttsStarted = false, ttsDone = false;
  while(true){
    if(token !== storyToken) return false;
    if(stepTimingRestart){
      stepTimingRestart = false;
      mutedWaited = 0; voiceWaited = 0; ttsStarted = false; ttsDone = false;
    }
    if(storyPaused){ await sleep(120); continue; }
    if(voiceOn && recordedMode){
      if(narration.ended || narration.currentTime >= nextCue) return true;
      if(voiceWaited > voiceBudget){ // narration stalled: don't hang
        recordedMode = false; voiceOn = false; updateMuteBtn();
        setStatus("Narration stopped — continuing muted, captions on.");
        continue;
      }
      await sleep(80); voiceWaited += 80; continue;
    }
    if(voiceOn && ttsMode){
      if(!ttsStarted){
        ttsStarted = true;
        speak(STEPS[i].voice).then(()=>{ ttsDone = true; });
      }
      if(ttsDone) return dwell(700, token); // trailer beat between steps
      await sleep(80); continue;
    }
    if(mutedWaited >= MUTED_DWELLS[i]) return true;
    await sleep(80); mutedWaited += 80;
  }
}
async function playStory(withVoice){
  const token = ++storyToken;
  voiceOn = !!withVoice; recordedMode = false; ttsMode = false;
  pendingVoiceRestart = false; updateMuteBtn();
  narration.pause();
  if("speechSynthesis" in window) speechSynthesis.cancel();
  storyPlaying = true; storyPaused = false; updatePauseBtn();
  storyStarted = true; stepCache = {};
  try{ await post("/api/reset", {}); await loadStatus(); }
  catch(e){ if(token === storyToken) failStory(e); return; }
  if(token !== storyToken) return;
  for(let i = 0; i < STEPS.length; i++){
    if(token !== storyToken) return;
    if(!await enterStep(i, token)) return;
    // Narration starts only after reset + step 0 are on screen, so the
    // voice never runs ahead of the picture.
    if(i === 0 && voiceOn) await startVoiceAt(0);
    if(token !== storyToken){ narration.pause(); return; }
    if(!await waitStep(i, token)) return;
  }
  storyPlaying = false; recordedMode = false; updatePauseBtn();
  setStatus("Done: learned Day 0 → blocked Day 23 → cleared Day 24. Details for judges are below.");
}
function stopStory(){
  storyToken++; storyPlaying = false; storyPaused = false;
  recordedMode = false; ttsMode = false;
  stopAllVoice();
  updatePauseBtn();
}
function jumpStep(delta){
  const target = Math.max(0, Math.min(STEPS.length-1, storyStep + delta));
  if(!storyStarted){ renderStep(target); return; }
  const token = ++storyToken;
  narration.pause();
  if("speechSynthesis" in window) speechSynthesis.cancel();
  recordedMode = false; ttsMode = false; pendingVoiceRestart = false;
  storyPlaying = true; storyPaused = false; updatePauseBtn();
  (async()=>{
    for(let i = target; i < STEPS.length; i++){
      if(token !== storyToken) return;
      if(!await enterStep(i, token)) return;
      if(i === target && voiceOn) await startVoiceAt(i);
      if(token !== storyToken){ narration.pause(); return; }
      if(!await waitStep(i, token)) return;
    }
    storyPlaying = false; recordedMode = false; updatePauseBtn();
    setStatus("Done: learned Day 0 → blocked Day 23 → cleared Day 24. Details for judges are below.");
  })();
}
function updatePauseBtn(){ $("#story-pause").textContent = storyPaused ? "▶ Resume" : "⏸ Pause"; }
function updateMuteBtn(){ $("#story-mute").textContent = voiceOn ? "🔊 Voice on" : "🔇 Voice off"; }

$("#play-voice").addEventListener("click", ()=>{ if(voiceTapGuard()) playStory(true); });
$("#run-story").addEventListener("click", ()=>{ if(voiceTapGuard()) playStory(false); });
$("#story-pause").addEventListener("click", ()=>{
  storyPaused = !storyPaused; updatePauseBtn();
  if(storyPaused){
    narration.pause();
    if("speechSynthesis" in window) speechSynthesis.pause();
  } else if(storyPlaying && pendingVoiceRestart){
    pendingVoiceRestart = false; stepTimingRestart = true;
    startVoiceAt(storyStep, true);
  } else {
    if(voiceOn && recordedMode && storyPlaying && !narration.ended)
      narration.play().catch(()=>{});
    if("speechSynthesis" in window) speechSynthesis.resume();
  }
});
$("#story-next").addEventListener("click", ()=>{ if(voiceTapGuard()) jumpStep(1); });
$("#story-back").addEventListener("click", ()=>{ if(voiceTapGuard()) jumpStep(-1); });
$("#story-mute").addEventListener("click", async ()=>{
  if(!voiceTapGuard()) return;
  voiceOn = !voiceOn; updateMuteBtn();
  if(!voiceOn){
    // waitStep() sees voiceOn=false and falls through to the muted dwell.
    narration.pause(); recordedMode = false; ttsMode = false;
    pendingVoiceRestart = false;
    if("speechSynthesis" in window) speechSynthesis.cancel();
  } else if(storyPlaying && !storyPaused){
    stepTimingRestart = true; // restart current step timing from its cue
    await startVoiceAt(storyStep, true);
  } else if(storyPlaying){
    pendingVoiceRestart = true;
  }
});
if("speechSynthesis" in window) speechSynthesis.onvoiceschanged = ()=>pickVoice();

/* Particles + parallax (lightweight, reduced-motion safe) */
(function(){
  const canvas = $("#particles"), scene = $("#scene");
  if(!canvas || REDUCED) return;
  const ctx = canvas.getContext("2d"); let pts=[], raf=0;
  function size(){
    canvas.width = scene.clientWidth; canvas.height = scene.clientHeight;
    pts = Array.from({length: Math.min(36, canvas.width/28)}, ()=>({
      x:Math.random()*canvas.width, y:Math.random()*canvas.height,
      r:Math.random()*2.2+.6, vx:(Math.random()-.5)*.35, vy:(Math.random()-.5)*.35}));
  }
  function tick(){
    if(document.hidden){ raf=requestAnimationFrame(tick); return; }
    ctx.clearRect(0,0,canvas.width,canvas.height);
    ctx.fillStyle="rgba(199,91,18,.5)";
    pts.forEach(p=>{ p.x+=p.vx; p.y+=p.vy;
      if(p.x<0||p.x>canvas.width)p.vx*=-1; if(p.y<0||p.y>canvas.height)p.vy*=-1;
      ctx.beginPath(); ctx.arc(p.x,p.y,p.r,0,7); ctx.fill(); });
    raf=requestAnimationFrame(tick);
  }
  size(); tick(); window.addEventListener("resize", size);
  scene.addEventListener("pointermove",(e)=>{
    const r=scene.getBoundingClientRect();
    const x=(e.clientX-r.left)/r.width-.5, y=(e.clientY-r.top)/r.height-.5;
    scene.style.transform=`rotateY(${x*4}deg) rotateX(${-y*3}deg)`;
  });
  scene.addEventListener("pointerleave",()=>{ scene.style.transform=""; });
})();

renderStep(0); updateMuteBtn(); updatePauseBtn();
if(!REDUCED){
  // Visual story auto-plays muted on open; audio waits for a tap (browser rules).
  setTimeout(()=>{ if(!storyStarted) playStory(false); }, 150);
} else {
  setStatus("Motion is reduced on this device. Use Next, or tap Hear the story.");
}
