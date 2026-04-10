# Project AGENTS.md (scope: this repo)

This file is the entrypoint context for agents and humans.
It intentionally stays short; details live in `docs/`.

## Repo expectations (docs-first)
- `docs/PROJECT_MAP.md` explains where things live and the intended boundaries.
- `docs/RUNBOOK.md` contains the *exact* run/test/build commands (keep it truthful).
- `docs/ARCHITECTURE.md` documents invariants and "must not break" constraints.

## Do not
- Do not do drive-by refactors unrelated to the task.
- Do not run broad auto-formatting across unrelated files.
- Do not change behavior without updating `docs/RUNBOOK.md`.
- Do not change boundaries/invariants without updating `docs/ARCHITECTURE.md` and `docs/PROJECT_MAP.md`.

## Verification contract
- Local verification entrypoint: `./scripts/verify.sh`
- CI entrypoint: `./scripts/ci.sh`
- Keep both scripts truthful; if they don't match reality, fix the scripts and docs.

## Reference
- OpenAI harness engineering distilled notes: `/Users/velizard/agent-docs/openai-harness-engineering.md`

