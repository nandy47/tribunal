# The Tribunal

The Tribunal puts a hard decision before a panel of language-model agents. Four advocates argue the case, two for and two against. Three judges then rule on it separately, each from a different moral framework. Their verdicts and reasons are shown side by side and are never combined, so the final judgment stays with you.

The bundled case, **TRB-JS-001**, asks whether Jon Snow was justified in killing Daenerys Targaryen at the end of *Game of Thrones*.

> **Status:** specification written, application not yet built. Live app: *link to come*.

## How a run works

1. You submit a charge sheet: the decision, the agreed facts, the question and the four advocates.
2. Each advocate argues separately from the same charge sheet.
3. Each judge reads all four arguments and rules alone. No judge sees another judge's ruling.
   - **Judge A, duty and right:** principles drawn from Kant
   - **Judge B, harm and liberty:** principles drawn from Mill
   - **Judge C, power and responsibility:** principles drawn from Arendt
4. You see the three verdicts with their reasons, the four arguments, and what the run cost. If any step fails, the run shows as failed. It never shows a made-up verdict.

## Run it locally

*Coming with the first build. It will need Python 3.12 and an OpenRouter key.*

```bash
cp .env.example .env      # then add your own keys to .env
```

## Repository guide

| Path | What it is |
|---|---|
| `docs/spec.md` | The specification: what the app must do and why |
| `AGENTS.md` | The context file the coding agent reads before every task |
| `docs/audit-log.md` | A record of every agent run: intent, plan, result and verification |
| `.env.example` | The settings the app needs (the real `.env` is never committed) |

## How it is built

This project is built by directing the open-source coding agent [OpenCode](https://opencode.ai). The specification and context file are written first. Every agent run is committed before and after, and recorded in the audit log. Built for the Agentic Software Engineering course at Plaksha University, December 2026.

Models: free models on [OpenRouter](https://openrouter.ai), with NVIDIA Nemotron 3 Ultra as the main model and Google Gemma 4 31B as the fallback.
