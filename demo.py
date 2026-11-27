#!/usr/bin/env python3
"""Run the sensor example or check the same profiles with Flagsmith."""
import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / ".agents" / "skills" / "rehearse-flag-rollout"


def check(options):
    result = subprocess.run([sys.executable, str(SKILL / "scripts" / "rehearse.py"), *options])
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="read from the configured Flagsmith environment")
    parser.add_argument("--receipt", metavar="PATH", help="write the live evaluation to this JSON file")
    parser.add_argument("--save-dir", type=Path, help="save the two local receipts in this folder")
    args = parser.parse_args()
    if args.live:
        if args.save_dir:
            parser.error("use --receipt for a live evaluation")
        options = ["--live"]
        if args.receipt:
            options.extend(["--receipt", args.receipt])
        return check(options)
    if args.receipt:
        parser.error("use --save-dir to save both stages of the rehearsal")
    if args.save_dir:
        args.save_dir.mkdir(parents=True, exist_ok=True)
    common = ["--fixture", str(SKILL / "assets" / "pilot-first.json")]
    print("1. Evaluate the original priority", flush=True)
    before = ["--receipt", str(args.save_dir / "before.json")] if args.save_dir else []
    status = check(common + before)
    if status != 1:
        print("The sample baseline must reproduce a mismatch. Check the receipt.", file=sys.stderr)
        return 2
    print("\n2. Preview low-battery first using the same six profiles", flush=True)
    after = ["--receipt", str(args.save_dir / "after.json")] if args.save_dir else []
    return check(common + ["--first", "low-battery"] + after)


if __name__ == "__main__":
    sys.exit(main())
