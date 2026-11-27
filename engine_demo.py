#!/usr/bin/env python3
"""Exercise the official CLI against the official evaluation engine on localhost."""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from threading import Thread

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / ".agents" / "skills" / "rehearse-flag-rollout"
FIXTURE = SKILL / "assets" / "pilot-first.json"
KEY = "DemoSensor000000000001"


def native_context(rules, corrected):
    """Translate the example configuration. Expected profile results live in a separate file."""
    feature_name = rules["feature"]
    feature = {"key": feature_name, "name": feature_name, "enabled": True,
               "value": rules["default_seconds"]}
    segments = list(rules["segments"])
    if corrected:
        segments.sort(key=lambda rule: rule["name"] != "low-battery")
    result = {"environment": {"key": KEY, "name": "Sensor rehearsal"},
              "features": {feature_name: feature}, "segments": {}}
    operators = {"eq": "EQUAL", "lte": "LESS_THAN_INCLUSIVE"}
    for priority, rule in enumerate(segments):
        segment_name = rule["name"]
        condition = {"property": rule["trait"], "operator": operators[rule["operator"]],
                     "value": str(rule["value"])}
        result["segments"][segment_name] = {
            "key": segment_name, "name": segment_name,
            "rules": [{"type": "ALL", "conditions": [condition]}],
            "overrides": [dict(feature, value=rule["seconds"], priority=priority)]}
    return result


def endpoint(context, evaluate):
    class IdentityEndpoint(BaseHTTPRequestHandler):
        def reply(self, value):
            body = json.dumps(value).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            if self.path.split("?", 1)[0].rstrip("/") != "/api/v1/identities":
                self.send_error(404)
                return
            if self.headers.get("X-Environment-Key") != KEY:
                self.send_error(403)
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 32768:
                    raise ValueError("bad payload size")
                payload = json.loads(self.rfile.read(size))
                identifier = payload["identifier"]
                traits = {t["trait_key"]: t["trait_value"] for t in payload.get("traits", [])}
                identity = {"identifier": identifier, "traits": traits}
                result = evaluate(dict(context, identity=identity))
                flags = [
                    {"enabled": flag["enabled"], "feature_state_value": flag["value"],
                     "feature": {"id": index, "name": key, "type": "CONFIG"},
                     "reason": flag["reason"], "variant": flag["variant"]}
                    for index, (key, flag) in enumerate(result["flags"].items(), start=1)
                ]
                value = {"flags": flags, "traits": payload.get("traits", [])}
            except (TypeError, ValueError, KeyError):
                self.send_error(400)
                return
            self.reply(value)

        def log_message(self, *args):
            pass

    return IdentityEndpoint


def run_stage(stage, folder, evaluate, engine_version, cli_version):
    rules = json.loads(FIXTURE.read_text(encoding="utf-8"))
    context = native_context(rules, stage == "after")
    receipt = folder / (stage + ".json")
    print(f"{stage.upper()} | rule order: " + " > ".join(context["segments"]), flush=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), endpoint(context, evaluate)) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base_url = f"http://127.0.0.1:{server.server_port}"
        # Use synthetic SDK credentials and pin both API hosts to loopback.
        env = {k: v for k, v in os.environ.items() if not k.startswith("FLAGSMITH_")}
        env.update(FLAGSMITH_PROJECT="1", FLAGSMITH_ENVIRONMENT=KEY, FLAGSMITH_ENVIRONMENT_KEY=KEY,
                   FLAGSMITH_API_URL=base_url, FLAGSMITH_SDK_API_URL=base_url,
                   NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
        env[f"FLAGSMITH_API_KEY_127_0_0_1_{server.server_port}"] = "example.localonly"
        try:
            result = subprocess.run([sys.executable, str(SKILL / "scripts/rehearse.py"),
                                     "--live", "--receipt", str(receipt)], env=env, cwd=folder)
        finally:
            server.shutdown()
            thread.join()
    if result.returncode not in (0, 1):
        return result.returncode
    report = json.loads(receipt.read_text(encoding="utf-8"))
    report["backend"] = {"data": "synthetic sensor configuration", "endpoint": "loopback",
                         "evaluator": "flagsmith-flag-engine " + engine_version,
                         "client": cli_version, "segment_order": list(context["segments"])}
    receipt.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return result.returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("before", "after", "both"), default="both")
    parser.add_argument("--save-dir", type=Path, help="keep full JSON receipts in this directory")
    args = parser.parse_args()
    if shutil.which("flagsmith") is None:
        parser.exit(2, "Install the official Flagsmith CLI first. See README.md.\n")
    try:
        from flag_engine.engine import get_evaluation_result
    except ImportError:
        parser.exit(2, "Install the official engine with python -m pip install -r requirements-engine.txt\n")
    cli = subprocess.run(["flagsmith", "--version"], capture_output=True, text=True)
    if cli.returncode:
        parser.exit(2, "The CLI version check failed. Install the current official Flagsmith CLI.\n")
    ver = version("flagsmith-flag-engine")
    cli_version = cli.stdout.strip()
    print(f"{cli_version} | flagsmith-flag-engine {ver} | localhost", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        folder = (args.save_dir or Path(tmp)).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        stages = ("before", "after") if args.stage == "both" else (args.stage,)
        for stage in stages:
            code = run_stage(stage, folder, get_evaluation_result, ver, cli_version)
            if args.stage != "both":
                return code
            if code != (1 if stage == "before" else 0):
                print("The configured demonstration did not reproduce its expected sequence.", file=sys.stderr)
                return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
