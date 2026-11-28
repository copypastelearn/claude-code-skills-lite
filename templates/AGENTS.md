# AGENTS.md

<!-- Repository instructions for AI coding agents. Codex, opencode and other agents that
     support AGENTS.md read this file. Claude Code reads CLAUDE.md instead: to keep one
     source of truth, make CLAUDE.md a single line, @AGENTS.md, which imports this file.
     Some tools pass HTML comments through to the model, so keep comments short.
     Replace every <placeholder>, delete what doesn't apply, keep it under ~150 lines. -->

## Project

<One paragraph: what this repository is, who uses it, and what must never break.>

| | |
|---|---|
| Language / runtime | <e.g. Python 3.12, Node 22> |
| Install | `<e.g. uv sync / pnpm install>` |
| Run locally | `<e.g. make dev>` |
| Tests | `<e.g. pytest -q / pnpm test>` |
| Lint and format | `<e.g. ruff check . && ruff format --check .>` |
| Type check | `<e.g. mypy src / pnpm tsc --noEmit>` |

## Layout

- `<src/>`: <what lives here>
- `<tests/>`: <unit tests mirror src/; integration tests in tests/integration/>
- `<docs/>`: <user docs; decision records in docs/adr/>
- Generated, don't edit by hand: `<e.g. src/api/generated/, *.lock>`

## How to work here

### Think before coding
- If the request is ambiguous, ask. Don't pick one interpretation silently.
- State your assumptions before writing code. If a simpler approach exists, say so.

### Keep changes small and surgical
- Change only what the task needs. Don't reformat or refactor neighbouring code.
- Match the existing style, naming and error handling of the file you are in.
- No new abstractions, options or dependencies the task didn't ask for.
- If you notice unrelated problems, list them at the end; don't fix them in the same change.

### Verify, don't assume
- "Fix the bug" means: write a test that reproduces it, then make it pass.
- "Add a feature" means: tests for the new behaviour, including one failure case.
- Run the tests and the linter before you say a task is done, and report the actual result.

## Conventions

- Branches: `<feat/short-name>`, `<fix/short-name>`. Never commit to `<main>` directly.
- Commits: `<Conventional Commits: feat: / fix: / docs: / chore:>`, one logical change each.
- <Error handling rule, e.g. "raise domain errors from src/errors.py; never bare except">
- <Logging rule, e.g. "use the structured logger in src/log.py; no print()">
- <Config rule, e.g. "settings come from environment variables via src/config.py">

## Safety rules

Follow these in every tool. In Claude Code, hooks in `.claude/hooks/` enforce them; if a
hook or a reviewer refuses an action, read the reason and follow it. Don't look for
another way to do the same thing.

- No recursive `rm`, `find -delete` or `git clean -f`, and no `rm` outside this repository.
  Delete files one by one inside the repo, or ask.
- Never read `.env`, key or credential files, and never write credentials into files.
  Use environment variables and commit only `.env.example` with placeholders.
- Personal agent settings (for example `.claude/settings.local.json`) stay out of git:
  tokens and API keys end up in them.

## Never

- Commit secrets, `.env` files, personal agent settings, credentials or customer data.
- Disable, skip or delete a failing test to make a build pass.
- <Your own hard rules, e.g. "change a database migration that has already been released">
