# Agent-run evidence

An independent coding agent received the skill folder, the two sample data files and this question.

> Can the weather-sensor pilot go ahead under the supplied policy? Rehearse it offline, show me a concrete device on which your decision rests, and verify any proposed correction locally. Only use the provided sample configuration.

The agent ran the following commands in the skill folder.

```sh
python3 scripts/rehearse.py --fixture assets/pilot-first.json
python3 scripts/rehearse.py --fixture assets/pilot-first.json --first low-battery
```

The first command returned exit code 1. The second returned 0. The six observations from each execution are in `before.json` and `after.json`. The agent identified the 20% boundary, held the original rollout, and verified that prioritizing the low-battery rule protects the two affected demo profiles while the healthy pilot at 21% keeps the 5-second interval.

The agent then repeated the task with the official Flagsmith CLI v2.0.0 and flag engine 11.1.2. The recorded demo shows this second run with synthetic devices on localhost. Its two commands were `python3 engine_demo.py --stage before` (exit 1) and `python3 engine_demo.py --stage after` (exit 0). Both evaluations identified the same affected devices. The full receipts contain the reason returned by Flagsmith for each sensor. The agent reported that the release should be held under the original configuration and that putting `low-battery` first passed all six checks locally.

The projected reporting rate assumes that the device maintains its interval for one hour. [Original command output](official/before.txt) · [Corrected command output](official/after.txt).
