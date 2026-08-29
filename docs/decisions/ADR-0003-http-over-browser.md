# ADR-0003 — HTTP client with TLS impersonation, not a browser

**Status:** Accepted · `RUNNING`
**Date:** 30 August 2026

## Context

Platforms detect automation at several layers. The intuition is that beating detection
requires a real browser. That intuition is expensive and, measured, wrong.

## Decision

`curl_cffi` with Chrome TLS impersonation is the default transport, against the
platform's internal JSON endpoints. A browser is used only where JavaScript is
genuinely required to mint a value — and then only to mint it, never for bulk traffic.

## Evidence

**Detection happens at the TLS layer, not the user-agent string.** JA3, JA4 and the
HTTP/2 SETTINGS frame classify a client before any header is read. `requests`, `httpx`
and `aiohttp` all carry a Python-shaped signature that Instagram and TikTok recognise
immediately; rotating user-agents on top changes nothing.

**Browsers do not win.** 31 Cloudflare targets, three sweeps, one residential address
`UNVERIFIED`:

| Tool | Passed |
|---|---:|
| nodriver — system Chrome over raw CDP | 28/31 |
| **curl_cffi — HTTP only, no JS** | **26/31** |
| Patchright | 25/31 |
| Camoufox | 25/31 |
| vanilla Playwright | 24/31 |

A 6.4 MB wheel with no JavaScript engine beat a 130 MB patched Chromium.

**The cost gap is enormous.** `MEASURED` / `ESTIMATE`:

| | Wire bytes/profile | Throughput/instance |
|---|---:|---|
| Rendered HTML via browser | ~1 MB `ESTIMATE` | 0.5–2 req/s, 300 MB–1 GB RAM |
| Internal JSON via curl_cffi | 86 KB `MEASURED` | limited only by rate budget |

At a million a day that is roughly 42 TB/month against 3.6 TB/month — and $3–8k/month
of browser compute against a few hundred.

**yt-dlp ships `networking/_curlcffi.py` and an `impersonate.py` layer** across 1,000+
sites. `curl_cffi`, `tls-client` and `primp` all produce a correct real-Chrome JA4 in
2026 benchmarks; `curl_cffi` is chosen for its requests-compatible API and precompiled
binaries.

## Consequences

**Good.** An order of magnitude less bandwidth and compute; no browser fleet to
operate; JSON shapes change less often than DOM, so parsers live longer.

**Cost.** Endpoints must be discovered rather than read from documentation, and they
are undocumented and unstable. Signature schemes (TikTok's X-Bogus via
`window.byted_acrawler.frontierSign()`) still need a JS runtime.

**Rule.** Where a browser is unavoidable, use Patchright as the drop-in and nodriver as
the escalation. **Never plain Playwright** — it is last in the benchmark and its CDP
leaks are exactly what gets detected.
