# Sensor Rollout Check

**Toggle Wars · Track 4 · Flagsmith Agent Skills**

## Project description

Should a weather sensor in a fast-reporting pilot still send updates every five seconds when it has only 20% battery? Sensor Rollout Check gives a coding agent six examples of what the devices should do. It uses the Flagsmith CLI to ask what each device would actually receive, identifies conflicting rules, and repeats the checks after a proposed fix.

The original rule order failed for two devices. At 20% battery it would produce 720 reports in an hour, when the policy calls for 60. Giving the low-battery rule first priority fixed both cases, while the healthy pilot still reported every five seconds. The demo uses the official CLI and evaluation engine locally with simulated devices. Full receipts are included. The two console responses together use 164 tokens with `o200k_base`.

## Three questions to practice

1. **What is a feature flag here?** It's a named setting called `report_interval_s`. Each sensor gets a number of seconds to wait between updates. A flag lets the operator change that setting without installing new sensor software.
2. **Why test 19%, 20% and 21%?** The policy switches at 20%. Testing just below, exactly at and just above that point checks the boundary. Testing both pilot and standard devices also checks what happens when two rules match one device.
3. **What does the AI do?** It reads the policy, runs the checks, uses an affected device to explain its decision, and verifies the proposed change. Python compares each observed interval with the expected one. Flagsmith decides which flag value the device gets. A person approves any change in a connected environment.

To see it yourself on Windows, open Terminal in the extracted project folder and run `py -3 demo.py`. The [README](README.md) gives the Ubuntu command and the steps for reproducing the recorded Flagsmith run.
