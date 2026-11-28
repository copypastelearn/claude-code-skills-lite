---
name: corporate-tls-proxy-fixer-lite
description: >-
  Diagnose and fix TLS trust and proxy errors caused by corporate TLS-inspecting (MITM) proxies such
  as Zscaler, Netskope, Blue Coat or Palo Alto, across podman/docker/skopeo, containerd, Kubernetes
  and OpenShift (nodes, pods, registries), git, curl, pip, npm/Node.js, Python requests, Ansible,
  Terraform, Java and Claude Code. Use it whenever the user pastes or describes "x509: certificate
  signed by unknown authority", "tls: failed to verify certificate", "self signed certificate in
  certificate chain", "SELF_SIGNED_CERT_IN_CHAIN", "unable to get local issuer certificate",
  "UNABLE_TO_GET_ISSUER_CERT_LOCALLY", "SSL certificate problem", "[SSL: CERTIFICATE_VERIFY_FAILED]",
  "urlopen error", "server certificate verification failed", "PKIX path building failed",
  "ImagePullBackOff ... x509", Claude Code "ECONNRESET" or certificate errors on a company network, or
  asks how to set HTTPS_PROXY / NO_PROXY / NODE_EXTRA_CA_CERTS / a custom CA bundle, or says "works in
  the browser but not in the terminal" or "only fails on the VPN / office network". Prefer this skill
  over disabling TLS verification.
version: 1.0.0
author: Luca Berton
license: MIT
tags: [tls, proxy, kubernetes, devops]
---

# Corporate TLS proxy fixer

A TLS-inspecting proxy terminates HTTPS, inspects it, and re-signs the traffic with a corporate root CA. Browsers trust that CA because IT pushed it into the OS or browser store. CLI tools often do not: they read a different bundle (Python certifi, Node's built-in list, a container image's bundle, a node's trust store). The fix is always the same: **find the CA that actually signed what the client sees, install it where that client looks, and leave verification on.**

Proxy variables (`HTTPS_PROXY`) only route traffic. They never fix trust. Both may be needed.

## 1. Diagnose first (read-only, in this order)

Do these steps in order:

1. Capture the exact error, the exact command, the tool and its version, and the OS (`cat /etc/os-release`, `sw_vers`, or `ver`).
2. Check the proxy environment the tool will inherit:
   ```bash
   env | grep -iE '^(https?|no|all)_proxy=' ; env | grep -E 'SSL_CERT_|REQUESTS_CA_BUNDLE|CURL_CA_BUNDLE|NODE_EXTRA_CA_CERTS|PIP_CERT|CLAUDE_CODE_CERT_STORE'
   ```
3. Reproduce with curl, which shows where the handshake fails:
   ```bash
   curl -sv -o /dev/null https://<host>/ 2>&1 | grep -iE 'issuer|subject|SSL certificate|error|Connected|proxy'
   ```
   Any HTTP status (200, 401, 403, 404, 405) means network and TLS are fine. A certificate error means trust. A reset or timeout means routing, firewall or proxy policy.
4. See who really signed the certificate:
   ```bash
   openssl s_client -connect <host>:443 -servername <host> -showcerts </dev/null 2>/dev/null \
     | grep -E '^ *[0-9] s:|^ *i:'
   # through an explicit proxy (OpenSSL 1.1.0+):
   openssl s_client -proxy <proxyhost>:<port> -connect <host>:443 -servername <host> -showcerts </dev/null
   ```
   If the top issuer is a company name, "SSL Inspection", Zscaler, Netskope, etc. instead of a public CA, it is interception. Note the issuer of the last certificate printed; that is the CA you need (the proxy often does not send its root).
5. Compare with a host that bypasses the proxy (hotspot, other network), if the user can. Different issuer = interception confirmed.
6. If it is a private registry or internal service (not the proxy), the CA is that service's CA, not the proxy CA. Do not mix them up.

## 2. Decision table (try in this order)

| Symptom / exact text | Likely cause | Fix |
|---|---|---|
| Browser works, CLI fails with `x509: certificate signed by unknown authority`, `unable to get local issuer certificate`, `self signed certificate in certificate chain` | Proxy root CA missing from the OS store or the tool's own bundle | Export CA (3.1), install in OS store (3.2), then tool setting (3.3) |
| OS store fixed, `curl` works, but Python/pip/Node/Java/Claude Code still fails | Tool ships its own bundle | Per-tool setting in 3.3 |
| `podman pull` / `podman login` x509 on `registry.redhat.io` or Docker Hub | Proxy CA not on the host | OS store install, then retry. `--tls-verify=false` is refused by Red Hat registries |
| x509 only for one internal registry | That registry's own CA missing | Per-registry `certs.d` (podman/docker/containerd) or OpenShift `additionalTrustedCA` |
| Pods `ImagePullBackOff` with `x509` in `kubectl describe pod` | Node runtime (containerd/CRI-O) does not trust the CA | containerd `certs.d` per node, or OpenShift cluster CA config |
| App inside a pod fails TLS, image pull is fine | Container image bundle lacks the CA | ConfigMap + mount + env var, or OpenShift injection label |
| Installed a CA, still fails | Wrong CA (registry CA instead of proxy CA), intermediate instead of root, DER instead of PEM, file not `.crt` on Debian/Ubuntu, trust not regenerated, or tool overrides bundle | Re-run step 4, check format with `openssl x509 -in ca.crt -noout -subject -issuer`, regenerate store |
| `ECONNRESET`, `Connection dropped`, `Response stalled mid-stream`, resets with no cert error | Proxy, VPN or firewall killing or inspecting the connection | Proxy settings, ask IT to allow or exempt the host from inspection; see the Claude Code row in 3.3 |
| `Could not resolve host`, `no such host`, `Name does not resolve` | DNS blocked; proxy only handles HTTP(S) | Set `HTTPS_PROXY` so the proxy resolves names, or ask IT for DNS. Not a CA problem |
| `407 Proxy Authentication Required` | Proxy needs credentials | `http://user:pass@proxy:port` in a secret store, never committed |
| Internal hosts break after setting `HTTPS_PROXY` | Internal traffic sent to the proxy | Set `NO_PROXY` (localhost, 127.0.0.1, internal domains, cluster CIDRs, `.svc`, `.cluster.local`) |
| Terraform `registry.terraform.io` unreachable or x509 | Proxy and CA for a Go binary | `HTTPS_PROXY` + CA in OS store (Linux: `SSL_CERT_FILE` also honored) |

## 3. Fix steps

### 3.1 Get the right CA as PEM

Preferred: get the official root CA file from the IT or security team. Otherwise:

- Browser: open any HTTPS site, view certificate, select the **top** (root) certificate in the chain, export as Base64/PEM.
- Windows: `certmgr.msc` -> Trusted Root Certification Authorities -> export as Base-64 X.509.
- macOS (read-only export from the system keychain):
  ```bash
  security find-certificate -a -c "<CA common name>" -p /Library/Keychains/System.keychain > proxy-ca.pem
  ```
- From the wire, only if the proxy sends its root (check that subject == issuer): save the last block printed by `openssl s_client -showcerts`.

Validate before installing:
```bash
openssl x509 -in proxy-ca.pem -noout -subject -issuer -enddate
openssl x509 -inform DER -in proxy-ca.cer -out proxy-ca.pem   # only if the file is DER
```
A root CA has subject equal to issuer. Include intermediates in the bundle if the proxy does not send them.

### 3.2 Install into the OS trust store (ask the user first: needs sudo, changes machine-wide trust)

```bash
# RHEL / CentOS / Fedora / Rocky / Alma
sudo cp proxy-ca.pem /etc/pki/ca-trust/source/anchors/proxy-ca.crt && sudo update-ca-trust
# Debian / Ubuntu / Alpine (file must end in .crt)
sudo cp proxy-ca.pem /usr/local/share/ca-certificates/proxy-ca.crt && sudo update-ca-certificates
# SUSE
sudo cp proxy-ca.pem /usr/share/pki/trust/anchors/proxy-ca.crt && sudo update-ca-certificates
# macOS
sudo security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain proxy-ca.pem
```
On managed laptops, IT may already push the CA via MDM or Group Policy; if so, fix the tool, not the OS.

Resulting bundles tools can point to: RHEL family `/etc/pki/tls/certs/ca-bundle.crt`, Debian family `/etc/ssl/certs/ca-certificates.crt`.

### 3.3 Per-tool trust and proxy settings

Point tools at the **full system bundle**, not at a file holding only the corporate CA, unless the variable is additive (`NODE_EXTRA_CA_CERTS` is). Summary:

| Tool | Trust setting | Proxy |
|---|---|---|
| curl | OS store; `--cacert <bundle>` or `CURL_CA_BUNDLE` | `HTTPS_PROXY`, `NO_PROXY`, `-x` |
| git | OS store; `git config --global http.sslCAInfo <bundle>` | `git config --global http.proxy http://proxy:port` or env |
| pip >= 24.2 | Uses OS store by default; else `pip --cert <bundle>` / `PIP_CERT` | env vars or `--proxy` |
| Python requests | `REQUESTS_CA_BUNDLE=<bundle>` (requests uses certifi, not the OS store) | env vars |
| Node.js / npm | `NODE_EXTRA_CA_CERTS=<pem>` (adds to defaults); npm `cafile` | env vars; npm `proxy` / `https-proxy` |
| Go tools (Terraform, podman, kubectl, helm) on Linux | OS store or `SSL_CERT_FILE` / `SSL_CERT_DIR` | env vars |
| podman / skopeo / buildah | OS store, or `/etc/containers/certs.d/<registry>/ca.crt` | env vars |
| Docker | OS store (restart daemon) or `/etc/docker/certs.d/<registry[:port]>/ca.crt` | daemon proxy config |
| Java | `keytool -importcert` into a truststore | `-Dhttps.proxyHost` / `-Dhttps.proxyPort` |
| Ansible | OS store on controller and targets; `ca_path` on `uri` / `get_url` | `environment:` with `https_proxy` / `no_proxy` |
| Claude Code | Trusts bundled + OS store by default; `NODE_EXTRA_CA_CERTS`; `CLAUDE_CODE_CERT_STORE` | `HTTPS_PROXY`, `NO_PROXY` (no SOCKS) |

Kubernetes and OpenShift (nodes, pods, registries): any change to nodes, `proxy/cluster`, `image.config.openshift.io/cluster`, DaemonSets in `kube-system`, or containerd restarts changes shared state: **ask the user first**, and schedule node-rebooting changes in a maintenance window.

### 3.4 Temporary test only

To prove the problem is trust (not routing), a one-off insecure call is acceptable **only** as a clearly labelled, temporary test, never as the fix and never committed: `curl -k`, `podman pull --tls-verify=false` (fails for Red Hat registries by design), Ansible `validate_certs: false`. Remove it right after the test. Never set `NODE_TLS_REJECT_UNAUTHORIZED=0`, `GIT_SSL_NO_VERIFY`, `http.sslVerify false`, pip `--trusted-host` or `insecureSkipVerify` as a fix.

## 4. Verify

```bash
openssl s_client -connect <host>:443 -servername <host> </dev/null 2>/dev/null | grep 'Verify return code'
# expect: Verify return code: 0 (ok)
curl -sv -o /dev/null https://<host>/ 2>&1 | grep -E 'SSL certificate verify ok|HTTP/'
```
Then rerun the **original failing command** with the same user, shell and environment (sudo, CI runners, containers, systemd services and IDEs often have a different environment). Per tool: `git ls-remote https://<host>/<repo>`, `pip download <pkg> --no-deps -d /tmp/x`, `node -e "fetch('https://<host>').then(r=>console.log(r.status))"`, `podman pull <image>`, `kubectl run` test pod, `claude --debug` and look for `CA certs: Appended extra certificates from NODE_EXTRA_CA_CERTS` in the debug log, or `/status`.

## 5. Escalate / do not

Escalate to IT or security when: you cannot obtain the root CA; the proxy requires NTLM/Kerberos auth the tool cannot do; the proxy resets connections even with the CA installed (ask for an inspection exemption for that host, for example `api.anthropic.com:443`); DNS for external hosts is blocked; a pinned-certificate client cannot work through inspection.

Do not:
- Disable TLS verification as a fix, globally or in committed config.
- Replace a tool's bundle with a file holding only the corporate CA (public sites then break).
- Install the internal registry CA when the error comes from the proxy, or the other way round.
- Commit proxy passwords or CA private keys. A CA certificate is public; a key is not.
- Edit managed/org settings, `proxy/cluster`, node trust stores or control-plane components without the user's explicit approval.
- Mount a ConfigMap over a whole `/etc/ssl/certs` directory in a pod; use `subPath` or a merged bundle.

## Sources

- https://kubernetes.recipes/recipes/troubleshooting/podman-tls-x509-corporate-proxy/
- https://kubernetes.recipes/recipes/security/custom-ca-kubernetes/
- https://kubernetes.recipes/recipes/security/custom-ca-openshift/
- https://kubernetes.recipes/recipes/security/openshift-custom-ca-registry/
- https://kubernetes.recipes/recipes/configuration/containerd-certs-d-registry-ca-trust/
- https://kubernetes.recipes/recipes/troubleshooting/imagepullbackoff-troubleshooting/
- https://kubernetes.recipes/recipes/deployments/skopeo-container-image-operations/
- https://lucaberton.com/blog/claude-code-econnreset-fix/
- https://lucaberton.com/blog/fix-rhel-8-downloading-metadata-repository-error/
- https://www.ansiblepilot.com/articles/ansible-troubleshooting-urlopen-error
- https://terraformpilot.com/articles/fix-terraform-error-provider-registry-not-reachable
- Official docs checked: Claude Code enterprise network configuration https://code.claude.com/docs/en/network-config ; pip HTTPS certificates https://pip.pypa.io/en/stable/topics/https-certificates/
- Further official references: git-config `http.sslCAInfo` https://git-scm.com/docs/git-config ; Node.js `NODE_EXTRA_CA_CERTS` https://nodejs.org/api/cli.html ; containerd hosts configuration https://github.com/containerd/containerd/blob/main/docs/hosts.md ; containers-certs.d(5) https://github.com/containers/image/blob/main/docs/containers-certs.d.5.md
