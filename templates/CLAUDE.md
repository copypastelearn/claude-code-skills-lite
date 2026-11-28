# CLAUDE.md

<!-- Repository instructions for Claude Code. Claude Code loads this file at the start of
     every session in this repository. HTML comments like this one are for maintainers:
     Claude Code strips them before the file reaches the model, so they cost no context.
     Replace every <placeholder>, delete what doesn't apply, keep it under ~150 lines.
     Using other coding agents too? Keep the shared rules in AGENTS.md and make this file
     a single line: @AGENTS.md  (Claude Code imports the file it points to). -->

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

## Guardrails (enforced by hooks)

The hooks in `.claude/hooks/` enforce these rules. If a hook denies a call, read the
reason and follow it. Don't look for another way to do the same thing.

- No recursive `rm`, `find -delete` or `git clean -f`, and no `rm` outside this repository.
  Delete files one by one inside the repo, or ask.
- Never read `.env`, key or credential files, and never write credentials into files.
  Use environment variables and commit only `.env.example` with placeholders.

## Secrets

- Personal settings go in `.claude/settings.local.json`. It is listed in `.gitignore`;
  keep it there, because tokens and API keys end up in it.
- Never paste a real token into code, tests, fixtures, docs or commit messages.

## Never

- Commit secrets, `.env` files, `.claude/settings.local.json`, credentials or customer data.
- Disable, skip or delete a failing test to make a build pass.
- <Your own hard rules, e.g. "change a database migration that has already been released">
