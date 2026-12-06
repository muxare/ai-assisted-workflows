"""The edges: Jev over HTTP, the measure and nudge, the hook script, the MCP server, and the plugin files."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lib"))

from crossroads import __version__, announce, jev, measure, nudge  # noqa: E402
from crossroads.config import load_config  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"
QUESTIONS = {
    "pick": {"type": "choice", "instructions": "Which?", "criteria": {"proposal_1": "first", "leave": "neither"}},
    "same": {"type": "noul", "instructions": "Same change?"},
    "fix_1": {"type": "score", "instructions": "How much?", "criteria": ["none", "some", "most", "all"]},
}
ANSWERS = {
    "pick": {"type": "choice", "choice": "proposal_1", "confidence": 0.81, "probabilities": {"proposal_1": 0.9, "leave": 0.1}},
    "same": {"type": "noul", "noul": 0.07},
    "fix_1": {"type": "score", "score": 2.3, "confidence": 0.7, "legend": {"0": "none", "1": "some", "2": "most", "3": "all"},
              "probabilities": {"0": 0.0, "1": 0.1, "2": 0.5, "3": 0.4}},
}
STATE = {"language": "python", "code": "4  def quote(): ...", "smells": [{"smell": "if_ladder", "line": 12}]}
JEV_CFG = {"model": "jev-latest", "timeout_s": 5, "retries": 2, "max_state_chars": 24000}


class FakeJev:
    """A local System One endpoint that records what it was sent and replies from a script."""

    def __init__(self, replies):
        self.requests = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.requests.append({"path": self.path, "auth": self.headers.get("Authorization"),
                                       "type": self.headers.get("Content-Type"), "body": json.loads(body)})
                status, payload = replies[min(len(outer.requests), len(replies)) - 1]
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


OK = (200, {"model": "jev-1.13", "answers": ANSWERS, "usage": {"input_tokens": 100, "output_tokens": 9}})


class JevAdapterTests(unittest.TestCase):
    def ask(self, fake, **over):
        return jev.ask(STATE, QUESTIONS, key="secret-key", cfg={**JEV_CFG, **over}, base_url=fake.url, sleep=lambda s: None)

    def test_request_and_response_shapes(self):
        fake = FakeJev([OK])
        try:
            answers = self.ask(fake)
        finally:
            fake.close()
        sent = fake.requests[0]
        self.assertEqual((sent["path"], sent["auth"], sent["type"]), ("/v1/systemone", "Bearer secret-key", "application/json"))
        self.assertEqual(sent["body"], {"state": STATE, "model": "jev-latest", "questions": QUESTIONS})
        self.assertEqual(answers["pick"]["choice"], "proposal_1")
        self.assertEqual(answers["same"]["noul"], 0.07)
        self.assertEqual(answers["fix_1"]["score"], 2.3)

    def test_same_body_as_the_typesafe_sdk(self):
        try:
            from typesafe_sdk import Choice, Noul, Score, TypeSafeClient
        except ImportError:
            self.skipTest("typesafe-sdk is not installed")
        fake = FakeJev([OK, OK])
        try:
            self.ask(fake)
            client = TypeSafeClient(api_key="secret-key", base_url=fake.url)
            reply = client.system_one(STATE, {
                "pick": Choice(instructions="Which?", criteria={"proposal_1": "first", "leave": "neither"}),
                "same": Noul(instructions="Same change?"),
                "fix_1": Score(instructions="How much?", criteria=["none", "some", "most", "all"]),
            }, model="jev-latest")
        finally:
            fake.close()
        ours, theirs = fake.requests
        self.assertEqual(ours["body"], theirs["body"])
        self.assertEqual((ours["path"], ours["auth"]), (theirs["path"], theirs["auth"]))
        self.assertEqual(reply.choices["pick"].choice, "proposal_1")
        self.assertEqual(reply.scores["fix_1"].score, 2.3)

    def test_retries_on_503_then_succeeds(self):
        fake = FakeJev([(503, {"error": "busy"}), OK])
        try:
            answers = self.ask(fake)
        finally:
            fake.close()
        self.assertEqual((len(fake.requests), answers["pick"]["choice"]), (2, "proposal_1"))

    def test_401_fails_at_once_with_the_reason(self):
        fake = FakeJev([(401, {"error": "invalid api key"})])
        try:
            with self.assertRaises(jev.DeciderError) as caught:
                self.ask(fake)
        finally:
            fake.close()
        self.assertEqual(len(fake.requests), 1)
        self.assertIn("HTTP 401", str(caught.exception))
        self.assertNotIn("secret-key", str(caught.exception))

    def test_missing_or_mistyped_answer_is_an_error(self):
        partial = {k: v for k, v in ANSWERS.items() if k != "same"}
        wrong = {**ANSWERS, "fix_1": {"type": "noul", "noul": 0.5}}
        for answers in (partial, wrong):
            fake = FakeJev([(200, {"model": "m", "answers": answers, "usage": {}})])
            try:
                with self.assertRaises(jev.DeciderError):
                    self.ask(fake)
            finally:
                fake.close()

    def test_mock_follows_the_script_and_fills_the_rest(self):
        answers = jev.mock(QUESTIONS, {"same": {"type": "noul", "noul": 0.95}})
        self.assertEqual((answers["same"]["noul"], answers["pick"]["choice"], answers["fix_1"]["score"]), (0.95, "proposal_1", 2.0))
        self.assertAlmostEqual(sum(answers["pick"]["probabilities"].values()), 1.0, places=2)


class MeasureTests(unittest.TestCase):
    def units(self, name):
        return {u.name: u for u in measure.units(name, (FIXTURES / name).read_text())}

    def test_python_units_and_complexity(self):
        text = (
            "class A:\n"
            "    @staticmethod\n"
            "    def flat(x):\n"
            "        return x\n"
            "\n"
            "    def deep(self, xs):\n"
            "        for x in xs:\n"
            "            if x and x > 1:\n"
            "                try:\n"
            "                    pass\n"
            "                except ValueError:\n"
            "                    pass\n"
            "            elif x:\n"
            "                pass\n"
            "            else:\n"
            "                pass\n"
        )
        found = {u.name: u for u in measure.units("a.py", text)}
        self.assertEqual((found["A.flat"].start, found["A.flat"].end, found["A.flat"].cognitive), (2, 4, 0))
        deep = found["A.deep"]
        # for +1, if +2, and +1, except +3, elif +1, else +1
        self.assertEqual((deep.cognitive, deep.nesting), (9, 3))
        self.assertEqual(measure.units("broken.py", "def (:"), [])

    def test_typescript_units(self):
        found = self.units("orders.ts")
        self.assertEqual(sorted(found), ["advance", "constructor", "plain", "subtotal"])
        self.assertEqual((found["advance"].start, found["advance"].end, found["advance"].nesting), (13, 40, 6))
        self.assertGreaterEqual(found["advance"].cognitive, 20)
        self.assertEqual(found["plain"].cognitive, 0)

    def test_csharp_units(self):
        found = self.units("AlarmService.cs")
        self.assertEqual(sorted(found), ["AlarmService", "Escalate", "Get"])
        self.assertEqual((found["Escalate"].start, found["Escalate"].end, found["Escalate"].nesting), (14, 42, 4))

    def test_go_units(self):
        found = self.units("server.go")
        self.assertEqual({name: (u.start, u.end) for name, u in found.items()}, {"Handle": (3, 7), "parse": (9, 16), "single": (18, 20)})

    def test_headers_that_are_not_functions(self):
        for header in ("if (x)", "} else if (a && b)", "for (let i = 0", "switch (state)", "catch (Exception e)", "using (var c = Open())",
                       "items.forEach(function (x)", "describe('x', () =>", "var o = new Options", "return new Foo(x)",
                       "public class Foo(int x)", "const o =", "Task.Run(() =>"):
            self.assertIsNone(measure.fn_name(header), header)
        for header, name in (("export async function load(id: string): Promise<User>", "load"),
                             ("const add = (a: number, b: number): number =>", "add"),
                             ("handle = async (e) =>", "handle"),
                             ("[HttpGet(\"x\")]\n public async Task<IActionResult> Get(int id)", "Get"),
                             ("public Foo(int a) : base(a)", "Foo"),
                             ("fn parse(input: &str) -> Result<(), Error>", "parse")):
            self.assertEqual(measure.fn_name(header), name, header)

    def test_blank_keeps_length_and_lines(self):
        text = 'a = "{"; // }\n/* {\n */ b = \'}\'; c = `x${y}`;\n'
        clean = measure.blank(text)
        self.assertEqual((len(clean), clean.count("\n")), (len(text), text.count("\n")))
        self.assertNotIn("{", clean)
        self.assertNotIn("}", clean)

    def test_find_by_name(self):
        found = measure.units("orders.ts", (FIXTURES / "orders.ts").read_text())
        self.assertEqual(measure.find(found, "advance").start, 13)
        self.assertEqual(measure.find(found, "OrderService.advance").start, 13)
        self.assertIsNone(measure.find(found, "missing"))


class NudgeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config(None, {})["nudge"]
        self.text = (FIXTURES / "orders.ts").read_text()

    def test_edit_inside_a_hot_unit_gets_one_note(self):
        found = nudge.pick("Edit", {"new_string": 'order.status = "shipped";'}, "src/orders.ts", self.text, self.cfg, [])
        self.assertEqual(found[0], "src/orders.ts::advance")
        self.assertIn("/crossroads:smell src/orders.ts:advance", found[1])
        self.assertIn("Do not refactor it on your own", found[1])
        self.assertIsNone(nudge.pick("Edit", {"new_string": 'order.status = "shipped";'}, "src/orders.ts", self.text, self.cfg, [found[0]]))

    def test_no_note_for_cold_code_tests_missing_text_or_when_off(self):
        self.assertIsNone(nudge.pick("Edit", {"new_string": "return a + b;"}, "src/orders.ts", self.text, self.cfg, []))
        self.assertIsNone(nudge.pick("Write", {}, "src/orders.test.ts", self.text, self.cfg, []))
        self.assertIsNone(nudge.pick("Edit", {"new_string": "not in the file"}, "src/orders.ts", self.text, self.cfg, []))
        self.assertIsNone(nudge.pick("Write", {}, "src/orders.ts", self.text, {**self.cfg, "mode": "off"}, []))
        self.assertIsNone(nudge.pick("Write", {}, "src/orders.ts", self.text, self.cfg, ["a", "b", "c"]))

    def test_write_considers_the_whole_file_and_multiedit_each_piece(self):
        self.assertEqual(nudge.pick("Write", {}, "src/orders.ts", self.text, self.cfg, [])[0], "src/orders.ts::advance")
        edits = {"edits": [{"new_string": "return a + b;"}, {"new_string": "break;"}]}
        self.assertEqual(nudge.pick("MultiEdit", edits, "src/orders.ts", self.text, self.cfg, [])[0], "src/orders.ts::advance")


class HookScriptTests(unittest.TestCase):
    def run_hook(self, event, project, data):
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project), "CLAUDE_PLUGIN_DATA": str(data)}
        env.pop("CROSSROADS_NUDGE", None)
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "nudge.py")], input=json.dumps(event) if isinstance(event, dict) else event,
                              capture_output=True, text=True, env=env, timeout=30)

    def test_hook_prints_context_once_and_never_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve() / "repo"
            (project / "src").mkdir(parents=True)
            target = project / "src" / "orders.ts"
            target.write_text((FIXTURES / "orders.ts").read_text())
            data = Path(tmp) / "data"
            event = {"session_id": "s-1", "hook_event_name": "PostToolUse", "tool_name": "Edit", "cwd": str(project),
                     "tool_input": {"file_path": str(target), "old_string": "x", "new_string": 'order.status = "paid";'}}
            first = self.run_hook(event, project, data)
            self.assertEqual(first.returncode, 0)
            out = json.loads(first.stdout)["hookSpecificOutput"]
            self.assertEqual(out["hookEventName"], "PostToolUse")
            self.assertIn("`advance` in src/orders.ts", out["additionalContext"])
            second = self.run_hook(event, project, data)
            self.assertEqual((second.returncode, second.stdout), (0, ""))
            in_subagent = self.run_hook({**event, "session_id": "s-2", "agent_id": "a1"}, project, data)
            self.assertEqual(in_subagent.stdout, "")
            outside = self.run_hook({**event, "session_id": "s-3", "tool_input": {"file_path": "/etc/hosts"}}, project, data)
            self.assertEqual((outside.returncode, outside.stdout), (0, ""))
            for junk in ("not json", "{}", ""):
                result = self.run_hook(junk, project, data)
                self.assertEqual((result.returncode, result.stdout), (0, ""))


class AnnounceTests(unittest.TestCase):
    def run_hook(self, event, **env_over):
        env = {k: v for k, v in os.environ.items() if k != "CROSSROADS_ANNOUNCE"} | env_over
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "announce.py")],
                              input=json.dumps(event) if isinstance(event, dict) else event,
                              capture_output=True, text=True, env=env, timeout=30)

    def test_agent_lines_name_the_unit_and_the_entry(self):
        brief = 'File: a.py (lines 1-9), unit `quote`, language python\nApply the catalog entry "Decision table" and nothing else.'
        self.assertEqual(announce.agent({"subagent_type": "crossroads:by-the-book", "prompt": brief}),
                         'crossroads: asking Claude (by the book) to apply "Decision table" to `quote`.')
        self.assertIn("(open track) for a proposal on `quote`", announce.agent({"subagent_type": "crossroads:open-track", "prompt": brief}))
        packet = json.dumps({"state": {"unit": "quote"}, "questions": {}})
        self.assertIn("unnamed proposals for `quote`", announce.agent({"subagent_type": "crossroads:blind-judge", "prompt": packet}))
        self.assertIsNone(announce.agent({"subagent_type": "Explore", "prompt": brief}))

    def test_result_line_is_read_from_the_content_blocks(self):
        # Claude Code hands PostToolUse the MCP result's content blocks: [{"type": "text", "text": "<JSON>"}].
        line = announce.jev_judge("quote", 2)
        text = json.dumps({"status": "judged", "asked": line})
        for shape in ([{"type": "text", "text": text}], [{"type": "image"}, {"type": "text", "text": text}], json.loads(text)):
            self.assertEqual(announce.from_result(shape), line)
        for nothing in (None, "", "not json", text, 42, [], [None], [{"type": "text"}], [{"type": "text", "text": "not json"}],
                        [{"type": "text", "text": "[]"}], [{"type": "text", "text": "{}"}], {"status": "open"},
                        {"asked": "rm -rf"}, {"asked": ["crossroads: x"]}, {"content": [{"type": "text", "text": text}]}):
            self.assertIsNone(announce.from_result(nothing))

    def test_captured_post_tool_use_event_gives_the_line(self):
        # Captured from a headless Claude Code 2.1.332 session on 2026-11-30, with personal paths and ids scrubbed.
        event = json.loads((FIXTURES / "post_tool_use_open_case.json").read_text())
        self.assertEqual((event["hook_event_name"], event["tool_name"]), ("PostToolUse", "mcp__plugin_crossroads_core__open_case"))
        expected = "crossroads: asked Jev (mock) which catalog entry (decision-table, or none) would make `quote` easier to change."
        self.assertEqual(announce.from_result(event["tool_response"]), expected)
        self.assertEqual(json.loads(self.run_hook(event).stdout), {"systemMessage": expected})

    def test_captured_pre_tool_use_event_names_the_agent(self):
        # The subagent tool is named Agent in the hook input, and the plugin agent keeps its plugin prefix.
        event = json.loads((FIXTURES / "pre_tool_use_agent.json").read_text())
        self.assertEqual((event["tool_name"], event["tool_input"]["subagent_type"]), ("Agent", "crossroads:open-track"))
        self.assertEqual(json.loads(self.run_hook(event).stdout),
                         {"systemMessage": "crossroads: asking Claude (open track) for a proposal on `quote`, from everything it knows."})

    def test_failed_jev_lines_say_so(self):
        self.assertEqual(announce.jev_judge("quote", 1, "jev", failed=True),
                         "crossroads: tried to ask Jev whether to carry out the proposal for `quote`, or to leave it as it is, "
                         "but the call failed; Claude will stand in for Jev.")
        self.assertTrue(announce.jev_entry("", ["decision-table"], failed=True).startswith("crossroads: tried to ask Jev which catalog entry"))
        self.assertNotIn("tried", announce.jev_entry("quote", ["decision-table"]))

    def test_hook_prints_a_system_message_and_never_fails(self):
        pre = {"hook_event_name": "PreToolUse", "tool_name": "Agent",
               "tool_input": {"subagent_type": "crossroads:open-track", "prompt": "unit `quote`"}}
        out = json.loads(self.run_hook(pre).stdout)
        self.assertEqual(set(out), {"systemMessage"})
        self.assertIn("`quote`", out["systemMessage"])
        post = {"hook_event_name": "PostToolUse", "tool_name": "mcp__plugin_crossroads_core__judge_case",
                "tool_response": [{"type": "text", "text": json.dumps({"asked": announce.jev_judge("quote", 1)})}]}
        self.assertIn("whether to carry out the proposal for `quote`", json.loads(self.run_hook(post).stdout)["systemMessage"])
        self.assertEqual(self.run_hook(pre, CROSSROADS_ANNOUNCE="off").stdout, "")
        failed = {"hook_event_name": "PostToolUse", "tool_name": "mcp__plugin_crossroads_core__judge_case", "tool_response": "Error: boom"}
        self.assertEqual(self.run_hook(failed).stdout, "")
        for junk in ("not json", "{}", "", "[]"):
            result = self.run_hook(junk)
            self.assertEqual((result.returncode, result.stdout), (0, ""))


class McpServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Path(self.tmp.name).resolve()
        (self.project / "pricing.py").write_text("def quote(order):\n    if order is None:\n        return None\n    return 1\n")
        env = {**os.environ, "CROSSROADS_PROJECT": str(self.project), "CROSSROADS_MOCK": "1"}
        self.proc = subprocess.Popen([sys.executable, str(ROOT / "scripts" / "mcp_server.py")], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        self.next_id = 0

    def tearDown(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=10)
        self.proc.stdout.close()
        self.proc.stderr.close()
        self.tmp.cleanup()

    def send(self, payload):
        self.proc.stdin.write((payload if isinstance(payload, str) else json.dumps(payload)) + "\n")
        self.proc.stdin.flush()

    def rpc(self, method, params=None):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        reply = json.loads(self.proc.stdout.readline())
        self.assertEqual(reply["id"], self.next_id)
        return reply

    def call(self, name, arguments):
        result = self.rpc("tools/call", {"name": name, "arguments": arguments})["result"]
        return result["isError"], json.loads(result["content"][0]["text"])

    def test_handshake_tools_and_a_full_case(self):
        init = self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}})["result"]
        self.assertEqual((init["protocolVersion"], init["serverInfo"], init["capabilities"]),
                         ("2025-06-18", {"name": "crossroads", "version": __version__}, {"tools": {}}))
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        self.assertEqual(self.rpc("ping")["result"], {})
        listed = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual([t["name"] for t in listed], ["open_case", "vocabulary", "judge_case", "choose", "close_case", "decision_log"])
        # The description is loaded in every session, so it names the ids and their languages but leaves the cues to vocabulary.
        self.assertIn("\n- if_ladder\n", listed[0]["description"])
        self.assertIn("\n- wide_try (typescript only)\n", listed[0]["description"])
        self.assertIn("- other:<kebab-name>:", listed[0]["description"])
        self.assertNotIn("4 or more branches", listed[0]["description"])
        for tool in listed:
            self.assertEqual(tool["inputSchema"]["type"], "object")

        is_error, opened = self.call("open_case", {"file": "pricing.py", "unit": "quote",
                                                    "smells": [{"id": "other:null-check", "quote": "if order is None:", "note": "n"}]})
        self.assertFalse(is_error)
        self.assertEqual((opened["status"], opened["catalog"]["entry"]), ("open", None))
        self.assertNotIn("asked", opened)  # no catalog entry fits, so Jev was not asked which one
        proposal = {"action": "refactor", "title": "Guard at the edge", "technique": "Introduce Null Object", "summary": "S.",
                    "steps": ["a"], "files": ["pricing.py"], "behavior_change": False}
        is_error, judged = self.call("judge_case", {"case_id": opened["case_id"], "open_proposal": proposal})
        self.assertEqual((is_error, judged["status"], [o["id"] for o in judged["options"]]), (False, "judged", ["open", "leave"]))
        self.assertEqual(judged["asked"], "crossroads: asked Jev (mock) whether to carry out the proposal for `quote`, or to leave it as it is.")
        is_error, refused = self.call("choose", {"case_id": opened["case_id"], "pick": "catalog", "by": "human"})
        self.assertTrue(is_error)
        is_error, chosen = self.call("choose", {"case_id": opened["case_id"], "pick": "open", "by": "human"})
        self.assertEqual((is_error, chosen["status"]), (False, "chosen"))
        is_error, closed = self.call("close_case", {"case_id": opened["case_id"], "outcome": "applied", "tests": "pass"})
        self.assertEqual(closed["status"], "closed")
        is_error, log = self.call("decision_log", {})
        self.assertEqual(log["summary"]["decisions"], 1)

    def test_vocabulary_gives_the_cues_and_filters_by_the_file_language(self):
        is_error, every = self.call("vocabulary", {})
        self.assertFalse(is_error)
        self.assertEqual((every["status"], every["language"]), ("ok", None))
        self.assertTrue(every["catalog_version"])
        cues = {s["id"]: s["cue"] for s in every["smells"]}
        self.assertIn("4 or more branches", cues["lookup_switch"])
        self.assertIn("wide_try", cues)
        self.assertIn("other:<kebab-name>", every["other"])
        is_error, python = self.call("vocabulary", {"file": "pricing.py"})
        ids = [s["id"] for s in python["smells"]]
        self.assertEqual(python["language"], "python")
        self.assertIn("lookup_switch", ids)
        self.assertNotIn("wide_try", ids)
        _, typescript = self.call("vocabulary", {"file": "src/app.ts"})
        self.assertIn("wide_try", [s["id"] for s in typescript["smells"]])

    def test_protocol_errors_do_not_kill_the_server(self):
        self.send("this is not json")
        self.assertEqual(json.loads(self.proc.stdout.readline())["error"]["code"], -32700)
        self.assertEqual(self.rpc("resources/list")["error"]["code"], -32601)
        self.assertEqual(self.rpc("tools/call", {"name": "rm_rf", "arguments": {}})["error"]["code"], -32602)
        is_error, result = self.call("open_case", {"file": "pricing.py", "unit": "quote", "smells": "oops"})
        self.assertTrue(is_error)
        self.assertEqual(self.rpc("ping")["result"], {})


class PluginFileTests(unittest.TestCase):
    def test_manifest_version_matches_the_package(self):
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual((manifest["name"], manifest["version"]), ("crossroads", __version__))

    def test_hooks_and_mcp_point_at_scripts_that_exist(self):
        hooks = json.loads((ROOT / "hooks" / "hooks.json").read_text())["hooks"]["PostToolUse"][0]
        self.assertEqual(hooks["matcher"], "Edit|Write|MultiEdit")
        server = json.loads((ROOT / ".mcp.json").read_text())["mcpServers"]["core"]
        for arg in (hooks["hooks"][0]["args"][0], server["args"][0]):
            self.assertTrue((ROOT / arg.replace("${CLAUDE_PLUGIN_ROOT}/", "")).is_file(), arg)

    def test_skill_names_the_tools_the_server_serves_and_the_agents_that_exist(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import mcp_server
        served = {f"mcp__plugin_crossroads_core__{tool['name']}" for tool in mcp_server.tools()}
        skill = (ROOT / "skills" / "smell" / "SKILL.md").read_text()
        allowed = next(line for line in skill.splitlines() if line.startswith("allowed-tools:")).split()[1:]
        self.assertEqual(set(allowed), served)
        for agent in ("open-track", "by-the-book", "blind-judge"):
            self.assertIn(f"crossroads:{agent}", skill)
            self.assertIn(f"name: {agent}", (ROOT / "agents" / f"{agent}.md").read_text())


if __name__ == "__main__":
    unittest.main()
