# Prompts Book — Versioned

> Every prompt that ships in production lives here. Bump the version on each meaningful change
> and keep the prior version in a "## Previous versions" appendix so we have a paper trail.

## Versions

| Version | Date       | Change                                                          |
|---------|------------|-----------------------------------------------------------------|
| 1.00    | 2026-06-01 | Initial set: Pro persona, Con persona, Judge rubric, Orchestrator system prompts. |

---

## 1. Pro persona (`prompts/personas/pro_persona.md`)
See file. Drives the Pro agent's `system` prompt. Persona = evidence-aggressive theist debater.

## 2. Con persona (`prompts/personas/con_persona.md`)
See file. Drives the Con agent's `system` prompt. Persona = rhetorical-skeptic atheist debater.

## 3. Judge rubric (`prompts/judge_rubric.md`)
See file. Drives the Judge's `system` prompt. Enforces strict JSON verdict format with no ties.

## 4. Orchestrator system prompts (in code: `services/debate_orchestrator.py`)

### 4.1 Opening prompt to Pro (round 1)
```
The debate topic is: "{topic}".
You speak FIRST and argue the PRO side.
This is your opening statement (max {opening_max_words} words). Use the web_search tool at
least once. Cite each claim. Reply with the argument text only.
```

### 4.2 Counter prompt to Con / Pro (rounds ≥ 1)
```
The debate topic is: "{topic}".
Round {round} of {total_rounds}.
Your opponent just said:
---
{opponent_last_message}
---
Rebut their specific points and advance your own. Max {ping_max_words} words. Use web_search at
least once. Cite each claim. Reply with the argument text only.
```

### 4.3 Judge invocation prompt
```
Topic: "{topic}".
Below is the full transcript of a {pings}-ping debate between Pro and Con.
Score each side on the rubric and declare a winner. NEVER tie — apply the tiebreak order.
Reply with the JSON object specified in your system instructions, and nothing else.

=== TRANSCRIPT ===
{transcript}
=== END TRANSCRIPT ===
```

---

## Rationale notes

- We pass the **full transcript** to the Judge (not just the last ping) because rebuttal quality
  and internal consistency cannot be scored from a single message.
- We forbid markdown / commentary in agent replies so the wire protocol stays parseable.
- We require *at least one* citation per ping, not exactly one, so an agent can over-cite
  without being penalised.

## Previous versions
*(none yet — current is v1.00)*
