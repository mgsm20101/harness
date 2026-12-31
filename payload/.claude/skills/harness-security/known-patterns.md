# Patterns to look for, by stack
What to look for in the code, with one real advisory as an example. This is not a list of current vulnerabilities: new ones appear every week, so the audit tool and the live advisory decide (SKILL.md, step 2). The examples were compared with GitHub Advisories and NVD on 2026-12-31. Read the advisory again before you quote it.

| Stack | Look for | Example: affected → fixed |
|---|---|---|
| React Server Components, Next.js | server actions and `use cache` functions that trust their arguments; a server action without its own sign-in and permission check | CVE-2025-55182: `react-server-dom-*` 19.0.0, 19.1.0 to 19.1.1, 19.2.0 → 19.0.1, 19.1.2, 19.2.1. GHSA-673q-mjm6-r5xr: `next` 16.0.0 to 16.4.0 → 16.4.1 |
| Image processing (`sharp`, `next/image`) | SVG or images from users sent to a native library; `remotePatterns` that allow any host | GHSA-wq5f-xc86-pv6w (librsvg CVE-2026-96889): `sharp` before 0.35.5 → 0.35.5 |
| Angular | `bypassSecurityTrust*`, `[innerHTML]`, user values in `i18n-*` attributes such as `i18n-href` | CVE-2026-32635: `@angular/core` and `@angular/compiler` → 19.2.20, 20.3.18, 21.2.4; versions 17 and 18 have no fix |
| Angular SSR | server requests built from the incoming URL or `Host` header; allowlists compared as text | CVE-2026-50168: `@angular/platform-server` → 19.2.23, 20.3.22, 21.2.15; 18 and older have no fix |
| ASP.NET Core | missing `[Authorize]` or a missing owner check on an ID from the route; `FromSqlRaw` with joined strings; Data Protection keys in the repository | CVE-2026-40372: `Microsoft.AspNetCore.DataProtection` 10.0.0 to 10.0.6 → 10.0.7. CVE-2026-45591: ASP.NET Core runtime → 8.0.28, 9.0.17, 10.0.9 |
| Django | `raw()`, `extra()`, `mark_safe`, file names taken from a request, `DEBUG = True` | CVE-2026-124827 (GeoDjango `RasterField` only): → 5.2.20, 6.0.11, 6.1.4 |
| FastAPI, Flask | routes without the sign-in dependency, `pickle` or `yaml.load` on input, admin add-ons that are no longer maintained | none: check each add-on by itself, because an advisory for an add-on is often reported as one for the framework |
| Python packages with native code | old wheels of `cryptography`, `brotli`, `pillow`, `pyarrow` | CVE-2026-39892: `cryptography` 45.0.0 to 46.0.6 → 46.0.7 |
| Runtimes with built-in compression | decompressing data from users without a size limit; a runtime older than its last security release | CVE-2026-111497 (in CISA KEV): Brotli 1.0.3 to 1.2.0 → 1.2.1. It is also built into Node.js and .NET; use the vendor's fixed release |
| MCP servers and AI agents | tools that run shell commands, tool descriptions or repository text treated as instructions, servers without a pinned version | CVE-2025-6514: `mcp-remote` 0.0.5 to 0.1.15 → 0.1.16 |
| Gateways in containers | an internal service that assumes the network is trusted; a sign-in check that is only active in one mode | CVE-2026-76092: MCP Gateway 0.25.0 to 0.43.0 → 0.43.1 |
| GitHub Actions | actions pinned to a tag instead of a full commit SHA, `pull_request_target` that checks out the pull request, `${{ github.event.* }}` inside `run:`, no `permissions:` block | none |
| Docker | `USER root`, secrets in `ENV` or `ARG`, base images without a digest, a mounted Docker socket | none |
