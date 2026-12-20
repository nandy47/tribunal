# Audit log

One entry per agent run, newest at the bottom. Each entry links intent, specification, the agent's work and its verification.

Template:

    ## YYYY-MM-DD HH:MM · <short title>
    - Intent: what this step is for (spec section)
    - Commit before run: <hash>
    - Prompt to OpenCode: <summary, or link to docs/plans/NNN-*.md>
    - Plan approved: yes / changed (how)
    - Result: what changed (files)
    - Verification: tests run, manual checks, what was not checked
    - Commit after run: <hash>

---

## 2026-12-20 · Project setup (no agent run)
- Intent: start the repository, the specification and the audit trail before any agent run.
- Commits:
  - 968855d Set up repository: README, .gitignore, .env.example, context file and spec stubs
  - 961b59e Add model config: Nemotron 3 Ultra (main), Gemma 4 31B (fallback), optional per-role overrides
  - db43438 Write specification v0.1, context file and audit log
  - 31d2f9c Rewrite README for readers; keep course asset pack local and git-ignored
- Result: README, .gitignore (keeps .env and source/ out), .env.example with model config, AGENTS.md, docs/spec.md v0.1, this log.
- Decisions: see docs/spec.md section 17. The course asset pack is kept in source/ locally and not published; cases/trb-js-001.json will hold the content the app needs.
- Verification: git status shows .env and source/ untracked; the public repository contains no secrets.

---

## 2026-12-20 21:24 · Create the TRB-JS-001 charge sheet
- Intent: create the bundled charge sheet for case TRB-JS-001 in the agreed format (spec sections 3 and 5), copied word for word from the course asset pack.
- Commit before run: e10b5ec
- Prompt to OpenCode: [docs/plans/001-charge-sheet.md](plans/001-charge-sheet.md)
- Plan approved: yes, with six recorded decisions (asset-pack wording for content, section 5 for format; omit `deceased`; split the excluded-evidence sentence; ids `jon`, `tyrion`, `daenerys`, `grey-worm`; lowercase `defence`/`prosecution`; label and `speaks_for` from the profile subtitles).
- Result: created `cases/trb-js-001.json` (case fields, 8 agreed facts, 6 open questions, note to judges, 6 evidence rules, 4 excluded-evidence items, 4 advocate profiles; no judge profiles) and `docs/plans/001-charge-sheet.md`.
- Verification (engineer): script check: JSON parses; 8 agreed facts, 6 open questions, 6 evidence rules, 4 advocates (2 defence, 2 prosecution); no empty advocate fields; 0 long strings not found verbatim in source/asset-pack.md. Coding model: DeepSeek V4.1 Flash 1214 (high).
- Commit after run: 06676c7
