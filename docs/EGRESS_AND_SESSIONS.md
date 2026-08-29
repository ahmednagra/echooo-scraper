# Egress and sessions

Addresses and identities. Two resources, deliberately kept apart.

## Why they are separate

An **identity** is a cookie jar, csrf and auth tokens, and a header profile.
An **egress** is a network address.

They are different resources with different lifetimes: an identity outlives any single
address, and one address serves many identities over time. Conflating them means a
single challenge burns a healthy address, and a single block burns a warm cookie jar.

Two independent systems arrived at this split for the same reason — Crawlee ships
`SessionPool` alongside a distinct `ProxyConfiguration`, and TikTok-Api maintains a
session pool where each session carries its own cookies, tokens and proxy with
`is_valid` health tracking. When two mature codebases converge on a boundary
independently, the boundary is real.

| Module | Owns | Status |
|---|---|---|
| `app/Egress/SessionPool.py` | Identities, health, recovery, persistence | `BUILT` |
| `app/Egress/EgressPool.py` | Addresses, cost accounting | `BUILT` |
| `app/Egress/TokenBucket.py` | Per-address request budget | `BUILT` |
| `app/Egress/Providers/` | Where addresses come from | `direct` only |

## Sticky binding

While an identity is healthy it keeps its address.

The cookies were issued *to* that address. Rotating the address underneath a live
cookie jar is itself a detection signal — the platform sees one session apparently
teleporting between networks. `AsyncioFetchClient._attempt()` binds them on first use
and leaves them bound until one or the other is retired.

## Session health

```
consecutive_failures >= 3   ->  retire
CHALLENGE                   ->  retire immediately, one strike
OK                          ->  reset the failure streak to zero
```

A challenge is a single-strike retirement because the identity is already proven dead;
retrying it wastes budget and teaches the platform your rotation pattern.

When every identity in a pool is retired, `recover()` replaces them all — mirroring
TikTok-Api's `_recover_sessions()`. Pools are fixed size (default 8) rather than
unbounded: a fresh identity per request is as anomalous as one identity for a million,
and warming a session has a cost worth amortising.

`dump()` / `load()` persist warm identities across restarts, as instagrapi does with
its settings file. A process restart should not cost you every warm cookie jar.

## Budgets: count requests, not latency

`TokenBucket` gives each address a request budget per platform.

This deliberately replaces latency-based throttling (Scrapy's AutoThrottle). **Under
throttle, Instagram returns HTTP 200 with an empty body, fast.** Latency stays flat
while the success rate collapses, so a latency-reactive throttle sees a healthy system
and speeds up into a wall.

```python
TokenBucket.per_hour(requests_per_hour=60, burst=5)
```

Budgets live in `config/platforms.py`, not in code, so tightening a rate is a config
change rather than a deploy.

### Budget the subject the platform actually meters

Platforms do not all meter the same thing. Budgeting the wrong subject means the
counter you keep and the counter they keep diverge, and you find out by being blocked.

| Platform | Metered per | Consequence |
|---|---|---|
| Instagram | IP address | Needs a large address pool |
| YouTube | Cloud project | Needs projects; **no proxy at all** |
| Reddit, GitHub | Credential | Needs accounts, not addresses |

The list of meterable subjects is closed, not free text — `platform`, `egress`,
`credential`, `app_project`, `account_session`, `origin_host`, `device`, `endpoint`.
A closed list is how platform #14 is stopped from inventing a private dimension that
nothing budgets for.

> Budgeting per worker or per proxy *setting* is the classic error. The worker is not
> what gets blocked. Put one gateway in front of thirty addresses and the platform
> counts all thirty as one.

## Providers

| Provider | Status | Use for |
|---|---|---|
| `direct` | `BUILT` | Official quota-bound APIs (YouTube), and local development |
| `residential` | `DESIGNED` | Bought overflow and hard endpoints |
| `modem_farm` | `DESIGNED` | Self-hosted 4G/LTE. The primary tier at scale |

`direct` is never correct for Instagram at volume. Cloud provider address ranges
(GCP, AWS, Azure ASNs) are pre-classified by Meta; success from a cloud egress address
is near zero regardless of how many you provision. Address *diversity of the right
kind* is the constraint, not address count.

### Why a self-hosted modem farm

At a million accounts a day this is the largest single cost decision.

| | Monthly | Basis |
|---|---|---|
| Bought mobile proxies | ~$19,700 | 3.4 TB at $5.80/GB `ESTIMATE` |
| 100 self-hosted modems | ~$700–1,200 | SIM data plus hosting, capex amortised `ESTIMATE` |

Each modem force-rotates its address on reconnect through the carrier's CGNAT pool, so
100 modems yields thousands of distinct mobile addresses across a day. Mobile addresses
are also the highest-trust tier on Instagram, which is a mobile-first platform.

Both figures are `ESTIMATE`. Before committing capex, run five modems on one carrier for
30 days and measure the real sustained rate — Indian "unlimited" plans commonly throttle
past a threshold, and that threshold sets the whole model.

## Cost accounting belongs here

`EgressPool.stats()` reports attempts, successes, failures, success rate, bytes, and
**bytes per success**.

That last one is the number that matters. A rising failure rate is invisible on a
request counter — the requests still happen, and they still cost money. It only becomes
visible when you divide spend by *successful* records. A silent drift from 90% to 55%
success nearly doubles cost per record while every dashboard built on request counts
looks unchanged.

## Fingerprinting beats header rotation

TLS and HTTP/2 fingerprints — JA3, JA4, the SETTINGS frame — are what actually classify
a client. `requests`, `httpx` and `aiohttp` all carry a Python-shaped signature that
Instagram and TikTok recognise immediately. Rotating user-agent strings on top of that
changes nothing.

`curl_cffi` replays Chrome's real TLS stack. This is not a preference; it is measured.

Against 31 Cloudflare targets, three sweeps, one residential address `UNVERIFIED`
(third-party benchmark, 2026):

| Tool | Passed |
|---|---|
| nodriver — system Chrome over raw CDP | 28/31 |
| **curl_cffi — HTTP only, no JS** | **26/31** |
| Patchright — Playwright with CDP leaks patched | 25/31 |
| Camoufox — Firefox, fingerprint patched in C++ | 25/31 |
| vanilla Playwright | 24/31 |

A 6.4 MB wheel with no JavaScript engine beat a 130 MB patched Chromium. **Browsers are
the narrow exception, not the default.** Where JavaScript is genuinely required — TikTok
mints X-Bogus signatures via `window.byted_acrawler.frontierSign()` — use a browser to
mint the signature and a plain HTTP client for the bulk traffic. Never plain Playwright.
