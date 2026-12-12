# TODO

## Reduce cloud (Gemini lead) token use on long tasks
Estimated effect: roughly half the lead's usage or less on long jobs (to be measured before/after on the same test task).

- [ ] **Short worker reports.** `run_worker` returns a compact summary (files changed / `git diff --stat`, test result, worker's final message) instead of the full transcript (up to 12k chars). Lead can ask for details.
- [ ] **Worker self-verifies.** Each task includes a verification command; the worker runs it and fixes its own failures (a few tries) before reporting. The lead only spot-checks (`git diff --stat`, one final test run) instead of re-reading files.
- [ ] **Medium-sized tasks.** Fewer lead↔worker round trips; each lead turn re-sends the whole conversation.
- [ ] **Plan file for long jobs.** Lead keeps progress in `PLAN.md` and starts a fresh session per milestone, so context doesn't keep growing.
- [ ] **Thinking level.** Default the lead to `medium`; use `high`/`xhigh` only for planning.
- [ ] **Measure.** Run the same lead→worker test before and after; compare `agy usage`.

## Notes
- Small jobs: use `opencode` directly with the local model, which costs zero cloud tokens.
- Hard steps (subtle bugs, big refactors) may be cheaper for the lead to do itself than to retry with the worker.
