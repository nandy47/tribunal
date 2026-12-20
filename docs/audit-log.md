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
