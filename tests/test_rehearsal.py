import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".agents" / "skills" / "rehearse-flag-rollout"
spec = importlib.util.spec_from_file_location("rehearse", SKILL / "scripts" / "rehearse.py")
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
CONTRACT = SKILL / "assets" / "sensors.json"
FIXTURE = SKILL / "assets" / "pilot-first.json"


def run_cli(args):
    stream = io.StringIO()
    with redirect_stdout(stream), redirect_stderr(stream):
        status = app.main(args)
    return status, stream.getvalue()


class RehearsalTests(unittest.TestCase):
    def test_priority_and_boundary_replay_without_editing_fixture(self):
        original = FIXTURE.read_bytes()
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "receipt.json"
            args = ["--fixture", str(FIXTURE), "--receipt", str(report)]
            self.assertEqual(run_cli(args)[0], 1)
            baseline = json.loads(report.read_text())
            self.assertEqual([r["id"] for r in baseline["profiles"] if not r["pass"]],
                             ["pilot-19", "pilot-20"])
            self.assertEqual(run_cli(args + ["--first", "low-battery"])[0], 0)
            fixed = json.loads(report.read_text())
            self.assertEqual([r["observed_seconds"] for r in fixed["profiles"]], [60, 60, 60, 60, 60, 5])
            self.assertEqual(FIXTURE.read_bytes(), original)

    def test_live_adapter_arguments_and_disabled_result(self):
        case = {"id": "pilot-20", "traits": {"ring": "pilot", "battery_pct": 20}}
        result = subprocess.CompletedProcess([], 0, '{"enabled": true, "value": 5}', "")
        with patch.object(app.subprocess, "run", return_value=result) as run:
            self.assertEqual(app.cli_interval("report_interval_s", case), (5, None))
            command = run.call_args.args[0]
            self.assertEqual(command, ["flagsmith", "evaluate", "report_interval_s", "--identity",
                                       "pilot-20", "--trait", "battery_pct=20", "--trait", "ring=pilot",
                                       "--json", "--no-input"])
            result.stdout = '{"enabled": false, "value": 60}'
            self.assertEqual(app.cli_interval("report_interval_s", case), (None, None))

    def test_partial_read_or_malformed_output_never_passes(self):
        good = subprocess.CompletedProcess([], 0, '{"enabled": true, "value": 60}', "")
        malformed = subprocess.CompletedProcess([], 0, '{"value": 60}', "")
        with patch.object(app.subprocess, "run", side_effect=[good, malformed]):
            code, text = run_cli(["--live"])
        self.assertEqual(code, 2)
        self.assertIn("INCOMPLETE", text)
        self.assertIn("1 checked", text)

    def test_duplicate_profiles_and_unknown_previews_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            data = json.loads(CONTRACT.read_text())
            data["cases"][1]["id"] = data["cases"][0]["id"]
            invalid = Path(directory) / "invalid.json"
            invalid.write_text(json.dumps(data))
            self.assertEqual(run_cli(["--fixture", str(FIXTURE), "--contract", str(invalid)])[0], 2)
        self.assertEqual(run_cli(["--fixture", str(FIXTURE), "--first", "unknown"])[0], 2)

    def test_live_never_uses_demo_fallback(self):
        with patch.object(app.subprocess, "run", side_effect=FileNotFoundError):
            code, text = run_cli(["--live"])
        self.assertEqual(code, 2)
        self.assertIn("flagsmith-cli", text)
        self.assertNotIn("local-fixture", text)


if __name__ == "__main__":
    unittest.main()
