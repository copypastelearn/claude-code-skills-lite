# Claude Code starter: skills, guardrail hooks and templates (lite)

A free, MIT-licensed starter for using Claude Code safely on real repositories: two
troubleshooting skills, two guardrail hooks that stop the most common agent mistakes, and
`CLAUDE.md` / `AGENTS.md` templates. Standard-library Python and bash, no other dependencies.

## What's in here

| Path | What it is |
| --- | --- |
| [`skills/claude-code-doctor-lite`](skills/claude-code-doctor-lite/SKILL.md) | Skill: Claude Code won't connect, log in or start: ECONNRESET, stalled streams, proxy and TLS errors, "Your organization has disabled Claude subscription access", Remote Control unavailable, duplicate installs, hooks not firing |
| [`skills/corporate-tls-proxy-fixer-lite`](skills/corporate-tls-proxy-fixer-lite/SKILL.md) | Skill: `x509: certificate signed by unknown authority`, `SELF_SIGNED_CERT_IN_CHAIN` or `unable to get local issuer certificate` behind a TLS-inspecting proxy (Zscaler, Netskope…), across curl, git, pip, npm, Podman, Docker, Kubernetes, Terraform and Claude Code |
| [`hooks/guard_rm.py`](hooks/guard_rm.py) | Hook: blocks `rm -r`/`-rf` (also inside `bash -c`, `eval`, `$(...)`, after `sudo`/`env`/`timeout`), `rm` on `/`, `~`, `..`, `*` or outside the project, `find -delete`, `find -exec rm` and `git clean -f` |
| [`hooks/secrets_guard.py`](hooks/secrets_guard.py) | Hook: blocks writing cloud keys, private keys and GitHub/Slack/Stripe/AI-provider tokens into files; reading `.env`, keys and credential files; `cat`/`grep`/`curl @`/`scp` on them; `git add` of them or of `.claude/settings.local.json`. Asks before a long literal assigned to `password`/`token`/`api_key` and before `env`/`printenv` dumps |
| [`hooks/settings.json`](hooks/settings.json) | The `.claude/settings.json` snippet that wires both hooks |
| [`install.sh`](install.sh) | Copies the hooks into a repository and merges the snippet into its settings |
| [`templates/CLAUDE.md`](templates/CLAUDE.md) | Repository instructions for Claude Code: commands, layout, how to work, conventions, guardrails |
| [`templates/AGENTS.md`](templates/AGENTS.md) | The same template for Codex, opencode and other agents that read `AGENTS.md` |

## Install in 2 minutes

**Skills** (every project on your machine):

```bash
git clone https://github.com/copypastelearn/claude-code-skills-lite.git
mkdir -p ~/.claude/skills
cp -R claude-code-skills-lite/skills/* ~/.claude/skills/
```

Start a new Claude Code session and type `/skills`.

**Hooks and templates** (one repository; needs `python3`):

```bash
claude-code-skills-lite/install.sh /path/to/your/repo --claude-md --agents-md
```

The installer:

- copies both hooks to `<repo>/.claude/hooks/`;
- merges `hooks/settings.json` into `<repo>/.claude/settings.json`. Your existing settings
  stay, a backup is saved as `settings.json.bak`, and a second run adds nothing twice;
- adds `.claude/settings.local.json` to `<repo>/.gitignore` if it is missing;
- with `--claude-md` / `--agents-md`, copies the templates. An existing `CLAUDE.md` or
  `AGENTS.md` is never overwritten: the template is saved next to it as
  `CLAUDE.template.md` / `AGENTS.template.md` for you to merge.

Commit `.claude/hooks/` and `.claude/settings.json` so the whole team gets the hooks.
Claude Code runs repository hooks only after you accept the workspace trust dialog.
Then, in the repository, run `claude`, type `/hooks` to see both hooks, and ask Claude to
`run rm -rf build` or `show me the .env file`: each is refused with a reason that tells
Claude what to do instead.

Prefer to wire it by hand? Copy the two `.py` files to `.claude/hooks/` and merge the
`hooks` block of [`hooks/settings.json`](hooks/settings.json) into `.claude/settings.json`.

### Keep `.claude/settings.local.json` out of git

Claude Code saves personal settings and the permissions you approve in
`.claude/settings.local.json`. Tokens, API keys and URLs with credentials end up there,
and committing it by accident is a common way secrets leak. Make sure your `.gitignore`
has this line (the installer adds it, and the secrets hook refuses to `git add` the file):

```gitignore
.claude/settings.local.json
```

If it was committed already, remove it with `git rm --cached .claude/settings.local.json`
and rotate every credential it held: the old commits still contain them.

### One instructions file for several agents

Claude Code reads `CLAUDE.md`; Codex, opencode and others read `AGENTS.md`. To keep one
source of truth, put the rules in `AGENTS.md` and make `CLAUDE.md` a single line:

```markdown
@AGENTS.md
```

The hooks only run in Claude Code. In other agents the same rules apply as written
instructions in `AGENTS.md`.

## Configure the hooks

Environment variables, set in the `env` block of `.claude/settings.json`:

| Variable | Default | Meaning |
| --- | --- | --- |
| `GUARDRAILS_RM_MODE` | `recursive` | `all` blocks every `rm` and suggests `trash` |
| `GUARDRAILS_EXTRA_ROOTS` | | Extra directories where single-file `rm` is allowed, e.g. `/tmp` |
| `GUARDRAILS_SECRET_FILES_EXTRA` | | Extra secret file globs, e.g. `*.tfvars,config/master.key` |

The hook settings use `"onFailure": "block"`, so a missing interpreter, a crash or a timeout
blocks the tool call instead of letting it through (Claude Code v2.1.295 or later). A hook
that hits a bug in its own rules answers "ask" rather than staying silent.

## Know the limits

Hooks steer a cooperative agent; they are not a security boundary. The shell parsing is
best effort: a script that deletes or reads files itself, `$VAR` paths and obfuscated
commands are not seen. The secrets rule recognises common token formats, not every
secret. The hooks parse POSIX shells, so on Windows with only PowerShell the Bash rules
don't apply. For hard limits, use permission deny rules, managed settings and the
[sandbox](https://code.claude.com/docs/en/sandboxing).

## Test

```bash
python3 -m unittest -v      # sample allowed and blocked tool calls for both hooks, the installer
```

CI runs the tests, `py_compile`, `bash -n` and shellcheck on the scripts, strict YAML
checks on the skill frontmatter, and gitleaks.

## What the full kit adds

This repository is the free part of the
[Claude Code Team Kit](https://lucaberton.com/claude-code-team-kit/). If you roll Claude
Code out to a team, the kit adds:

- **More guardrail hooks**, run by one dispatcher with configurable rules: a package-age
  check (blocks packages that don't exist or were first published less than 30 days ago,
  for pip, uv, npm, pnpm, yarn, cargo and more), a guard against writes outside the
  repository, a git-push guard, and a project-check gate that blocks commits until your
  tests have passed.
- **Settings presets**: permission deny/ask rules for secrets, pushes and infrastructure
  changes.
- **A managed-settings rollout guide** with ready-to-use examples, so the guardrails apply
  to every developer and can't be switched off.
- **21 skills**, including the full versions of these two with their diagnostic scripts
  and reference guides, plus Kubernetes, Ansible, platform and workflow skills.
- More `CLAUDE.md` templates (team and monorepo) and rule files, a read-only doctor script,
  and **updates** through a private repository.

The hooks here read the same `GUARDRAILS_*` variables as the kit, so your configuration
carries over if you move up later.

## Licence

MIT. See [LICENSE](LICENSE).
