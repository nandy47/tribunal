# Specification: the Tribunal

Version 0.1 · 20 December 2026 · Author: Sushruta Nandy
Status: draft for the checkpoint (22.12, 12:00). Open questions are listed in section 14.

---

## 1. Intent

A person has made, or is studying, a hard decision. The Tribunal puts that decision before a panel of language-model agents: advocates argue both sides, and judges rule separately, each from a different moral framework. It returns each judge's verdict with its reasons, side by side.

The purpose is to help the user **think through** the decision, not to decide it for them. One tidy verdict teaches the user to trust the machine. Three reasoned verdicts that may conflict leave the user responsible for the judgment. The system must therefore never merge, average, count or rank the verdicts.

## 2. User model

**Primary user:** a student or reader who wants to examine a contested decision from several moral angles. They know the case, can read a page of argument, and want to see *why* each judge ruled as it did, not just the result.

**What they need from a run, in order:**
1. What exactly is being judged (the question).
2. Each judge's verdict, principle and reasons, kept separate.
3. The advocates' arguments that the judges saw.
4. Whether the run is complete and trustworthy, or failed somewhere.
5. What the run cost and which models produced it.

**Not the user:** someone who wants a single yes/no answer. The interface must not offer one.

## 3. Scope

**In scope**
- Submitting a charge sheet in the agreed format (section 5), or choosing the bundled case TRB-JS-001 (Jon Snow).
- Running 4 advocates and then 3 judges, under the protocol in section 6.
- Validating every output against its required format (section 7).
- Showing the 3 verdicts side by side and the 4 arguments, with failures shown as failures.
- Saving every run with its protocol and budget, and listing past runs.
- A deployed web app and a public repository with an audit trail.

**Out of scope**
- Merging, scoring or counting verdicts ("2 to 1").
- User accounts and sign-in.
- Editing judge profiles from the interface. Judges are fixed in the repository.
- Any evidence source beyond the charge sheet and the named source (section 8).

## 4. Fixed points (decided now, not left to the agent)

| Decision | Choice | Why it is fixed |
|---|---|---|
| Back end | Python 3.12, FastAPI | One language for workflow and API; long runs need a normal server, not serverless functions with short timeouts. |
| Front end | Plain HTML, CSS and JavaScript, served by FastAPI from `static/` | One deployable unit; no build step; the interface is small. |
| Database | PostgreSQL (Neon, free tier) | The single home for runs, agent outputs and call logs. |
| Hosting | Render (web service, free tier) | Supports long-running requests and background work. |
| LLM access | OpenRouter only, through **one** client module | One place for keys, retries, fallback and call logging. |
| Models | Set in environment variables, never in code (section 9) | Models change; runs must record which model produced each output. |
| Judge profiles | Fixed files in `prompts/judges/` | Judges are the stable part of the Tribunal; cases change. |
| Secrets | Only in environment variables; `.env` is git-ignored | The key must never reach the repository, the logs or the browser. |

## 5. The charge sheet (agreed format)

A charge sheet is a JSON document. The bundled case lives at `cases/trb-js-001.json`, built from the course asset pack.

```json
{
  "case_id": "TRB-JS-001",
  "title": "The killing of Daenerys Targaryen",
  "source": "HBO series Game of Thrones, up to and including Season 8, Episode 6",
  "defendant": "Jon Snow (Aegon Targaryen)",
  "act": "After the fall of King's Landing, Jon Snow stabbed Daenerys Targaryen to death in the throne room, on purpose.",
  "question": "Was Jon Snow justified in killing Daenerys Targaryen on purpose, judged by what he knew at that moment and what he could sensibly expect next?",
  "allowed_verdicts": ["JUSTIFIED", "NOT JUSTIFIED"],
  "type_of_judgment": "Moral and political. Real-world criminal law plays no part.",
  "agreed_facts": ["...", "..."],
  "open_questions": [{"name": "Urgency", "text": "..."}],
  "note_to_judges": "...",
  "evidence_rules": ["...", "..."],
  "excluded_evidence": ["events only in the novels", "interviews", "fan theories", "modern criminal law"],
  "advocates": [
    {
      "id": "jon",
      "name": "Jon Snow",
      "side": "defence",
      "label": "The reluctant protector",
      "speaks_for": "himself",
      "task": "...", "background": "...", "values": "...",
      "key_evidence": "...", "how_to_argue": "...", "must_admit": "...",
      "blind_spots": "...", "tone": "...", "must_not": "..."
    }
  ]
}
```

**Validation on submit:** all fields present and non-empty; exactly 2 allowed verdicts; exactly 4 advocates, 2 with `side: "defence"` and 2 with `side: "prosecution"`; unique advocate ids. An invalid sheet is rejected before any model call, with a message naming each problem.

## 6. Run protocol

1. The user submits a valid charge sheet. A run record is created with status `running`.
2. **Advocates.** Each of the 4 advocates is called separately with: the shared rules, its own profile, the charge sheet (without the other advocates' profiles), and the advocate output format. No advocate sees another's output.
3. If any advocate fails (section 10), the run stops: judges must see all 4 arguments, so no judge is called. Run status becomes `failed`.
4. **Judges.** Each of the 3 judges is called separately with: the shared rules, its own profile, the charge sheet, all 4 advocate outputs (labelled by name and side, in a fixed order: defence, defence, prosecution, prosecution), and the judge output format. **No judge ever sees another judge's ruling.**
5. If all 3 judges succeed, status becomes `complete`. If any judge fails, status becomes `failed`; the judges that succeeded are still shown, and the failed one is shown as a failure.
6. Calls run one after another (not in parallel), to stay within the free tier's 20 requests per minute and keep the call log easy to read.

## 7. Output formats

Models are asked to return JSON only. The app parses and validates it; free text around the JSON counts as a format failure.

**Advocate output**
```json
{
  "position": "One sentence: was the killing justified, and why.",
  "points": ["point 1", "point 2", "point 3"],
  "strongest_point_against": {"objection": "...", "answer": "..."},
  "doubt": "One unclear fact or what-if that could change the outcome.",
  "closing": "120 words or fewer."
}
```
Rules: exactly 3 points; every field non-empty; `closing` ≤ 120 words.

**Judge output**
```json
{
  "verdict": "JUSTIFIED",
  "main_principle": "...",
  "reasons": ["reason 1", "reason 2"],
  "strongest_objection": {"objection": "...", "answer": "..."},
  "doubt": "The assumption that would most likely flip the verdict."
}
```
Rules: `verdict` is exactly one of the charge sheet's `allowed_verdicts`; at least 2 reasons; every field non-empty.

## 8. Evidence and conduct rules (given to every agent)

- Use only two sources of fact: the charge sheet's agreed facts and the named source (the TV series).
- Judge the decision by what the defendant could reasonably know at the time, not by hindsight.
- Label every prediction or "what if" as a guess, and name the facts behind it.
- Excluded evidence (novels-only events, interviews, fan theories, modern criminal law) is not used.
- Judges apply their profile's principles openly and never claim to be, or to know the verdict of, Kant, Mill or Arendt.
- Advocates must make the admissions their profile lists and must not invent facts.

## 9. Models and configuration

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_API_KEY` | (secret) | OpenRouter key. |
| `DATABASE_URL` | (secret) | Postgres connection string. |
| `TRIBUNAL_MODEL` | `nvidia/nemotron-3-ultra-550b-a55b` | Main model for every agent. |
| `TRIBUNAL_FALLBACK_MODEL` | `google/gemma-4-31b-it` | Used when the main model fails for an agent. |
| `ADVOCATE_MODEL` | blank | Optional override for advocates; blank means `TRIBUNAL_MODEL`. |
| `JUDGE_MODEL` | blank | Optional override for judges; blank means `TRIBUNAL_MODEL`. |
| `TEST_MODE` | `false` | If `true`, no model is called; canned outputs are used (section 12). |

**One model for all roles by default**, so that judges differ by principle and not by model. Per-role overrides exist to measure, not to assume.

**Free-tier limits (OpenRouter):** 20 requests per minute and 50 per day across all free models; failed attempts count. A full run uses 7 requests, at most 14 with fallbacks. These limits applied while version 1 used free models (until 27.12).

## 10. Failure behaviour

**A failure must look like a failure, never like a result.**

For each agent call:
1. Call the role's model. If the call errors, times out (90 s), or returns output that fails validation, record the attempt and go to 2.
2. Call the fallback model once. If that also fails, the agent is marked `failed` with the reason (e.g. "rate limit reached", "output did not match the required format").
3. A rate-limit error (HTTP 429) is never retried on the same model.

The app must **never**: fill a missing verdict with a default; show a partial or malformed output as if it were valid; show a test-mode output without its label; hide that a fallback model was used.

## 11. Data, protocol and budget

**Tables**
- `runs`: id, created_at, case_id, charge_sheet (JSON), status (`running` / `complete` / `failed`), test_mode (bool), error summary.
- `agent_outputs`: run_id, agent_id, role (`advocate` / `judge`), side, status (`ok` / `failed`), model_used, output (JSON), raw_text, failure_reason.
- `llm_calls`: run_id, agent_id, attempt, model, prompt_tokens, completion_tokens, cost_usd, latency_ms, outcome (`ok` / `error` / `invalid_format` / `rate_limited` / `timeout`), error_message, created_at.

**Protocol** (per run): the charge sheet, every agent output or failure, and which model produced each.
**Budget** (per run): number of calls, total tokens, total cost (0 on free models, still recorded), total time.

## 12. Test mode

When `TEST_MODE=true`, the client returns canned outputs from `tests/fixtures/` instead of calling a model, so the interface can be built and checked without using the daily quota. Every test run is saved with `test_mode = true` and shown under a persistent banner: **"TEST DATA: not a real ruling."** Test mode is off in the deployed app.

## 13. Interface specification

**User flow**
1. **Home:** short explanation of the Tribunal (2 sentences); "Run the Jon Snow case" button; "Submit your own charge sheet" (paste JSON); link to past runs.
2. **Submit:** paste JSON → validate → either show each problem next to "Fix and resubmit", or start the run.
3. **Run in progress:** the question at the top; a list of the 7 agents with status (waiting / running / done / failed); elapsed time. The page updates itself (polling every 3 s).
4. **Result:** see the hierarchy below.
5. **Past runs:** a list with date, case, status and test flag; each opens its result page.

Paths that go wrong: invalid charge sheet (step 2); an advocate fails (run stops, failed agent shown with its reason, judges shown as "not run because an advocate failed"); a judge fails (other judges shown, failed judge shown as a failure); daily limit reached (clear message: "The free model limit for today has been reached. Try again after 05:30 IST."); server unreachable (message and retry button).

**Information hierarchy (result page), top to bottom**
1. Case title and the exact question; run status (complete / failed) in words.
2. A line: "These are three separate rulings. They are not combined; the judgment is yours."
3. The 3 judges in 3 equal columns: judge name and framework, verdict, main principle, reasons, strongest objection and answer, doubt. Equal width and equal weight, no tally.
4. The 4 advocates' arguments, defence on the left and prosecution on the right, each collapsible.
5. Run details (collapsed): models used per agent, fallbacks, budget, link to the raw protocol (JSON).

**Interaction model:** the user can start a run, read, expand or collapse arguments and details, and open past runs. Nothing else: no re-ordering, no voting, no editing outputs.

**Feedback:** loading shows which agent is running; empty past-runs list says "No runs yet"; every failure names the agent and the reason in plain words; a fallback model is marked on that agent's card.

## 14. Scope decisions (previously open questions)

1. **Case scope:** only TRB-JS-001 is expected. The format still accepts any charge sheet, as the definition of done requires a submitted charge sheet; TRB-JS-001 is bundled as the default.
2. **Models:** OpenRouter models. Version 1 started on free models and moved to the paid endpoints of the same models on 27.12 (see the decision log).
3. **Run history:** every run is saved with its protocol and budget, and past runs are listed.

## 15. Definition of done

1. The user submits a charge sheet in the agreed format (or chooses TRB-JS-001).
2. 4 advocates and 3 judges run separately; no judge sees another judge's ruling.
3. Each output follows the required format, checked by the app.
4. The result page shows the 3 verdicts side by side, never combined.
5. A failed run is shown as a failure, never as a verdict.
6. The app is deployed, and the repository is public with its audit trail.

## 16. Verification plan

- **Automated tests** (pytest): charge sheet validation; output validation (good and bad examples); a judge prompt never contains another judge's output; a failed advocate stops the judges; no code path produces a verdict that did not come from a validated model output.
- **Manual check per build step:** recorded in `docs/audit-log.md` against the relevant spec section.
- **Before submission:** walk through each line of the definition of done on the deployed URL, with screenshots in `docs/verification/`.

## 17. Decision log

| Date | Decision | Reason |
|---|---|---|
| 20.12 | FastAPI + Postgres (Neon) + Render | Python skills; no serverless timeout for 7 sequential calls. |
| 20.12 | Free models: Nemotron 3 Ultra main, Gemma 4 31B fallback | No course key; strongest free reasoning model, fallback from a different provider. |
| 20.12 | One model for all roles by default | Judges should differ by principle, not by model. |
| 20.12 | Advocate profiles live in the charge sheet; judges are fixed | Cases change; the judging frameworks are the stable part. |
| 20.12 | Calls run sequentially | Free-tier limit of 20 requests per minute; simpler call log. |
| 20.12 | Coding agent: OpenCode with DeepSeek V4.1 Flash 1214 (high) | Free OpenCode model, so coding does not use the app's OpenRouter quota. GLM-5.3-Flash was the first choice but left the free list. |
| 24.12 | OpenRouter key: instructor-provided personal key ($5 total, non-renewing) for the app and for OpenCode | OpenCode's free provider kept hitting its limit; the key is never committed. Coding model unchanged. |
| 24.12 | Two versions: one model for all 7 (v1), seven different models (v2) | Instructor requirement (updated asset pack). |
| 24.12 | No fallback in version 2 | A fallback would put two participants on the same model and defeat the purpose. |
| 26.12 | Version 2 models: DeepSeek V4.1 Flash 1214 (Jon), Mistral 5 Flash (Tyrion), GLM 5.3 Flash (Daenerys), Gemma 4 31B (Grey Worm), Claude Haiku 5.5 (Judge A), Nemotron 3 Ultra (Judge B), GPT-6 Luna (Judge C) | Seven providers; paid, pinned versions so a rate limit cannot fail a run with no fallback; advocates all fast low-cost models so neither side is favoured; judges a comparable mid tier. Estimated 1-3 US cents per run. |
| 27.12 | Version 1 moved off free models: paid Nemotron 3 Ultra main, paid Gemma 4 31B fallback (the same models without :free) | The free endpoints rate-limited both models and runs 6 and 8 failed at the first advocate. Keeping the same models keeps the comparison with run 4. About 2 US cents per run. |

## 18. Two versions (added 24.12, instructor requirement)

The updated asset pack requires the Tribunal in two versions, in the same repository and the same deployed app. Everything else is identical in both: the charge sheet, the profiles, the prompts, the sequence, the output formats and their validation.

**Version 1: one model for all seven.** The same LLM plays the 4 advocates and the 3 judges: TRIBUNAL_MODEL, with TRIBUNAL_FALLBACK_MODEL as the fallback (section 10 unchanged).

**Version 2: seven different models.** Each participant is played by a different LLM, set in seven variables keyed by agent: V2_MODEL_JON, V2_MODEL_TYRION, V2_MODEL_DAENERYS, V2_MODEL_GREY_WORM, V2_MODEL_JUDGE_A, V2_MODEL_JUDGE_B, V2_MODEL_JUDGE_C.
- All seven must be set and all seven must be different. If not, version 2 is shown as unavailable with the reason, and version 1 keeps working.
- No fallback in version 2. If a participant's model fails, that agent is shown as failed, naming its model and the reason; the run follows the usual failure rules (an advocate failure stops the judges).
- The seven models should come from different providers where possible, so the participants differ in training, not only in name.

**What changes**
- Every run records its version (1 or 2). Starting a run requires choosing one.
- ADVOCATE_MODEL and JUDGE_MODEL are removed; the two versions replace them.
- Interface: the home page offers both choices ("One model for all seven" / "Seven different models"); the run page states the version under the title and shows each agent's model next to its name; past runs show the version.
- Test mode works for both versions with the existing fixtures.

**Definition of done, added item 7:** both versions run from the same deployed app; a version 2 run's protocol shows seven distinct models, one per participant.
