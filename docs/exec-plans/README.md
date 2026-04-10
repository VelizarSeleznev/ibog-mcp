# Execution Plans

This directory is a lightweight "what are we doing right now?" mechanism.

## Workflow
- Put the current plan in `docs/exec-plans/active/`.
- Keep it short, checklist-style, and decision-complete.
- When finished, move it to `docs/exec-plans/completed/` and add a short "outcome" section.

## Rule (enforced by default)
`scripts/ci.sh` expects at most one `*.md` plan in `docs/exec-plans/active/`.
Set `ALLOW_MULTIPLE_ACTIVE_PLANS=1` to bypass temporarily.

