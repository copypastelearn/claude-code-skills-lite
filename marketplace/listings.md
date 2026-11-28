# Marketplace listings

Same text for SkillHQ and MCP Market. Price: free (funnel for the Claude Code Team Kit).

## claude-code-doctor-lite
- Category: developer tools / devops
- Tags: claude-code, troubleshooting, devops
- Title: Claude Code Doctor (lite)
- Short: Fix Claude Code connection, login, proxy, org-policy and install errors, starting from the exact error message.
- Long: Paste the error and Claude finds which layer is failing (install, credentials, org policy, network/TLS or local config) with read-only checks first. A decision table covers ECONNRESET, stalled streams, self-signed certificate errors, proxy tunnels, "organization has disabled subscription access", 403s, Remote Control messages, crash loops, duplicate installs, Gatekeeper and hooks that never fire. It never bypasses an admin policy and drafts the request to your admin instead.

## corporate-tls-proxy-fixer-lite
- Category: developer tools / devops
- Tags: tls, proxy, kubernetes, devops
- Title: Corporate TLS Proxy Fixer (lite)
- Short: Fix x509 / self-signed certificate errors behind Zscaler, Netskope and other TLS-inspecting proxies, without turning verification off.
- Long: Claude identifies the CA that really signed the connection with openssl, installs it in the right trust store for your OS, then sets each tool (curl, git, pip, requests, Node/npm, Go tools, Podman, Docker, Java, Ansible, Claude Code). It covers HTTPS_PROXY / NO_PROXY, 407s, DNS-blocked networks and image pulls in Kubernetes and OpenShift, and verifies with the original failing command.
