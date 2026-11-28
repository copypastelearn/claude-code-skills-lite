---
name: claude-code-doctor-lite
description: >-
  Diagnose and fix Claude Code CLI failures and apply the fix in the right order. Use whenever Claude
  Code (the `claude` CLI) won't connect, won't log in, won't start or behaves oddly, including "API
  Error: Connection dropped (ECONNRESET)", "Unable to connect to API", "Connection lost mid-response",
  "The response above may be incomplete", "Response stalled mid-stream", "SELF_SIGNED_CERT_IN_CHAIN",
  "UNABLE_TO_GET_ISSUER_CERT_LOCALLY", "Couldn't connect through your proxy", "Your organization has
  disabled Claude subscription access for Claude Code", "This organization has been disabled", "Your
  ANTHROPIC_API_KEY belongs to a disabled organization", "403 Request not allowed", "Remote Control is
  disabled by your organization's policy", "Remote Control requires a claude.ai subscription", "Agent
  process failed to restart after 5 consecutive crashes", "Apple could not verify claude is free of
  malware", Homebrew cask vs npm conflicts, two versions of claude, hooks not firing, or "You've hit
  your session limit". Also use when someone says "claude code is broken", "my subscription isn't
  being used", "claude doctor says…", or asks why Claude Code ignores their proxy or login.
version: 1.0.0
author: Luca Berton
license: MIT
tags: [claude-code, troubleshooting, devops]
---

# Claude Code doctor

Find out which layer is failing (install, credentials, org policy, network/TLS,
local config) before changing anything. Most failures are one of six causes,
and each has a different owner: the user, IT/network, or the org admin.

## 1. Diagnose first (read-only, in this order)

1. Get the exact error text and when it happens (startup, login, mid-answer,
   `/remote-control`). Ask for it if the user only says "it's broken".
2. Run Claude Code's own checks:
   ```bash
   claude --version
   claude doctor            # shell; read-only, works even if a session won't start
   ```
   Inside a session: `/status` (active credential, org, proxy, settings sources),
   `/doctor`, `/mcp`, `/hooks`.
3. Check https://status.anthropic.com. If there is an active incident, wait and
   retry; do not change the machine.

## 2. Decision table (try fixes in the order listed)

| Symptom / exact text | Likely cause | Fix, in order |
|---|---|---|
| `Connection dropped (ECONNRESET)`, `Request timed out`, `Can't reach the API server (ENOTFOUND)`, `No internet route (EHOSTUNREACH)` | VPN, proxy, firewall, DNS, flaky network | Retry after restart; drop VPN / try another network; curl test; set `HTTPS_PROXY`; ask IT to allow 443 to the required hosts |
| `Connection lost mid-response` / `The response stopped arriving` / `Response stalled mid-stream` (`... may be incomplete`) | Stream cut or idled out by proxy/VPN/sleep | Retry the turn; treat last block as suspect; fix the network path; split long tasks |
| `SELF_SIGNED_CERT_IN_CHAIN`, `UNABLE_TO_GET_ISSUER_CERT_LOCALLY`, `SSL certificate verification failed` | TLS-inspecting corporate proxy | Get the CA PEM from IT; `NODE_EXTRA_CA_CERTS`; or install CA in OS store |
| `Couldn't connect through your proxy (ERR_PROXY_TUNNEL)`, `API returned an empty or malformed response (HTTP 200)` | Wrong proxy URL/credentials, captive portal, proxy blocking host | Fix proxy URL (full `http://host:port`), sign in to portal, ask IT to allow the host |
| curl works but Claude Code fails | Leftover `ANTHROPIC_BASE_URL`, proxy vars in settings `env`, stale VPN interface, Docker Desktop intercepting | Inspect env and settings `env` blocks |
| `This organization has been disabled` / `Your ANTHROPIC_API_KEY belongs to a disabled organization` / subscription "not used" / unexpected API billing | Stale `ANTHROPIC_API_KEY` (or token, `apiKeyHelper`) outranks `/login` | Unset it and remove it from shell profile / `.env` / settings `env`; `/status` |
| `Your organization has disabled Claude subscription access for Claude Code` | Server-side org setting | Do not bypass. Draft the admin request; use only an admin-approved credential path |
| `Your organization has disabled API key authentication` | Console org turned keys off | Unset `ANTHROPIC_API_KEY` / remove `apiKeyHelper`, then `/login` |
| `403 Request not allowed`, `Claude Code access has not been granted for this account` | Inactive plan, missing Console role, custom role, proxy | Check plan; admin assigns "Claude Code"/"Developer" role or custom role |
| `Remote Control is disabled by your organization's policy` | Org toggle off, `disableRemoteControl` managed setting, custom roles, ZDR/HIPAA | Draft the admin request |
| `Remote Control requires a claude.ai subscription` / `full-scope login token` / `only available ... via api.anthropic.com` / `requires feature-flag evaluation` | API key, setup-token, Bedrock/Vertex/Foundry or `ANTHROPIC_BASE_URL`, flag-disabling env var | `claude auth login` with claude.ai; remove the variable the message names |
| `Agent process failed to restart after 5 consecutive crashes`, crashes at startup, high memory | Hook / MCP server / plugin failing, invalid settings, OOM, bad build | `claude --safe-mode`; `claude doctor`; re-enable one by one; `/compact`; update or roll back |
| Two versions, wrong version, `brew install` refuses, update does nothing | Duplicate installs (native + npm + Homebrew + legacy) | Keep one install |
| Crash right after launch via Node (old npm install, very new Node) | JS-based npm install on unsupported Node | Remove npm install, use native installer or Homebrew cask |
| `Apple could not verify "claude" is free of malware` | Gatekeeper quarantine | Verify signature; reinstall from official source; "Open Anyway" |
| Hook never fires | Hook in wrong file, array/lowercase matcher, bad path, not executable | `/hooks`; fix in `settings.json`; `claude --debug`; see step 3 |
| `You've hit your session limit` / `weekly limit` / `Opus limit` | Plan usage window exhausted | Wait for reset shown; `/usage`; for model limits switch with `/model` |

## 3. Fix steps

Network and TLS
```bash
curl -sS -o /dev/null -w '%{http_code}\n' --max-time 15 https://api.anthropic.com
```
Any HTTP code (404, 405, 401) means reachable: look at Claude Code config, not
the network. `000` plus a TLS error or reset: network path. Then:
- Proxy: `export HTTPS_PROXY=http://proxy.example.com:8080` (full URL, no SOCKS).
- Corporate CA: `export NODE_EXTRA_CA_CERTS=/path/to/corporate-ca.pem`.
- Make it permanent for all sessions (including background agents) in the
  `env` block of `~/.claude/settings.json`: show the diff and ask the user first.
- Restart Claude Code: shell variables are read once at startup.
- Never set `NODE_TLS_REJECT_UNAUTHORIZED=0`.

Credential overriding the subscription
```bash
env | grep -E '^(ANTHROPIC_|CLAUDE_CODE_USE_|CLAUDE_CODE_OAUTH_TOKEN)' | cut -d= -f1
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
claude
```
Then find and remove the `export` lines (shell profile, `.env`, settings `env`): ask the user first, the key may be intentional for CI.
In the session: `/status`; if the old credential persists, `/logout` then `/login`.

Organization disabled subscription access
- Explain: this is a server-side setting of the user's organization; nothing
  local can change it and nothing local should try.
- Draft a short request to the admin: the exact error text, what Claude Code is
  needed for, and which approved path to enable (subscription seat, Console role,
  cloud provider or gateway).
- Configure an API key, Console role, cloud provider or gateway only when the
  admin names it as the approved path.

Remote Control not available
- Match the exact message to the decision table above.
- User-side fixes: `claude auth login` with the claude.ai option; unset the
  variable the message names; `claude auth logout` + `claude auth login` to
  refresh entitlements; update Claude Code.
- The org toggle is at `https://claude.ai/admin-settings/claude-code` (Owner only).
- Org toggle, custom roles, managed `disableRemoteControl`, ZDR/HIPAA: admin
  only. Draft the request; do not edit managed settings.

Install conflicts
- `which -a claude` must end up with one entry. Pick one method (native
  recommended), then remove the others with `npm uninstall -g @anthropic-ai/claude-code`,
  `rm -rf ~/.claude/local`, or `brew uninstall --cask claude-code`.
  Ask the user first before each removal.
- Do not uninstall or relink the system Node to fix Claude Code.

Crash loop / hooks
- `claude --safe-mode` to confirm a customization is responsible.
- `claude doctor` lists invalid settings files. Hooks belong under `"hooks"` in
  `~/.claude/settings.json`, `.claude/settings.json` or
  `.claude/settings.local.json`, not in `~/.claude.json` or a standalone file.
- Matcher is one case-sensitive string: `"Edit|Write"`, `"Bash"`.
- Hook script must exist and be executable; for PreToolUse, exit code 2 blocks and other non-zero
  codes do not block. Watch it live with `claude --debug` (log under
  `~/.claude/debug/`).
- Editing a shared `.claude/settings.json` changes the team's config: ask first.

## 4. Verify

- `claude doctor` reports no invalid settings and one installation.
- `/status` shows the intended credential (subscription vs API key vs provider),
  the right organization, and the expected `Proxy` row.
- Send a short prompt in a fresh session; for stalls, run a longer task once.
- Remote Control: `/remote-control` prints a session URL that opens at claude.ai/code.
- Hooks: `/hooks` lists the hook, and a test tool call shows it in the `--debug` log.

## 5. Escalate / do not

Escalate to:
- Org admin/Owner: subscription access disabled, Remote Control toggle,
  custom roles, Console roles, `forceLoginMethod`/`forceLoginOrgUUID`, usage credits.
- IT/network: TLS interception CA bundle, proxy allowlist, firewall, MDM
  `disableRemoteControl`, Gatekeeper policy on managed Macs.
- Anthropic support: account or billing problems; admin cannot find the toggle;
  persistent errors on a clean network with a clean config (`/feedback`).

Do not:
- Work around an org policy: no personal API keys, other accounts, or edits to
  managed settings (`/Library/Application Support/ClaudeCode/`, `/etc/claude-code/`).
- Print, paste or commit API keys or tokens; show variable names only.
- Disable TLS verification or use `NODE_TLS_REJECT_UNAUTHORIZED=0`.
- Use `sudo npm install -g`, or remove installs, profile lines or settings
  without the user's OK.
- Share a `.heapsnapshot` (it contains the conversation and credentials); only
  `-diagnostics.json` is safe to attach.
- Reinstall as a first step: most failures are credentials, policy or network.

## Sources

Articles:
- https://lucaberton.com/blog/claude-code-econnreset-fix/
- https://lucaberton.com/blog/fix-claude-code-subscription-disabled-copilot-credit-limit/
- https://lucaberton.com/blog/claude-code-remote-control-enable-2026/
- https://lucaberton.com/blog/fix-claude-code-homebrew-macos-node-26-install/
- https://lucaberton.com/blog/claude-code-enterprise-setup-authentication-mcp-guide/
- https://lucaberton.com/blog/claude-code-pretooluse-hooks-policy-guardrails/
- https://lucaberton.com/blog/claude-code-usage-limits-explained/
- https://lucaberton.com/blog/claude-code-shell-commands-only-available-local-sessions/

Official docs checked:
- https://code.claude.com/docs/en/authentication
- https://code.claude.com/docs/en/errors
- https://code.claude.com/docs/en/network-config
- https://code.claude.com/docs/en/troubleshooting
- https://code.claude.com/docs/en/troubleshoot-install
- https://code.claude.com/docs/en/remote-control
- https://code.claude.com/docs/en/debug-your-config
- https://code.claude.com/docs/en/setup
- https://code.claude.com/docs/en/managed-settings
- https://code.claude.com/docs/en/settings-reference
