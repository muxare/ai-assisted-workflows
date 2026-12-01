"""The Jev semantics probe (scripts/jev_probe.py): offline against the mock, and its live path against a local fake."""
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "jev_probe.py"
sys.path.insert(0, str(ROOT / "lib"))


def load_probe():
    if str(ROOT / "scripts") not in sys.path:
        sys.path.append(str(ROOT / "scripts"))  # for `_path`; lib/ stays first, so `crossroads` is the package
    spec = importlib.util.spec_from_file_location("jev_probe", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ProbeTests(unittest.TestCase):
    def run_script(self, *args, env_over=None):
        env = {k: v for k, v in os.environ.items() if k not in ("TYPESAFE_API_KEY", "CROSSROADS_MOCK")}
        env.update(env_over or {})
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env, timeout=60)

    def test_refuses_without_a_key(self):
        result = self.run_script()
        self.assertEqual(result.returncode, 2)
        self.assertIn("TYPESAFE_API_KEY", result.stderr)

    def test_mock_run_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "probe.json"
            result = self.run_script("--mock", "--out", str(out))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("25 requests, 0 failed", result.stdout)
            data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual((data["mode"], data["requests"], data["failed_requests"]), ("mock", 25, 0))
        self.assertEqual(set(data["sections"]), {"confidence", "stability", "questions", "state", "legend"})
        rel = data["sections"]["confidence"]["relationships"]["choice"]
        self.assertEqual(rel["n"], 7)
        # The mock follows live Jev: a choice's confidence is the mean of its top probability and its margin.
        for row in data["sections"]["confidence"]["rows"]:
            if row["type"] == "choice":
                self.assertAlmostEqual(row["confidence"], (row["top"] + row["margin"]) / 2, delta=0.002)
        self.assertEqual(len(data["sections"]["stability"]["runs"]), 5)
        self.assertEqual([s["count"] for s in data["sections"]["questions"]["steps"]], [1, 2, 4, 8, 16])
        self.assertEqual(len(data["sections"]["legend"]["rows"]), 21)

    def test_default_output_goes_under_dot_crossroads(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_script("--mock", "--sections", "questions", env_over={"CROSSROADS_PROJECT": tmp})
            self.assertEqual(result.returncode, 0, result.stderr)
            written = list((Path(tmp) / ".crossroads" / "jev-probe").glob("*.json"))
            self.assertEqual(len(written), 1)

    def test_live_path_records_limits_as_data(self):
        """Against a fake that refuses more than 8 questions and states over 24,000 characters."""
        probe = load_probe()
        seen = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
                seen.append(body)
                questions = body["questions"]
                if len(questions) > 8 or len(json.dumps(body["state"], ensure_ascii=False)) > 24_000:
                    status, payload = 400, {"error": "request too large"}
                else:
                    from crossroads import jev
                    status, payload = 200, {"model": "jev-fake", "answers": jev.mock(questions)}
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "probe.json"
                env = {"TYPESAFE_API_KEY": "secret-key", "TYPESAFE_BASE_URL": f"http://127.0.0.1:{server.server_port}"}
                with redirect_stdout(io.StringIO()) as printed:
                    code = probe.main(["--out", str(out), "--sections", "questions", "state", "--timeout", "5"], env=env)
                data = json.loads(out.read_text(encoding="utf-8"))
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(code, 0)
        self.assertEqual(data["mode"], "live")
        steps = data["sections"]["questions"]["steps"]
        self.assertEqual([s["count"] for s in steps], [1, 2, 4, 8, 16])  # stops at the first error
        self.assertEqual(data["sections"]["questions"]["first_failure"], 16)
        self.assertIn("HTTP 400", steps[-1]["error"])
        sizes = [(s["target_chars"], s["ok"]) for s in data["sections"]["state"]["steps"]]
        self.assertEqual(sizes, [(20000, True), (24000, True), (28000, False), (48000, False), (96000, False)])
        self.assertEqual(data["failed_requests"], 4)
        self.assertEqual(len(seen), data["requests"])  # a 400 is not retried
        self.assertIn("FAILED Jev request failed (HTTP 400", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
