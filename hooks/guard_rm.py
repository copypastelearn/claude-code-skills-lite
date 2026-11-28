#!/usr/bin/env python3
"""Claude Code PreToolUse hook (matcher: Bash). Block destructive deletes.

Denied:
  - rm with -r / -R / --recursive (rm -rf build, sudo /bin/rm -r x, bash -c 'rm -rf x')
  - rm aimed at /, ~, $HOME, .., a bare * or a path outside the project
    (the session scratchpad and GUARDRAILS_EXTRA_ROOTS count as inside)
  - find ... -delete and find ... -exec rm
  - git clean with -f (it deletes untracked files for good)

Settings (environment variables):
  GUARDRAILS_RM_MODE=recursive   default, the rules above
  GUARDRAILS_RM_MODE=all         deny every rm and point the agent at `trash`
  GUARDRAILS_EXTRA_ROOTS=/tmp    extra directories that count as inside the project

Standalone: Python 3.8+ standard library only, no other files needed.
Claude Code sends the tool call as JSON on stdin; this script answers with a
PreToolUse decision on stdout, or prints nothing to let the normal permission
flow decide. Reference: https://code.claude.com/docs/en/hooks
"""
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


ADVICE = ("Ask the user to run it, or delete specific files one by one inside the project "
          "(for example: trash build/old.log, or rm build/old.log).")


def project_root(data):
    """The repository Claude Code was started in."""
    return os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or ".")


def allowed_roots(data):
    """The project, the session scratchpad and any GUARDRAILS_EXTRA_ROOTS."""
    roots = [project_root(data)]
    if data.get("scratchpad_dir"):
        roots.append(os.path.realpath(data["scratchpad_dir"]))
    roots += [os.path.realpath(os.path.expanduser(p)) for p in env_list("GUARDRAILS_EXTRA_ROOTS")]
    return roots


def inside(path, roots, base):
    """True when path (resolved against base, symlinks and ../ followed) is under one of roots."""
    real = os.path.realpath(os.path.join(base, os.path.expanduser(path)))
    return any(os.path.commonpath([real, r]) == r for r in roots)


def _flags(argv):
    short, long_ = set(), set()
    for a in argv[1:]:
        if a == "--":
            break
        if a.startswith("--"):
            long_.add(a)
        elif a.startswith("-") and len(a) > 1:
            short.update(a[1:])
    return short, long_


def _targets(argv):
    out, after_dd = [], False
    for a in argv[1:]:
        if a == "--":
            after_dd = True
            continue
        if after_dd or not a.startswith("-"):
            out.append(a)
    return out


def _dangerous_target(path, root, roots, cwd):
    if path in ("/", "~", "~/", ".", "./", "..", "*", "/*", "~/*", ".*") or path.startswith(("$HOME", "${HOME}", "~")):
        return True
    if not inside(path, roots, base=cwd):
        return True  # outside the project and the scratchpad (absolute path or ../)
    return os.path.realpath(os.path.join(cwd, path)) == root  # the project itself


def check(data):
    if data.get("tool_name") != "Bash":
        return None
    mode = os.environ.get("GUARDRAILS_RM_MODE", "recursive").lower()
    root = project_root(data)
    cwd = os.path.realpath(data.get("cwd") or root)
    roots = allowed_roots(data)
    for argv in commands(data.get("tool_input", {}).get("command", "")):
        name = argv[0]
        if name == "rm":
            if mode == "all":
                return "deny", "rm is blocked by project policy. Use trash with a path inside the project, for example: trash build/old.log"
            short, long_ = _flags(argv)
            if short & {"r", "R"} or "--recursive" in long_:
                return "deny", f"Recursive rm is blocked by project policy ({' '.join(argv)}). {ADVICE}"
            bad = [t for t in _targets(argv) if _dangerous_target(t, root, roots, cwd)]
            if bad:
                return "deny", f"rm on {', '.join(bad)} is blocked: it is outside the project or matches too much. {ADVICE}"
        elif name == "find" and ("-delete" in argv or any(
                argv[i] in ("-exec", "-execdir", "-ok") and i + 1 < len(argv) and os.path.basename(argv[i + 1]) == "rm"
                for i in range(len(argv)))):
            return "deny", f"find with -delete / -exec rm is blocked by project policy. List the files first, then ask the user. {ADVICE}"
        elif name == "git":
            rest = argv[1:]
            while rest and rest[0] in ("-C", "-c"):
                rest = rest[2:]
            if rest and rest[0] == "clean":
                short, long_ = _flags(rest)
                if "f" in short or "--force" in long_:
                    return "deny", "git clean -f deletes untracked files permanently and is blocked by project policy. Run `git clean -n` to list them and ask the user."
    return None


if __name__ == "__main__":
    run(check)
