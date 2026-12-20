# Audit log

One entry per agent run, newest at the bottom. Each entry links intent, specification, the agent's work and its verification.

Template:

```
## YYYY-MM-DD HH:MM · <short title>
- Intent: what this step is for (spec section)
- Commit before run: <hash>
- Prompt to OpenCode: <summary, or link to docs/plans/NNN-*.md>
- Plan approved: yes / changed (how)
- Result: what changed (files)
- Verification: tests run, manual checks, what was not checked
- Commit after run: <hash>
```

---

## 2026-12-20 · Project setup (no agent run)
- Intent: start the repository and audit trail on day one.
- Result: README, .gitignore (keeps .env out), .env.example with model config, AGENTS.md, docs/spec.md v0.1.
- Decisions: see docs/spec.md, section 17.
- Verification: `git status` shows .env untracked; repository is public and contains no secrets.
