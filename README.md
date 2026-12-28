# The Tribunal

The Tribunal puts a hard decision before a panel of language-model agents. Four advocates argue the case, two for and two against. Three judges then rule on it separately, each from a different moral framework. Their verdicts and reasons are shown side by side and are never combined, so the final judgment stays with you.

The bundled case, **TRB-JS-001**, asks whether Jon Snow was justified in killing Daenerys Targaryen at the end of *Game of Thrones*.

**Live app:** https://tribunal-unnn.onrender.com

- The app is open to anyone: no sign-in is needed to run a case or browse past runs.
- It runs on Render's free tier, which sleeps after about 15 minutes without visitors. The first visit after that takes 30 to 60 seconds to wake up.
- Real runs are paid from a course OpenRouter key with a hard spending cap. A run costs 1 to 2 US cents. If the cap is ever reached, runs fail and are shown as failures.

## Two versions

The same deployed app runs the case in two ways. You choose the version on the home page.

**Version 1: one model for all seven.** NVIDIA Nemotron 3 Ultra plays all four advocates and all three judges. Google Gemma 4 31B is the fallback if a call fails.

**Version 2: seven different models.** Each participant is played by a model from a different provider. There is no fallback, because a fallback would put two participants on the same model.

| Participant | Model |
|---|---|
| Jon Snow (defence) | DeepSeek V4.1 Flash 1214 |
| Tyrion Lannister (defence) | Mistral 5 Flash |
| Daenerys Targaryen (prosecution) | GLM 5.3 Flash |
| Grey Worm (prosecution) | Gemma 4 31B |
| Judge A, duty and right | Claude Haiku 5.5 |
| Judge B, harm and liberty | Nemotron 3 Ultra |
| Judge C, power and responsibility | GPT-6 Luna |

Version 2 is available only when all seven models are set and all seven are different. Otherwise it shows as unavailable, and version 1 still works. Every result page names the model that played each participant.

## How a run works

1. You choose TRB-JS-001, or submit your own charge sheet in the same format: the decision, the agreed facts, the question and the four advocates. A charge sheet in the wrong format is rejected before any model is called, with a list of what to fix.
2. Each advocate argues separately from the same charge sheet.
3. Each judge reads all four arguments and rules alone. No judge sees another judge's ruling.
   - **Judge A, duty and right:** principles drawn from Kant
   - **Judge B, harm and liberty:** principles drawn from Mill
   - **Judge C, power and responsibility:** principles drawn from Arendt
4. The app checks every output against the required format.
5. You see the three verdicts side by side with their reasons, the four arguments, the models used, and what the run cost. If an advocate fails, the run stops and shows as failed. It never shows a made-up verdict.

## What the comparison showed

Three real runs were compared: run 4 (version 1 on free Nemotron, before two evidence rules were added), run 9 (version 1 on paid Nemotron) and run 7 (version 2). The full write-up is in `docs/audit-log.md`, and the result pages are in `docs/verification/`.

- **The verdicts followed the judges' frameworks, not the models.** All three runs split the same way: Judge A NOT JUSTIFIED, Judge B JUSTIFIED, Judge C NOT JUSTIFIED.
- **Version 2 followed the evidence rules better.** All four version 2 advocates labelled their predictions as guesses and stated no invented numbers.
- **Nemotron broke the evidence rules in both versions.** In run 9 it stated invented scale ("millions", "thousands more would die") and stated predictions as certain. As Judge B in run 7, it again stated a prediction as fact. The rules hold for most models, but not for this one.
- **One model playing every part let a judge echo an advocate.** In run 9, Judge B repeated Jon Snow's strongest objection, answer and doubt word for word.
- **Some models cited the wrong source.** Judge A (Haiku) quoted a line from its own prompt as a concession by the defence, and Grey Worm (Nemotron, run 9) presented his own brief as an agreed fact.

These are recorded as findings. The app's job is to run the protocol faithfully and show what each model said, and the faults above are visible on the result pages for anyone to check.

## Run it locally

You need Python 3.12, a PostgreSQL database (the project uses Neon) and an OpenRouter key.

```bash
git clone https://github.com/nandy47/tribunal.git
cd tribunal
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Then put your own key and database URLs in `.env`. Never commit it. Set `TEST_MODE=true` to run without calling any model: the app then serves canned results, each labelled "TEST DATA: not a real ruling." The commands to start the server and run the tests are in `AGENTS.md`, under Commands.

## Repository guide

| Path | What it is |
|---|---|
| `docs/spec.md` | The specification: what the app must do and why, with a decision log |
| `AGENTS.md` | The context file the coding agent reads before every task |
| `docs/audit-log.md` | A record of every agent run and engineer step: intent, plan, result and verification |
| `docs/plans/` | The plan the coding agent proposed for each run, as approved |
| `docs/verification/` | Result pages and screenshots, including the definition of done check |
| `app/` | The FastAPI back end: one model client, one database module, one config reader |
| `prompts/` | Shared rules, output formats and the three judges' frameworks, kept as files |
| `cases/trb-js-001.json` | The bundled charge sheet |
| `static/` | The front end: plain HTML, CSS and JavaScript, no build step |
| `tests/` | 130 tests, with fixtures for test mode |
| `.env.example` | The settings the app needs (the real `.env` is never committed) |

## How it was built

This project was built by directing the open-source coding agent [OpenCode](https://opencode.ai) in twelve recorded runs, using DeepSeek V4.1 Flash 1214 as the coding model. The specification and context file were written first. Every run followed the same routine: the agent proposed a plan, the plan was reviewed and saved before approval, the agent did the work and drafted its audit entry, and the engineer then verified the work and committed it. Verification included the test suite and mutation checks: one rule was broken on purpose to confirm that a test caught it, and the code was then restored.

The app and the coding agent ran on free OpenRouter models at first. From 24 December both ran on an instructor-provided key with a $5 cap. The whole project, including the coding agent's runs and the real tribunal runs, used about $0.14 of it.

Built for the Agentic Software Engineering course at Plaksha University, December 2026.
