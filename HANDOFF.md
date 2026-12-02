# Start here — paste into Claude Code

## Set up (once)
1. Unzip `forex-research.tar.gz` into the folder you want (it holds the git repo, already on branch `plan1-research-core`).
2. Open a terminal in `forex-research/`. Check: `python --version` is 3.11+ (3.13 used so far). Then `pip install pandas numpy scipy pyyaml pytest`.
3. Run `pytest -q`. Expect `6 passed`.
4. Edit CLAUDE.md §8 yourself so the numbers match the override note at the top (1% / 3% / 2%).
5. Optional: install the Superpowers plugin in Claude Code so the plan can run with a fresh helper + reviewer per task.
6. Run `claude` in that folder and paste the prompt below.

## Prompt to paste

```
Read CLAUDE.md, STATE.md and docs/superpowers/plans/2026-12-02-research-core-foundation.md.
Then read docs/superpowers/plans/rulings.md — these rulings settle gaps in the plan and win over the plan text.

Task 1 is DONE (commit 4f5c21c, reviewed and approved). Continue from Task 2.

If the superpowers plugin is installed, use superpowers:subagent-driven-development
(fresh implementer per task, a reviewer after each, sonnet for implementers and reviewers,
opus for the final whole-branch review). Otherwise use superpowers:executing-plans, or work
task by task yourself with TDD: failing test first, show RED, implement, show GREEN, commit.

Hard stops:
- After Task 7 (risk module): show me src/fxr/risk/ and the test output, and WAIT for my
  approval before going on. After I approve, those files are read-only (CLAUDE.md rule 2).
- Never install packages, call external APIs, or touch broker accounts without asking me.
- Report each task with real pytest output. Never claim something passes without running it.
```
