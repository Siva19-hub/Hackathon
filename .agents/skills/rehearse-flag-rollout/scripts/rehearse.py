#!/usr/bin/env python3
"""Evaluate expected reporting intervals for synthetic device profiles."""
import argparse
import json
import operator
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets"
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")


class CheckError(Exception):
    """Input, configuration or evaluation errors which make a result incomplete."""


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as exc:
        raise CheckError(f"Cannot read JSON from {path}: {exc}") from exc


def object_value(value, label):
    if not isinstance(value, dict):
        raise CheckError(f"{label} must be a JSON object.")
    return value


def name(value, label):
    if not isinstance(value, str) or not NAME.fullmatch(value):
        raise CheckError(f"{label} must be a short identifier starting with a letter or digit.")
    return value


def seconds(value):
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,9}", value):
        value = int(value)
    if type(value) is not int or not 1 <= value <= 999_999_999:
        raise CheckError("Reporting intervals must be positive integer seconds.")
    return value


def trait_value(value):
    if type(value) in (int, bool):
        return json.dumps(value)
    if isinstance(value, str) and value and len(value) <= 200 and value.isprintable():
        return value
    raise CheckError("Use a non-empty string, integer or boolean for a trait.")


def load_contract(path):
    data = object_value(read_json(path), "Contract")
    name(data.get("feature"), "Feature name")
    cases = data.get("cases")
    if not isinstance(cases, list) or not cases:
        raise CheckError("The contract needs at least one device profile.")
    seen = set()
    for case in cases:
        object_value(case, "Profile")
        identifier = name(case.get("id"), "Device ID")
        if identifier in seen:
            raise CheckError(f"Duplicate device ID '{identifier}'.")
        seen.add(identifier)
        case["expected_seconds"] = seconds(case.get("expected_seconds"))
        for key, value in object_value(case.get("traits"), "Device traits").items():
            name(key, "Trait name")
            trait_value(value)
    return data


def fixture_reader(path, feature, first=None):
    rules = object_value(read_json(path), "Fixture")
    if rules.get("feature") != feature:
        raise CheckError("The fixture and the contract must use the same feature.")
    default = seconds(rules.get("default_seconds"))
    segments = rules.get("segments")
    if not isinstance(segments, list):
        raise CheckError("The fixture needs an ordered segment list.")
    names = []
    for rule in segments:
        object_value(rule, "Segment")
        names.append(name(rule.get("name"), "Segment name"))
        name(rule.get("trait"), "Segment trait")
        seconds(rule.get("seconds"))
        if rule.get("operator") == "eq":
            trait_value(rule.get("value"))
        elif rule.get("operator") != "lte" or type(rule.get("value")) is not int:
            raise CheckError("Fixture operators are eq and integer lte.")
    if len(set(names)) != len(names):
        raise CheckError("Each fixture segment needs a unique name.")
    if first:
        if first not in names:
            raise CheckError(f"Unknown segment '{first}'.")
        segments = sorted(segments, key=lambda rule: rule["name"] != first)

    def evaluate(case):
        for rule in segments:
            actual = case["traits"].get(rule["trait"])
            target = rule["value"]
            match = operator.eq if rule["operator"] == "eq" else operator.le
            if type(actual) is type(target) and match(actual, target):
                return seconds(rule["seconds"]), rule["name"]
        return default, "default"

    return evaluate, [rule["name"] for rule in segments]


def cli_interval(feature, case):
    command = ["flagsmith", "evaluate", feature, "--identity", case["id"]]
    for key, value in sorted(case["traits"].items()):
        command.extend(["--trait", f"{key}={trait_value(value)}"])
    command.extend(["--json", "--no-input"])
    try:
        response = subprocess.run(command, capture_output=True, text=True, timeout=20,
                                  encoding="utf-8")
    except FileNotFoundError as exc:
        raise CheckError("Install the official Flagsmith CLI and make it available on PATH.") from exc
    except (OSError, subprocess.TimeoutExpired, UnicodeError) as exc:
        raise CheckError("The Flagsmith CLI did not return a readable result in time.") from exc
    if response.returncode:
        raise CheckError(f"Flagsmith CLI exited {response.returncode}. Check the selected environment and feature.")
    try:
        state = json.loads(response.stdout)
    except ValueError as exc:
        raise CheckError("Flagsmith CLI returned invalid JSON.") from exc
    object_value(state, "Resolved flag")
    if type(state.get("enabled")) is not bool:
        raise CheckError("The resolved flag is missing its enabled state.")
    reason = state.get("reason")
    if not isinstance(reason, str):
        reason = None
    if not state["enabled"]:
        return None, reason
    return seconds(state.get("value", state.get("feature_state_value"))), reason


def run_check(contract, evaluate, source, order=None):
    rows = []
    errors = []
    for case in contract["cases"]:
        try:
            actual, reason = evaluate(case)
        except CheckError as exc:
            errors.append({"id": case["id"], "message": str(exc)})
            break
        expected = case["expected_seconds"]
        row = {"id": case["id"], "traits": case["traits"], "expected_seconds": expected,
               "observed_seconds": actual, "pass": actual == expected}
        if reason is not None:
            field = "matched_fixture_rule" if source == "local-fixture" else "evaluation_reason"
            row[field] = reason
        rows.append(row)
    passed = sum(row["pass"] for row in rows)
    status = "INCOMPLETE" if errors else ("PASS" if passed == len(rows) else "MISMATCH")
    report = {"source": source, "feature": contract["feature"], "status": status,
              "planned": len(contract["cases"]), "checked": len(rows), "passed": passed,
              "mismatches": len(rows) - passed, "profiles": rows, "errors": errors}
    if order is not None:
        report["fixture_order"] = order
    return report


def brief(report):
    lines = [f"{report['status']} | {report['source']} | {report['feature']}",
             f"{report['passed']}/{report['planned']} passed | {report['checked']} checked | "
             f"{report['mismatches']} mismatches"]
    if "fixture_order" in report:
        lines.append("Rule order: " + " > ".join(report["fixture_order"]))
    for row in report["profiles"]:
        if row["pass"]:
            continue
        expected = row["expected_seconds"]
        actual = row["observed_seconds"]
        if actual is None:
            detail = "flag disabled"
        else:
            detail = f"observed {actual}s ({3600 / actual:g} vs {3600 / expected:g} reports/hour)"
        lines.append(f"{row['id']}: expected {expected}s, {detail}")
    lines.extend(f"{e['id']}: {e['message']}" for e in report["errors"])
    return "\n".join(lines)


def save_receipt(path, report):
    # A reader sees either the complete old receipt or the complete new one.
    dest = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=dest.parent, delete=False, encoding="utf-8") as out:
            temporary = Path(out.name)
            json.dump(report, out, indent=2, ensure_ascii=False)
            out.write("\n")
        os.replace(temporary, dest)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contract", type=Path, default=ASSETS / "sensors.json")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--live", action="store_true", help="use the official Flagsmith CLI in the current context")
    source.add_argument("--fixture", type=Path, help="use a local ordered-rule fixture")
    parser.add_argument("--first", metavar="SEGMENT", help="preview an alternative fixture order in memory")
    parser.add_argument("--receipt", type=Path, help="write detailed JSON evidence")
    args = parser.parse_args(argv)
    if args.live and args.first:
        parser.error("--first is only available with --fixture")
    inputs = [args.contract] + ([args.fixture] if args.fixture else [])
    if args.receipt and any(args.receipt.resolve() == path.resolve() for path in inputs):
        parser.error("use a separate receipt path")
    try:
        contract = load_contract(args.contract)
        feature = contract["feature"]
        if args.live:
            report = run_check(contract, lambda case: cli_interval(feature, case), "flagsmith-cli")
        else:
            evaluate, order = fixture_reader(args.fixture, feature, args.first)
            report = run_check(contract, evaluate, "local-fixture", order)
        if args.receipt:
            save_receipt(args.receipt, report)
        print(brief(report))
        return {"PASS": 0, "MISMATCH": 1, "INCOMPLETE": 2}[report["status"]]
    except (CheckError, OSError, ValueError) as exc:
        print(f"INCOMPLETE | {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
