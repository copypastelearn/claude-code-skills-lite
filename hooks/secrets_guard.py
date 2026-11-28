#!/usr/bin/env python3
"""Claude Code PreToolUse hook (matcher: Bash|Read|Edit|Write|NotebookEdit|Glob|Grep).
Keep secrets out of the session.

  - Write / Edit / NotebookEdit content that contains a credential
    (cloud keys, private keys, GitHub/Slack/Stripe/AI-provider tokens)        -> deny
  - Content that assigns a long literal to api_key / secret / token /
    password (not a placeholder, not an env lookup)                          -> ask
  - Read / Grep / Glob of secret files (.env, *.pem, id_rsa, .aws/credentials) -> deny
  - Bash commands that read, copy, upload or `git add` those files            -> deny
  - `git add .claude/settings.local.json` (personal settings, often tokens)   -> deny
  - Bash `env` / `printenv` with no arguments (dumps every variable)          -> ask

Template files such as .env.example, .env.sample and .env.template are allowed.

This is a seatbelt, not a vault: a script that opens a file itself is not seen. Pair it
with permission deny rules and, for hard limits, Claude Code's sandbox
(https://code.claude.com/docs/en/sandboxing).

Settings (environment variables):
  GUARDRAILS_SECRET_FILES_EXTRA=*.tfvars,config/master.key   extra glob patterns to protect

Standalone: Python 3.8+ standard library only, no other files needed.
Reference: https://code.claude.com/docs/en/hooks
"""
import fnmatch
import json
import os
import re
import shlex
import sys

# --- shared helpers (kept identical in guard_rm.py and secrets_guard.py) ---------------
# Words that run the next word as the real command.
WRAPPERS = {"sudo", "doas", "env", "command", "builtin", "exec", "xargs", "nohup",
            "nice", "ionice", "time", "timeout", "stdbuf", "chronic"}
# Shells whose -c argument is itself a command string to inspect.
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
# Shell keywords and grouping tokens that can precede a command.
KEYWORDS = {"{", "}", "!", "if", "then", "else", "elif", "do", "while", "until"}
_SPLIT = re.compile(r"&&|\|\||\$\(|[;&|\n()`]")
_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def _strip_wrappers(words):
    while words:
        w = words[0]
        if w in KEYWORDS:
            words.pop(0)
            continue
        if w in WRAPPERS or _ASSIGN.match(w):
            words.pop(0)
            # Drop the wrapper's own flags and values: "timeout 10 rm", "nice -n 5 rm",
            # "sudo -u bob rm", "env -i rm".
            while words and (words[0].startswith("-") or re.fullmatch(r"[0-9.]+[smhd]?", words[0])):
                flag = words.pop(0)
                if flag in ("-u", "-g", "-n", "-C", "-s", "-k") and words:
                    words.pop(0)
            continue
        break
    return words


def commands(command, depth=0):
    """Yield an argv list for each simple command in a shell string.

    Best effort, not a full shell parser: splits on ; && || | & ( ) ` $( and newlines,
    strips wrappers such as sudo/env/xargs and VAR=value prefixes, normalises /bin/rm
    and \\rm to rm, and recurses into `bash -c '...'` and `eval '...'` (three levels).
    """
    if depth > 3:
        return
    for part in _SPLIT.split(command or ""):
        try:
            words = shlex.split(part, comments=True)
        except ValueError:  # unbalanced quotes after splitting
            words = part.split()
        words = _strip_wrappers(words)
        if not words:
            continue
        words[0] = os.path.basename(words[0].lstrip("\\"))
        if words[0] in SHELLS:
            for i, w in enumerate(words[1:], 1):
                if w.startswith("-") and "c" in w.lstrip("-") and i + 1 < len(words):
                    yield from commands(words[i + 1], depth + 1)
                    break
        if words[0] == "eval" and len(words) > 1:
            yield from commands(" ".join(words[1:]), depth + 1)
            continue
        yield words


def env_list(name, default=""):
    """Read a list from an environment variable (comma, colon or newline separated)."""
    raw = os.environ.get(name, default)
    return [x.strip() for x in re.split(r"[,:\n]", raw) if x.strip()]


def emit(decision, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": decision,
        "permissionDecisionReason": reason,
    }}))


def run(check):
    """Read the hook JSON from stdin and run check(data) -> (decision, reason) | None.

    A crashing check answers "ask" instead of letting the call through silently.
    """
    try:
        data = json.load(sys.stdin)
    except ValueError as exc:
        emit("ask", f"Guardrail hook could not parse its input: {exc}")
        sys.exit(0)
    try:
        result = check(data)
    except Exception as exc:  # noqa: BLE001 - a bug in a rule must not fail open
        result = ("ask", f"Guardrail hook error ({type(exc).__name__}: {exc}). Review this call by hand.")
    if result and data.get("hook_event_name", "PreToolUse") == "PreToolUse":
        emit(*result)
    sys.exit(0)
# --- end of shared helpers ---------------------------------------------------------------


# High-confidence credential formats -> deny.
TOKEN_PATTERNS = [
    ("AWS access key ID", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("private key", r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
    ("GitHub token", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b"),
    ("GitHub fine-grained token", r"\bgithub_pat_[A-Za-z0-9_]{50,}\b"),
    ("Anthropic API key", r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    ("OpenAI-style API key", r"\bsk-(?:proj-)?[A-Za-z0-9_-]{32,}"),
    ("Stripe live key", r"\b[rs]k_live_[A-Za-z0-9]{20,}\b"),
    ("Slack token", r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    ("Google API key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    ("npm token", r"\bnpm_[A-Za-z0-9]{36}\b"),
]
TOKEN_RES = [(label, re.compile(rx)) for label, rx in TOKEN_PATTERNS]
# name = "long literal" -> ask, unless it looks like a placeholder.
ASSIGNMENT = re.compile(
    r"""(?ix)\b([a-z0-9_.-]*(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|client[_-]?secret|access[_-]?key)[a-z0-9_]*)\b
        \s*[:=]\s*['"]([^'"\s]{12,})['"]""")
PLACEHOLDER = re.compile(r"(?i)(example|sample|dummy|placeholder|changeme|change[_-]me|your[_-]|xxxx|\*\*\*|<|\$\{|\{\{|redacted|test|fake|todo)")

SECRET_FILE_GLOBS = [
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore", "*.jks",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", "_netrc", ".pgpass",
    ".git-credentials", ".npmrc", ".pypirc", "credentials.json", "service-account*.json",
    "*.tfstate", "*.tfstate.backup",
]
SECRET_PATH_PARTS = ["/.aws/credentials", "/.aws/config", "/.ssh/", "/.kube/config", "/.docker/config.json",
                     "/.config/gcloud/", "/.azure/", "/secrets/", "/.gnupg/"]
TEMPLATE_SUFFIXES = (".example", ".sample", ".template", ".dist", ".defaults", ".pub")
HARMLESS = {"echo", "printf", "ls", "test", "[", "touch", "stat", "file", "chmod", "chown", "mkdir",
            "wc", "trash", "realpath", "dirname", "basename", "which", "type",
            "source", "."}  # source loads variables into the shell without printing them
LOCAL_SETTINGS = ".claude/settings.local.json"
SAFE_VALUES = {"true", "false", "null", "none", "required", "optional"}


def is_secret_file(path):
    p = path.replace("\\", "/")
    base = os.path.basename(p.rstrip("/"))
    if base.endswith(TEMPLATE_SUFFIXES):
        return False
    globs = SECRET_FILE_GLOBS + env_list("GUARDRAILS_SECRET_FILES_EXTRA")
    if any(fnmatch.fnmatch(base, g) or fnmatch.fnmatch(p, g) for g in globs):
        return True
    full = "/" + p.lstrip("/") if not p.startswith("~") else p[1:]
    return any(part in full for part in SECRET_PATH_PARTS)


def content_of(tool, tin):
    if tool == "Write":
        return tin.get("content", "")
    if tool == "Edit":
        return tin.get("new_string", "")
    if tool == "NotebookEdit":
        return tin.get("new_source", "")
    if tool == "MultiEdit":  # legacy tool name
        return "\n".join(e.get("new_string", "") for e in tin.get("edits", []))
    return ""


def scan(text):
    for label, rx in TOKEN_RES:
        if rx.search(text):
            return "deny", label
    for m in ASSIGNMENT.finditer(text):
        name, value = m.group(1), m.group(2)
        if PLACEHOLDER.search(value) or value.lower() in SAFE_VALUES:
            continue
        if len(set(value)) < 6:  # aaaaaaaaaaaa, 111111111111
            continue
        return "ask", f"a literal value assigned to `{name}`"
    return None


def check(data):
    tool, tin = data.get("tool_name"), data.get("tool_input", {})

    if tool in ("Write", "Edit", "NotebookEdit", "MultiEdit"):
        path = tin.get("file_path") or tin.get("notebook_path") or ""
        found = scan(content_of(tool, tin))
        if found:
            decision, what = found
            if decision == "deny":
                return "deny", (f"The new content of {os.path.basename(path)} contains what looks like a {what}. "
                                "Never write credentials into files: read them from an environment variable or a "
                                "secret manager, and put a placeholder in the file.")
            return "ask", (f"The new content of {os.path.basename(path)} contains {what}. "
                           "Confirm it is not a real credential.")
        return None

    if tool in ("Read", "Grep", "Glob"):
        path = tin.get("file_path") or tin.get("path") or ""
        if path and is_secret_file(path):
            return "deny", (f"Reading {path} is blocked by project policy: it is a secret file. "
                            "Ask the user for the specific non-secret value you need, or read the .example template.")
        return None

    if tool == "Bash":
        command = tin.get("command", "")
        if re.search(r"(?:^|[;&|]\s*)(?:printenv|env)\s*(?:$|[|;&>])", command.strip()):
            return "ask", "This command prints every environment variable, which can include secrets."
        for argv in commands(command):
            name = argv[0]
            # --env-file .env hands the file to a program without printing it (docker, node, uv)
            skip = {i + 1 for i, a in enumerate(argv) if a == "--env-file"}
            args = [a for i, a in enumerate(argv) if i > 0 and i not in skip and not a.startswith("-")]
            if name in HARMLESS:
                continue
            if name == "git":
                if len(argv) > 1 and argv[1] == "add":
                    # .claude/settings.local.json is personal and often holds tokens: readable, never committed.
                    hits = [a for a in args[1:] if is_secret_file(a) or a.replace("\\", "/").endswith(LOCAL_SETTINGS)]
                    if hits:
                        return "deny", f"git add of {', '.join(hits)} is blocked: secret files must never be committed. Add them to .gitignore."
                continue
            if name in ("cp", "mv") and len(args) >= 2:
                args = args[:-1]  # cp .env.example .env: only sources are read
            hits = [a for a in args if is_secret_file(a.split("=", 1)[-1].lstrip("@"))]
            if hits:
                return "deny", (f"`{name}` on {', '.join(hits)} is blocked by project policy: it would read or copy a "
                                "secret file. Ask the user for the specific non-secret value you need.")
    return None


if __name__ == "__main__":
    run(check)
