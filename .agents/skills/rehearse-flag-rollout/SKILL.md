---
name: rehearse-flag-rollout
description: Check a Flagsmith reporting-interval rollout against expected device behavior. Use for sensor pilot launches, overlapping segment rules, battery thresholds, or requests to prove a rollout fix.
---

# Rehearse a flag rollout

Use `scripts/rehearse.py` relative to this file. A contract lists synthetic device IDs, traits and independently specified expected intervals in seconds. One receipt covers only the tested profiles.

1. Confirm the intended interval policy and boundary. Use `assets/sensors.json` for the included example. For another rollout, write the user's expectations to a new contract using that structure. Include a normal case, overlapping rules, and both sides of a threshold.
2. For an offline rehearsal, run `python3 scripts/rehearse.py --fixture assets/pilot-first.json`. For a configured Flagsmith environment, run `python3 scripts/rehearse.py --live` from the project with the intended CLI context. Add `--contract PATH` when using a different contract. The tool calls `flagsmith evaluate` with transient traits and prints only exceptions. Use `--receipt PATH` to retain the full results.
3. Read the status. Exit 2 means incomplete evidence. Identify the failed check before interpreting it. Exit 1 means a mismatch. Report the device, expected and observed intervals, and the resulting reports per hour. For live data, inspect the feature's override order with `flagsmith flag list --feature FEATURE` if configuration access is available. Distinguish observed behavior from a suspected cause.
4. If priority explains the mismatch, preserve the complete previous order and propose the smallest change. In the fixture, pass `--first SEGMENT` to preview a different priority in memory. For a live write, identify the exact environment and old/new order, get explicit approval, then recheck the old order before running `flagsmith flag reorder FEATURE SEGMENTS...` with every segment. A changed starting order requires a fresh plan. Keep the old order for rollback.
5. Run the same contract after the change. Report both counts, any remaining mismatches, the data source, and whether the change was previewed or actually applied. If the live fix fails, propose restoring the saved order before making another change.
