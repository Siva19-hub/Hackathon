# Sensor Rollout Check

A coding-agent skill that answers one release question. Will field sensors report at the intended rate when two Flagsmith rules apply to the same device?

A pilot sensor at 20% battery qualifies for fast reporting and for battery conservation. In the example, putting the pilot rule first produces a report every 5 seconds. The release policy calls for 60 seconds. That amounts to 720 reports per hour instead of 60 if the interval holds. Rehearsing both priorities makes the interaction visible before anyone changes a real device.

**Toggle Wars entry · Track 4, Flagsmith Agent Skills.** [Watch the narrated demo](demo.mp4).

## Reproduce the recorded Flagsmith run

The video uses the official Flagsmith CLI v2.0.0 and Python flag engine 11.1.2 with six synthetic sensor profiles. A temporary endpoint on your computer passes each SDK evaluation request to the upstream engine. Its response includes the segment that supplied the interval. This run needs Python 3.10 or newer and the official CLI on your PATH. [CLI installation options](https://github.com/Flagsmith/flagsmith-cli#install).

```sh
python3 -m pip install -r requirements-engine.txt
python3 engine_demo.py --save-dir my-rehearsal
```

The skill calls `flagsmith evaluate` twelve times over the two runs. The console returns the exceptions, while the JSON receipts preserve every observation and its evaluation reason. The two console responses total **164 tokens** with `o200k_base`. Reading both full JSON receipts would take **1,156 tokens**. This measures tool-output text. [Original evaluation](evidence/official/before.json) · [Corrected evaluation](evidence/official/after.json) · [Token measurement](evidence/official/measurement.json).

## Try the no-install practice version

Use Python 3.9 or newer. The offline demo runs with the Python standard library. On Windows, open Terminal in the extracted project folder and run:

```console
py -3 demo.py
```

On Ubuntu, WSL, or macOS:

```console
python3 demo.py
```

The first pass reproduces two failures out of six synthetic devices. The second previews a different rule order in memory and passes all six. The healthy pilot still reports every 5 seconds. To keep the evidence, run `python3 demo.py --save-dir results`.

| Profile | Battery | Policy | Pilot rule first | Low-battery rule first |
|---|---:|---:|---:|---:|
| Standard | 19%, 20%, 21% | 60 s | 60 s | 60 s |
| Pilot | 19%, 20% | 60 s | 5 s | 60 s |
| Pilot | 21% | 5 s | 5 s | 5 s |

## Give the job to a coding agent

Open the project in a coding agent with repository-skill support. The portable skill is in [the skill directory](.agents/skills/rehearse-flag-rollout/SKILL.md). You can also give its path to a coding agent directly.

> Use the rehearse-flag-rollout skill. Can the pilot ship under the supplied sensor policy? Show one device that supports your decision, preview a correction offline, and verify all devices again.

The agent reads a short policy, checks an independent table of expected results, examines only mismatches, and verifies a proposed correction against the same table. The Python helper performs repeatable comparisons. The agent explains the operational consequence and chooses the next check. [Read the independent run](evidence/agent-run.md).

## Run against real Flagsmith

1. Create a disposable Flagsmith project and select its **Development** environment. Create an enabled integer flag named `report_interval_s` with default value **60**.
2. Create a segment named `pilot` whose rule is `ring` equals the string `pilot`. Create another named `low-battery` whose rule is `battery_pct` less than or equal to the number `20`.
3. Under the flag's segment overrides in Development, give `pilot` the enabled integer value **5** and `low-battery` the enabled integer value **60**. Put `pilot` first to reproduce the example.
4. Install the current official Flagsmith CLI. In this project folder, run `flagsmith init` and select the disposable project and Development environment. Check the resolved project and environment with `flagsmith config`. The setup guide uses screenshots. [Flagsmith quick start](https://docs.flagsmith.com/getting-started/quick-start) · [Official CLI](https://docs.flagsmith.com/integrating-with-flagsmith/CLI).
5. Run `python3 demo.py --live --receipt live-before.json`. It calls `flagsmith evaluate` for each synthetic identity, with the identity's traits supplied for that evaluation. Inspect the override order with `flagsmith flag list --feature report_interval_s`. [Evaluation reference](https://flagsmith.github.io/flagsmith-cli/evaluate/) · [Override lookup](https://flagsmith.github.io/flagsmith-cli/flag/list/).
6. For this two-segment Development example, confirm the target and the current order. After the environment owner approves, apply `flagsmith flag reorder report_interval_s low-battery pilot`. Run `python3 demo.py --live --receipt live-after.json` to verify. The reverse order restores the original example if required. For another project, preserve every existing segment in the proposed order. [Reorder reference](https://flagsmith.github.io/flagsmith-cli/flag/reorder/).

The live checker performs transient evaluations. It leaves all writes to the approved operator. A missing CLI, incomplete response, or configuration error returns exit code 2. A policy mismatch returns 1 and a complete pass returns 0. The default demo is explicitly labeled `local-fixture`; production usage and actual hardware battery life have not been measured.

## Reuse the check

Copy [the contract](.agents/skills/rehearse-flag-rollout/assets/sensors.json), change the feature name, device traits and expected positive integer intervals, then run:

```console
python3 .agents/skills/rehearse-flag-rollout/scripts/rehearse.py --live --contract my-sensors.json
```

Use `--receipt PATH` for a full JSON report. The short console response lists mismatches only. [Baseline evidence](evidence/before.json) · [Corrected preview](evidence/after.json).

Run the regression checks with `python3 -m unittest discover -s tests -v`. They cover the threshold, rule overlap, malformed and partial CLI responses, and protection of the offline fixture.
