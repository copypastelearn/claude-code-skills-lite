# Claude Code skills (lite)

Two free Claude Code skills for engineers on company networks. Each one starts with read-only checks, maps the exact error text to its cause and fix, and asks before changing anything.

| Skill | Use it when |
| --- | --- |
| [`claude-code-doctor-lite`](skills/claude-code-doctor-lite/SKILL.md) | Claude Code won't connect, log in or start: ECONNRESET, stalled streams, proxy and TLS errors, "Your organization has disabled Claude subscription access", Remote Control unavailable, duplicate installs, hooks not firing |
| [`corporate-tls-proxy-fixer-lite`](skills/corporate-tls-proxy-fixer-lite/SKILL.md) | `x509: certificate signed by unknown authority`, `SELF_SIGNED_CERT_IN_CHAIN` or `unable to get local issuer certificate` behind a TLS-inspecting proxy (Zscaler, Netskope…), across curl, git, pip, npm, Podman, Docker, Kubernetes, Terraform and Claude Code |

## Install

```bash
git clone https://github.com/copypastelearn/claude-code-skills-lite.git
mkdir -p ~/.claude/skills
cp -R claude-code-skills-lite/skills/* ~/.claude/skills/
```

Start a new Claude Code session and type `/skills`.

## Full version

The [Claude Code Team Kit](https://lucaberton.com/claude-code-team-kit/) adds the read-only diagnostic scripts and reference guides behind these two skills, four more skills (Kubernetes troubleshooting, Kubernetes upgrades, Ansible errors, AAP upgrades), tested guardrail hooks, settings presets, a managed-settings guide and CLAUDE.md templates, with updates through a private repository.

## Licence

MIT. See [LICENSE](LICENSE).
