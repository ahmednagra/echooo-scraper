# echooo-scraper

Multi-platform social account data API. Takes a handle, numeric id or profile URL
plus a platform, returns a normalised account snapshot.

Standalone service with its own PostgreSQL. No dependency on `echooo-backend`.

```bash
python -m venv .venv && ./.venv/Scripts/pip install -e ".[dev]"
cp .env.example .env
make test
PYTHONPATH=. python scripts/benchmark_runtimes.py --handles nasa,natgeo --runtime asyncio
```

## Documentation

Full documentation is in [`docs/`](docs/README.md).

| Document | Read it when |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | You want the shape — layers, boundaries, the two rules |
| [ADDING_A_PLATFORM](docs/ADDING_A_PLATFORM.md) | Onboarding platform #2 and after. Start here |
| [OUTCOMES](docs/OUTCOMES.md) | You need to know what happens when a capture fails |
| [PLATFORM_CONTROL](docs/PLATFORM_CONTROL.md) | Stopping a platform right now, without a deploy |
| [EGRESS_AND_SESSIONS](docs/EGRESS_AND_SESSIONS.md) | Rate limits, addresses, blocking, throughput |
| [STORAGE_AND_REPLAY](docs/STORAGE_AND_REPLAY.md) | Changing a parser, or recovering from a defect |
| [MEASUREMENTS](docs/MEASUREMENTS.md) | **Before quoting any number in a plan or contract** |
| [CAPACITY](docs/CAPACITY.md) | Sizing infrastructure, or "can we do a million a day" |
| [decisions/](docs/decisions/) | Why something is the way it is, before you change it |

Those documents label every number `MEASURED` / `DERIVED` / `ESTIMATE` / `UNVERIFIED`
and every component `RUNNING` / `BUILT` / `DESIGNED` / `RESEARCHED`. Keep the
convention — it is what makes the rest of the claims checkable.

## Layout

Follows `echooo-backend` conventions: repo-relative path comment on line 1 of
every file, PascalCase layer directories under `app/`, top-level versioned
`routes/`, `config/` at the root, and the `base_provider.py` + `Providers/` +
`*_factory.py` shape for anything pluggable.

```
config/            settings.py, platforms.py  (per-platform rate + engine tunables)
app/
  Core/            Logger, RawStore/ (immutable raw responses)
  Domain/          entities.py, enums.py     — the universal shape
  Platforms/       base.py, registry.py, Instagram/  — one folder per platform
  Fetch/           Asyncio + Crawlee runtimes behind one interface
  Egress/          EgressPool (IPs), SessionPool (identities), TokenBucket
  Admission/       PlatformPolicy — per-platform enable/disable gate
scripts/           benchmark_runtimes.py, platforms.py
tests/             pure-path tests, no network
```

**Not on disk yet.** Named here because the convention reserves them, not because
they exist — do not go looking:

```
routes/api/v1/          thin routers, delegate to Controllers
app/Http/Controllers/   \
app/Models/              |  present as empty packages
app/Schemas/             |  (__init__.py only)
app/Services/           /
```

## Design lineage

Every non-obvious decision here is copied from something already surviving in
production, not invented.

| Decision | Source |
|---|---|
| `category` / `subcategory` / `pattern` / `root` on adapters | gallery-dl extractor system (300+ sites) |
| URL-pattern dispatch — `registry.find(url)` | gallery-dl `extractor.find()` |
| Lazy adapter import | gallery-dl `lazy_extractors` (patterns kept in the table, no codegen) |
| One universal intermediate shape (`AccountSnapshot`) | yt-dlp `info_dict` |
| Versioned parsers (`ProfileParserV1`) + raw store | yt-dlp extractor versioning; enables reparse over re-scrape |
| curl_cffi TLS/JA3/JA4 impersonation as a layer | yt-dlp `networking/_curlcffi.py`, `impersonate.py` |
| Adapters never issue HTTP; one fetch choke point | TikTok-Api hub-and-spoke — entities never call out |
| `SessionPool` with `is_valid` + recovery, separate from IPs | TikTok-Api session pool; Crawlee `SessionPool` vs `ProxyConfiguration` |
| Per-session request signing hook (`sign()`) | TikTok-Api ms_token + X-Bogus; instagrapi csrf |
| `CHALLENGE` distinct from `BLOCKED` | instagrapi dedicates `challenge.py` to it |
| Session persistence across restarts | instagrapi settings dump/load |
| Endpoint naming `web_*` / `gql_*`, doc_id over query_hash | instagrapi (`_gql` suffix); IG retired query_hash |
| Platform × mode as the unit of work | snscrape (`twitter-user` vs `twitter-search`) |
| Thin gateway → queue → stateless workers → observability | SociaVault published architecture |
| Raw HTTP default, browser as narrow exception | ScrapeCreators (measured 10–100× faster) |

**Deliberate divergence:** neither published competitor separates fetch from
parse with a raw store. That is a scale-dependent bet — at low volume
re-scraping after a parser break is cheap; at 1M/day a renamed field would cost
a 30M-record re-scrape.

## Two things measured, not assumed

**Browsers are the fallback, not the default.** The 2026 anti-detect benchmark
(31 Cloudflare targets, three sweeps, one residential IP):

```
nodriver             28/31      curl_cffi           26/31
CloakBrowser         26/31      Patchright          25/31
Camoufox             25/31      vanilla Playwright  24/31
```

A 6.4MB wheel with no JS engine beat both patched browsers. Where JS is
genuinely required, Patchright is the drop-in and nodriver the escalation —
plain Playwright never.

**Endpoint cost, measured against live Instagram:**

| Endpoint | Wire (gzip) | Decompressed | Carries |
|---|---|---|---|
| `web_profile_info` | **86 KB** | 444 KB | followers, bio, category + recent posts + video timeline |
| `users/{id}/info/` | **0.5 KB** | 755 B | id, username, avatar only |

172× apart. Proxies bill the compressed stream, so 86 KB is the number that
drives cost — roughly 3.6 TB/month at 1M profiles/day.

The cheap endpoint carries no metrics and can never back a snapshot, but it
answers "is this handle still this account" for almost nothing. Use it for
resolution and dormant-account liveness; spend the 86 KB only when something
changed. `build_request(ref, mode="identity"|"profile")` selects between them.

## Open decision

`FETCH_RUNTIME` selects `asyncio` (plain + curl_cffi) or `crawlee`
(Crawlee-Python). Both drive the same adapter and write the same rawstore, so
the choice stays reversible. Crawlee gives you SessionPool, ProxyConfiguration
and autoscaling for free; the cost is that it owns the request lifecycle and its
retry logic judges on status codes, which cannot see Instagram's
200-with-empty-body throttle — hence `max_request_retries=0` and our own policy.

Benchmark both before committing.

## Status

Prototype. Working: identity resolution, dual-mode requests, outcome
classification, versioned parsing, session pool with recovery, egress budgets,
raw store, admission gate, both runtimes. 106 tests (73 functions, parametrised), no
network required. No CI yet — there is no .github/ directory.

Not built yet: Postgres models and migrations, the scheduler (tiered TTL — the
largest lever on total request volume), queue consumers, the residential and
modem-farm egress providers, and the API layer.
