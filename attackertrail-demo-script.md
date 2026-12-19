# AttackerTrail demo video — narration script (new animated version, 20 Dec 2026)

Duration 3:52.50 (232.50 s), 1920x1080. Animated genre-4 paper-poster story with multiple moving characters (attacker, victims, real customer, human analyst, five distinct agents), then judge-proof evidence scenes. Detective storytelling narration throughout, simple English, burned captions + `attackertrail-demo-captions.srt`.

Canonical flow, no human verdicts shown as taken: A 80.3 Block · B 81.4 Block 6/6 · baseline 45.1 Escalate 0/6 · C 13.8 Allow · D 50.9 Escalate 3/6. Day 0 is Block — the attacker *reaches* for the money; no successful payout is claimed.

## 0:00 — Opening movie — Day 0, Day 23, Day 24 (voice A, exact file)

On day zero... a stranger slipped into someone else's account, and reached for the money. He thought no one noticed. But five agents were watching. Quietly, they saved his trail, every little sign, in one shared memory. Twenty-three days later... a new victim. A new address. And yet, something felt familiar. One by one, the signs matched. Six of six. Same attacker. This time, the money never moved. Blocked, before payout. Without memory, they would have missed him. The next day, a real customer was allowed through. He returned. They remembered.

## 0:38 — The five watchers

But who were the five watchers? Signal Scout watched the device and the network. Identity Analyst watched the SIM, the password, and the recovery email. Transaction Analyst watched where the money was going. Case Historian searched the shared memory. And Risk Arbiter weighed every clue, and proposed the verdict. Five agents. One memory. No agent working alone.

## 1:05 — Day 0 — the evidence (Case A)

Now, the evidence. Day zero was not a guess. A SIM swap. A password reset. A recovery email change. Then, a drain toward a new mule payee. The risk score was 80.3, and the recommendation was Block. Six signs of the attacker were saved as a suspected trail, with confidence 0.70. Suspected, not confirmed. Only a human Block verdict can confirm it.

## 1:36 — Day 23 — he returns (Case B)

Day 23. A different victim. A different address. A smaller probe transfer. Alone, it looked only moderately risky. But the Historian opened the memory... and there he was. Device. Typing. Mouse. Mule network. Session time. Recovery path. Six of six signs matched. Risk, 81.4. Block, before payout.

## 2:02 — Same case, no memory (baseline)

And here is the test that matters. Same attacker. Same Day 23 case. But this time, take the shared memory away. The agents are siloed. The Historian finds nothing. Zero of six signs matched. Risk falls to 45.1: Escalate only. That gap is what shared memory buys. The token figures are honest estimates, characters divided by four, and they depend on run order.

## 2:30 — Day 24 allowed (Case C) + Day 31 partial (Case D)

But memory must also know when not to block. Day 24, a real customer, travelling, in a new city, moving a large amount. Scary, on the surface. Yet it was their own old device, biometrics passed, and the money stayed theirs. Allowed, at 13.8. Then Day 31: only 3 of 6 signs matched. So the system did not convict. It escalated to a human, at 50.9. Partial evidence gets a human, not a punishment.

## 3:04 — One shared context — trace, Meko honesty, human verdict

Every step leaves a replayable trace: who knew what, and when. Memory, knowledge, conversations, artifacts, tracing, learning, and sharing, in one governed context, designed for a Meko datapack. And the honest part: all data here is synthetic, scoring is deterministic, and demo mode mirrors Meko locally. Live Meko testing is still pending the owner's key, so no live Meko run is claimed. The human analyst always makes the final call.

## 3:37 — End card

AttackerTrail. He returned. They remembered. Run it yourself with python3 app.py. The public GitHub repo link is in the submission, and the live demo link is on screen.

## Voice

- Opening 0:00-0:38: monu's chosen detective voice A, `audio-samples/storytelling-a-detective.mp3`, used exactly as supplied (37.88 s).
- Continuation: synthesized with `/opt/hatch/bin/tts`, voice `avocado_v2:vdc_37945` ("Piqued Gravel" — masculine, American, deep, intrigued), speed 92, then tempo-adjusted x1.08 to land under 4 minutes. This is the closest deep US storytelling/detective catalog voice found; it is **not** claimed to be the identical voice as voice A, whose catalog ID was not recorded in the project files.
