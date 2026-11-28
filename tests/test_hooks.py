"""Feed each hook the JSON Claude Code sends on stdin and check its decision.
No Claude session and no network needed. From the repository root:

    python3 -m unittest -v

- tests/fixtures/cases.json holds the allowed and blocked sample calls per hook
- the classes below cover what a single call can't: settings, the installer, broken input
Secret-looking strings are assembled at runtime so this file never contains a real-looking token.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOOKS = ROOT / "hooks"
CASES = json.loads((ROOT / "tests" / "fixtures" / "cases.json").read_text())


def run_hook(script, payload, env=None, hooks_dir=HOOKS):
    """Run a hook like Claude Code does. Returns (decision or None, reason, exit code)."""
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    proc = subprocess.run([sys.executable, str(hooks_dir / script)], input=stdin,
                          capture_output=True, text=True, env={**os.environ, **(env or {})}, timeout=30)
    if not proc.stdout.strip():
        return None, "", proc.returncode
    out = json.loads(proc.stdout)["hookSpecificOutput"]
    assert out["hookEventName"] == "PreToolUse"
    return out["permissionDecision"], out["permissionDecisionReason"], proc.returncode


def tool_call(tool, cwd, event="PreToolUse", **tool_input):
    return {"session_id": "s1", "hook_event_name": event, "tool_name": tool,
            "tool_input": tool_input, "cwd": str(cwd)}


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = pathlib.Path(tempfile.mkdtemp(prefix="hooks-repo-")).resolve()
        (self.repo / "src").mkdir()
        self.home = pathlib.Path(tempfile.mkdtemp(prefix="hooks-home-")).resolve()
        self.env = {"CLAUDE_PROJECT_DIR": str(self.repo), "HOME": str(self.home),
                    "GUARDRAILS_EXTRA_ROOTS": "", "GUARDRAILS_RM_MODE": "",
                    "GUARDRAILS_SECRET_FILES_EXTRA": ""}

    def tearDown(self):
        shutil.rmtree(self.repo, ignore_errors=True)
        shutil.rmtree(self.home, ignore_errors=True)

    def sub(self, value):
        return value.replace("$PROJECT", str(self.repo)).replace("$HOME_DIR", str(self.home))


class Fixtures(Base):
    """Every case in tests/fixtures/cases.json, as a subtest."""

    def test_cases(self):
        total = 0
        for script, cases in CASES.items():
            if script.startswith("_"):
                continue
            for case in cases:
                fields = {k: self.sub(v) for k, v in case.items() if k not in ("expect", "tool")}
                with self.subTest(hook=script, call=fields):
                    decision, reason, code = run_hook(script, tool_call(case["tool"], self.repo, **fields), self.env)
                    self.assertEqual(code, 0)
                    self.assertEqual(decision, case["expect"], reason)
                    if decision:
                        self.assertTrue(reason)
                total += 1
        self.assertGreater(total, 40)


class Secrets(Base):
    # Assembled at runtime: none of these strings appears whole in the repository.
    FAKES = {
        "AWS access key ID": "AKIA" + "Z" * 4 + "EXAMPLE" + "7" * 5,
        "GitHub token": "gh" + "p_" + "a1B2" * 9,
        "Anthropic API key": "sk-" + "ant-" + "api03-" + "x9Y8" * 6,
        "Stripe live key": "sk" + "_live_" + "Q" * 8 + "w" * 16,
        "Slack token": "xox" + "b-" + "1234567890-abcdefghij",
        "private key": "-----BEGIN " + "OPENSSH PRIVATE KEY-----\nb3BlbnNzaA==\n",
    }

    def write(self, content, tool="Write"):
        field = {"content": content} if tool == "Write" else {"old_string": "x", "new_string": content}
        payload = tool_call(tool, self.repo, file_path=str(self.repo / "src/app.py"), **field)
        return run_hook("secrets_guard.py", payload, self.env)

    def test_credentials_in_new_content_are_denied(self):
        for label, token in self.FAKES.items():
            with self.subTest(label=label):
                decision, reason, _ = self.write(f"KEY = '{token}'\n")
                self.assertEqual(decision, "deny")
                self.assertIn(label.split()[0], reason)
        self.assertEqual(self.write("token: " + self.FAKES["GitHub token"], tool="Edit")[0], "deny")

    def test_literal_password_asks(self):
        decision, reason, _ = self.write('db_password = "Tr0ub4dor&3horse"\n')
        self.assertEqual(decision, "ask")
        self.assertIn("db_password", reason)

    def test_placeholders_and_env_lookups_pass(self):
        for content in ['api_key = "your-api-key-here"', 'password = os.environ["DB_PASSWORD"]',
                        'token: "${GITHUB_TOKEN}"', 'secret = "changeme-before-deploy"', "no secrets here"]:
            with self.subTest(content=content):
                self.assertIsNone(self.write(content)[0])

    def test_extra_secret_globs(self):
        payload = tool_call("Read", self.repo, file_path=str(self.repo / "prod.tfvars"))
        self.assertIsNone(run_hook("secrets_guard.py", payload, self.env)[0])
        env = {**self.env, "GUARDRAILS_SECRET_FILES_EXTRA": "*.tfvars"}
        self.assertEqual(run_hook("secrets_guard.py", payload, env)[0], "deny")

    def test_git_add_of_secret_files_among_others_is_denied(self):
        for cmd in ("git add .env.local src/app.py", "git add .claude/settings.local.json",
                    "cd sub && git add -f ./.claude/settings.local.json"):
            with self.subTest(cmd=cmd):
                payload = tool_call("Bash", self.repo, command=cmd)
                self.assertEqual(run_hook("secrets_guard.py", payload, self.env)[0], "deny")
        payload = tool_call("Read", self.repo, file_path=str(self.repo / ".claude/settings.local.json"))
        self.assertIsNone(run_hook("secrets_guard.py", payload, self.env)[0])  # still readable


class Rm(Base):
    def test_mode_all_blocks_every_rm(self):
        payload = tool_call("Bash", self.repo, command="rm build/old.log")
        self.assertIsNone(run_hook("guard_rm.py", payload, self.env)[0])
        decision, reason, _ = run_hook("guard_rm.py", payload, {**self.env, "GUARDRAILS_RM_MODE": "all"})
        self.assertEqual(decision, "deny")
        self.assertIn("trash", reason)

    def test_scratchpad_and_extra_roots_are_inside(self):
        scratch = pathlib.Path(tempfile.mkdtemp()).resolve()
        try:
            payload = tool_call("Bash", self.repo, command=f"rm {scratch}/a.txt")
            self.assertEqual(run_hook("guard_rm.py", payload, self.env)[0], "deny")
            self.assertIsNone(run_hook("guard_rm.py", {**payload, "scratchpad_dir": str(scratch)}, self.env)[0])
            env = {**self.env, "GUARDRAILS_EXTRA_ROOTS": str(scratch)}
            self.assertIsNone(run_hook("guard_rm.py", payload, env)[0])
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def test_symlink_escape_is_denied(self):
        outside = pathlib.Path(tempfile.mkdtemp()).resolve()
        try:
            (self.repo / "link").symlink_to(outside)
            payload = tool_call("Bash", self.repo, command="rm link/file.txt")
            self.assertEqual(run_hook("guard_rm.py", payload, self.env)[0], "deny")
        finally:
            shutil.rmtree(outside, ignore_errors=True)


class Robustness(Base):
    HOOK_FILES = ("guard_rm.py", "secrets_guard.py")

    def test_broken_input_asks_instead_of_failing_open(self):
        for script in self.HOOK_FILES:
            with self.subTest(hook=script):
                self.assertEqual(run_hook(script, "not json", self.env)[0], "ask")
                payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": None, "cwd": str(self.repo)}
                self.assertEqual(run_hook(script, payload, self.env)[0], "ask")

    def test_other_events_produce_no_output(self):
        for script in self.HOOK_FILES:
            with self.subTest(hook=script):
                payload = tool_call("Bash", self.repo, "PostToolUse", command="rm -rf build; cat .env")
                self.assertIsNone(run_hook(script, payload, self.env)[0])

    def test_shared_helpers_are_identical(self):
        def block(name):
            text = (HOOKS / name).read_text()
            start = text.index("# --- shared helpers")
            return text[text.index("\n", start):text.index("# --- end of shared helpers")]
        self.assertEqual(block("guard_rm.py"), block("secrets_guard.py"))


class Install(Base):
    def install(self, *args):
        return subprocess.run(["bash", str(ROOT / "install.sh"), str(self.repo), *args],
                              check=True, capture_output=True, text=True)

    def test_install_merges_and_is_idempotent(self):
        (self.repo / ".claude").mkdir()
        mine = {"type": "command", "command": "echo mine"}
        (self.repo / ".claude/settings.json").write_text(json.dumps({
            "cleanupPeriodDays": 30, "permissions": {"deny": ["Read(./.env)"]}, "env": {"GUARDRAILS_RM_MODE": "all"},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [mine]}]}}))
        (self.repo / ".gitignore").write_text("node_modules/")  # no trailing newline
        (self.repo / "CLAUDE.md").write_text("# mine\n")
        for _ in range(2):  # running twice must not duplicate anything
            self.install("--claude-md", "--agents-md")
        s = json.loads((self.repo / ".claude/settings.json").read_text())
        self.assertEqual(s["cleanupPeriodDays"], 30)
        self.assertEqual(s["permissions"], {"deny": ["Read(./.env)"]})
        self.assertEqual(s["env"], {"GUARDRAILS_RM_MODE": "all"})
        handlers = [h["command"] for g in s["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertEqual(len(handlers), 3)
        self.assertEqual(handlers[0], "echo mine")
        self.assertTrue((self.repo / ".claude/settings.json.bak").exists())
        for name in ("guard_rm.py", "secrets_guard.py"):
            self.assertTrue((self.repo / ".claude/hooks" / name).stat().st_mode & 0o111)
        self.assertEqual((self.repo / ".gitignore").read_text(), "node_modules/\n.claude/settings.local.json\n")
        self.assertEqual((self.repo / "CLAUDE.md").read_text(), "# mine\n")  # never overwritten
        self.assertIn("# CLAUDE.md", (self.repo / "CLAUDE.template.md").read_text())
        self.assertIn("# AGENTS.md", (self.repo / "AGENTS.md").read_text())

    def test_installed_hooks_run_from_the_repo(self):
        self.install()
        installed = self.repo / ".claude/hooks"
        rm = tool_call("Bash", self.repo, command="rm -rf src")
        self.assertEqual(run_hook("guard_rm.py", rm, self.env, installed)[0], "deny")
        env_read = tool_call("Read", self.repo, file_path=str(self.repo / ".env"))
        self.assertEqual(run_hook("secrets_guard.py", env_read, self.env, installed)[0], "deny")

    def test_settings_snippet_points_at_the_installed_hooks(self):
        snippet = json.loads((HOOKS / "settings.json").read_text())
        commands = [h["command"] for g in snippet["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertEqual(len(commands), 2)
        for cmd in commands:
            name = cmd.rsplit("/", 1)[-1]
            self.assertTrue((HOOKS / name).is_file(), cmd)
            self.assertIn('"${CLAUDE_PROJECT_DIR}"/.claude/hooks/', cmd)


class Json(unittest.TestCase):
    def test_every_json_file_parses(self):
        files = [p for p in ROOT.rglob("*.json") if ".git" not in p.parts]
        self.assertGreaterEqual(len(files), 2)
        for f in files:
            with self.subTest(file=str(f.relative_to(ROOT))):
                json.loads(f.read_text())


if __name__ == "__main__":
    unittest.main()
