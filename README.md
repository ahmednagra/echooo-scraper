# echooo-scraper

Multi-platform social account capture. One request in, one normalised record out.

Give it a handle, a numeric id, or a bare profile URL — with or without naming the
platform — and it returns a normalised `AccountSnapshot` with provenance attached.

Standalone service with its own PostgreSQL. No dependency on `echooo-backend`.

> **Status: prototype.** Instagram works end to end against real accounts. The
> queue, scheduler, storage layer and API are designed and not built. Every claim
> below carries a label — see [Conventions](#conventions).

---

## Contents

[Quickstart](#quickstart) · [What works](#what-works-today) · [Layout](#directory-structure) ·
[Architecture](#architecture) · [Adding a platform](#adding-a-platform) ·
[Operating it](#operating-it) · [Measurements](#measurements) ·
[Design lineage](#design-lineage) · [Docs](#documentation) · [Open decisions](#open-decisions)

---

## Quickstart

```bash
python -m venv .venv && ./.venv/Scripts/pip install -e ".[dev]"
cp .env.example .env
make test                       # 106 tests, no network required
```

Fetch accounts and print outcome, wire bytes and latency:

```bash
PYTHONPATH=. python scripts/benchmark_runtimes.py --handles nasa,natgeo --runtime asyncio
```

See which platforms are capturing, and why:

```bash
PYTHONPATH=. python scripts/platforms.py
```

Scaffold a new platform:

```bash
PYTHONPATH=. python scripts/new_platform.py twitch --root https://www.twitch.tv
```

### Make targets

| Command | Does |
|---|---|
| `make test` | pytest, no network |
| `make lint` | `ruff format --check` + `ruff check` |
| `make lint-fix` | autofix both |
| `make type-check` | mypy — **never run yet, do not claim coverage** |
| `make bench` | compare the two fetch runtimes |

---

## What works today

| Piece | Status | Evidence |
|---|---|---|
| Instagram adapter — resolve, request, sign, classify, parse | `RUNNING` | Live fetch verified 30 Aug 2026 |
| Asyncio + curl_cffi fetch runtime | `RUNNING` | Verified against live Instagram |
| Admission gate — per-platform enable/disable | `BUILT` | Env kill switch, 4 states, fails closed |
| `app/Ports/` — the kernel boundary | `BUILT` | 6 Protocols of 22 designed |
| Session pool — identities, health, recovery, persistence | `BUILT` | Retirement, recovery, restart tested |
| Egress pool + per-address token budgets | `BUILT` | `direct` provider only |
| Raw store — written before any parse | `BUILT` | Local filesystem; GCS is `DESIGNED` |
| Versioned parsers + dual endpoint modes | `BUILT` | `ProfileParserV1`, `IdentityParserV1` |
| Outcome → destination routing | `BUILT` | Every outcome provably routed |
| Field qualifiers | `BUILT` | Type tested; **not yet on `AccountSnapshot`** |
| Platform scaffold + generator | `BUILT` | TikTok and YouTube generated from it |
| CI | `BUILT` | Lint + tests blocking, test-count drift check |
| Crawlee fetch runtime | `DESIGNED` | Code written, **never executed** |
| Postgres models, migrations | `DESIGNED` | — |
| Scheduler, tiered TTL | `DESIGNED` | The largest unbuilt lever on cost |
| Queue consumers, API layer | `DESIGNED` | — |
| TikTok, YouTube adapters | `DESIGNED` | Scaffolded with research notes; neither registered |

**84 Python files · 4,214 lines · 106 tests · ruff clean**

---

## Directory structure

Follows `echooo-backend` conventions: a repo-relative path comment on line 1 of
every file, PascalCase layer directories under `app/`, `config/` at the root, and
the `base_provider.py` + `Providers/` + `*_factory.py` shape for anything pluggable.

```
echooo-scraper/
├── .github/workflows/ci.yml     lint + tests blocking, ECHOOO_OFFLINE=1
├── pyproject.toml               deps, ruff, mypy — one file
├── Makefile
│
├── config/
│   ├── settings.py              env-driven, pydantic-settings
│   └── platforms.py             per-platform state, budgets, engine
│
├── app/
│   ├── Ports/                   ** EVERY Protocol, handed over as one object
│   │   ├── __init__.py          the Ports bundle
│   │   ├── platform.py   transport.py   egress.py
│   │   └── session.py    rawstore.py    policy.py
│   │
│   ├── Domain/                  the vocabulary — pure, no I/O
│   │   ├── entities.py          AccountRef · FetchRequest · FetchResult · AccountSnapshot
│   │   ├── enums.py             Platform · PlatformState · FetchOutcome
│   │   ├── routing.py           outcome → destination, with reason codes
│   │   └── field.py             state · precision · provenance · comparability
│   │
│   ├── Admission/               ** may this platform be captured at all?
│   │   ├── PlatformPolicy.py    runs BEFORE anything is claimed or leased
│   │   └── Providers/           env (kill switch) · config (defaults)
│   │
│   ├── Platforms/               ** the ONLY place a platform name may appear
│   │   ├── base.py              PlatformAdapter — default sign() / absorb()
│   │   ├── registry.py          lazy import + URL-pattern dispatch
│   │   ├── _Template/           copy this to add a platform
│   │   ├── Instagram/           the reference adapter — RUNNING
│   │   ├── Tiktok/              scaffold + NOTES.md — DESIGNED
│   │   └── Youtube/             scaffold + NOTES.md — DESIGNED
│   │
│   ├── Fetch/                   the only code allowed to open a socket
│   │   ├── base_client.py       shared post-fetch path — writes raw BEFORE parse
│   │   ├── AsyncioFetchClient.py    curl_cffi — RUNNING
│   │   └── CrawleeFetchClient.py    same interface — never executed
│   │
│   ├── Egress/                  ** the cost centre and the moat
│   │   ├── EgressPool.py        addresses + cost-per-success accounting
│   │   ├── SessionPool.py       identities — separate on purpose
│   │   ├── TokenBucket.py       per-address budget; counts requests, not latency
│   │   └── Providers/           direct · residential (DESIGNED) · modem_farm (DESIGNED)
│   │
│   └── Core/
│       ├── Logger.py
│       └── RawStore/            immutable raw responses, date-partitioned keys
│
├── scripts/
│   ├── new_platform.py          scaffold a platform in one command
│   ├── platforms.py             what is capturing, and why
│   └── benchmark_runtimes.py    compare the two runtimes
│
├── tests/                       106 tests, no network
└── docs/                        14 documents — see Documentation
```

**Reserved but not on disk** — named by convention, do not go looking:
`routes/api/v1/`, plus `app/Http/Controllers/`, `app/Models/`, `app/Schemas/` and
`app/Services/`, which are empty packages.

---

## Architecture

### The problem, stated once

A brand wants to pay a creator, and needs to know how many real people watch them.
The creator can claim any number; the platform's dashboard is private.

Reading one profile is easy. **Reading a million a day without being blocked, and
being able to prove where every number came from, is the entire engineering
problem.** Platforms limit requests per IP, per credential, or per app project — so
this is an infrastructure and coordination problem wearing a data-collection
costume. Almost every decision here follows from that.

### The two rules

**1 — Save the reply before anything reads it.** The raw response goes to durable
storage before a parser touches it. Costs disk; buys the ability to fix a reading
mistake across millions of records without asking the platform again. At a million
a day that is an afternoon instead of a month.

**2 — Adapters never touch the network.** An adapter resolves, builds, signs,
classifies and parses. It never opens a connection, never writes a file, never
spends money — because it is never handed anything that can. Hard rules are then
enforced *once*, in shared code, and 45 platform authors cannot each get them wrong
in their own way.

### Layers

```
  Driver        API request · scheduler · backfill worker · replay
     |
  Admission     may this platform be captured at all?               [BUILT]
     |          refuses before anything is claimed, leased or spent
  Resolve       handle | id | url -> canonical AccountRef
     |
  Queue         atomic claim, lease with expiry, priority lanes     [DESIGNED]
     |
  Egress        lease an address · acquire an identity · check budget
     |
  Fetch         make the request                        <- the only I/O
     |
  Capture       write raw bytes                         <- before any parse
     |
  Classify      what does this reply mean?              (pure)
     |
  Parse         raw fields -> one universal record      (pure)
     |
  Route         outcome -> destination                              [BUILT]
     |
  Commit        persist, release the lease on every path [DESIGNED]
```

**One pipeline, several drivers.** A live customer lookup and an overnight
million-account backfill are the same ten layers with a different driver on top —
which is what stops the retry rules and budgets drifting into two implementations.

### Where platform knowledge may live

Exactly one place: `app/Platforms/<Name>/`. The test is mechanical — **if
onboarding platform #12 means editing a file, that file is not shared code.**

| Layer | Knows a platform exists? |
|---|---|
| `Domain/` `Ports/` `Fetch/` `Egress/` `Core/RawStore/` `Admission/` | No |
| `Platforms/<Name>/` | **Yes. Only here.** |
| `config/platforms.py`, `Platforms/registry.py` | Name them; hold no logic |

### Outcomes

Nine outcomes, five destinations. The split that earns its keep is `CHALLENGE` vs
`BLOCKED` — a checkpoint burns the **identity** (rotate the session, keep the IP);
a refusal burns the **address** (eject it, keep the session). Collapsing them
throws away good addresses and retries forever against a dead cookie jar.

```python
EJECT_SESSION_OUTCOMES = {CHALLENGE}            # burn the identity
EJECT_EGRESS_OUTCOMES  = {BLOCKED}              # burn the address
TERMINAL_OUTCOMES      = {OK, NOT_FOUND, GONE}  # never retried
NO_SPEND_OUTCOMES      = {REFUSED}              # nothing spent, blame nothing
```

Full table: [docs/OUTCOMES.md](docs/OUTCOMES.md).

---

## Adding a platform

```bash
PYTHONPATH=. python scripts/new_platform.py twitch --root https://www.twitch.tv
```

Copies the template, renames every symbol, rewrites the URL pattern, and prints the
three lines you add by hand — enum member, registry row, config block.

A platform author writes **five pure methods** and nothing else:

| Method | Does | I/O |
|---|---|---|
| `resolve(identifier)` | handle \| id \| url → `AccountRef` | none |
| `build_request(ref, mode)` | → `FetchRequest`; `mode` picks the endpoint | none |
| `sign(request, session)` | cookies, csrf, tokens, signatures | none |
| `classify(status, body)` | → `FetchOutcome` | none |
| `parse(body, ref)` | bytes → `AccountSnapshot` | none |

**Find the JSON first.** Platforms serve their own front-end from internal JSON
endpoints — 86 KB against ~1 MB for a rendered page, and the shapes change far less
often than DOM. Then look for a *second, cheaper* endpoint: Instagram's costs
0.5 KB and is what makes dormant-account liveness checks affordable.

**A 200 is not success.** Instagram serves an empty or login-walled body with a
healthy status line under throttle. Classify on the body.

Full guide: [docs/ADDING_A_PLATFORM.md](docs/ADDING_A_PLATFORM.md).

### Platform status

| Platform | State | Notes |
|---|---|---|
| `instagram` | `enabled` · `RUNNING` | Reference adapter, live-verified |
| `tiktok` | `disabled` · `DESIGNED` | X-Bogus signing needs a JS runtime — [NOTES](app/Platforms/Tiktok/NOTES.md) |
| `youtube` | `disabled` · `DESIGNED` | **Use the Data API, don't scrape** — [NOTES](app/Platforms/Youtube/NOTES.md) |

Unbuilt platforms ship **disabled and unregistered**. An admitted platform with no
working adapter fails deep in the fetch loop *after* spending an address, instead of
being refused for free.

---

## Operating it

Stop a platform now — no deploy, no database:

```bash
export ECHOOO_DISABLED_PLATFORMS=tiktok,youtube      # blunt, typeable at 3am
export ECHOOO_PLATFORM_STATE=instagram=replay_only   # precise
```

Four states, because there are three distinct reasons a platform stops:

| State | Capture | Replay | Queued work | Use when |
|---|:---:|:---:|---|---|
| `enabled` | yes | yes | proceeds | normal |
| `paused` | no | **yes** | **requeued** | it broke and you are fixing it |
| `replay_only` | no | yes | requeued | fixing a parser |
| `disabled` | no | no | **held** for a person | compliance, legal, cost |

Measured with the kill switch on: three accounts refused in **0.8 ms, zero bytes, no
address leased**, egress `attempts: 0`. A refusal is not a failure — counting it as
one would drag down the success rate that sizes the address fleet.

Details: [docs/PLATFORM_CONTROL.md](docs/PLATFORM_CONTROL.md).

---

## Measurements

`MEASURED` 30 Aug 2026 · one datacenter address, no proxy · account `nasa`

| Endpoint | Wire (gzip) | Decompressed | Carries |
|---|---:|---:|---|
| `web_profile_info` | **85,761 B** | 444,207 B | followers, bio, category + posts + video timeline |
| `users/{id}/info/` | **546 B** | 755 B | id, username, avatar — nothing else |

**157× apart.** Proxies bill the compressed stream, so 86 KB is the cost figure —
roughly 3.6 TB/month at 1M profiles/day. A budget built on 444 KB overstates
bandwidth fivefold.

The cheap endpoint can never back a snapshot, but it answers *is this handle still
this account* for almost nothing. `build_request(ref, mode="identity"|"profile")`
selects between them. That gap is a **~2× capacity gain** if dormant accounts get a
liveness ping instead of a full capture — see [docs/CAPACITY.md](docs/CAPACITY.md).

**Browsers are the fallback, not the default.** 31 Cloudflare targets, three sweeps,
one residential address `UNVERIFIED`:

```
nodriver            28/31      curl_cffi           26/31
CloakBrowser        26/31      Patchright          25/31
Camoufox            25/31      vanilla Playwright  24/31
```

A 6.4 MB wheel with no JS engine beat a 130 MB patched Chromium.

Every quotable number, with method and date: [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md).

---

## Design lineage

Every non-obvious decision is copied from something already surviving in production,
not invented.

| Decision | Source |
|---|---|
| `category` / `subcategory` / `pattern` / `root` on adapters | gallery-dl (300+ sites) |
| URL-pattern dispatch — `registry.find(url)` | gallery-dl `extractor.find()` |
| Lazy adapter import | gallery-dl `lazy_extractors` — patterns in the table, no codegen |
| One universal shape (`AccountSnapshot`) | yt-dlp `info_dict` |
| Versioned parsers + raw store | yt-dlp extractor versioning; reparse over re-scrape |
| curl_cffi TLS/JA3/JA4 impersonation as a layer | yt-dlp `networking/_curlcffi.py` |
| Adapters never issue HTTP; one choke point | TikTok-Api hub-and-spoke |
| `SessionPool` separate from addresses | TikTok-Api; Crawlee `SessionPool` vs `ProxyConfiguration` |
| Per-session signing hook (`sign()`) | TikTok-Api ms_token + X-Bogus; instagrapi csrf |
| `CHALLENGE` distinct from `BLOCKED` | instagrapi dedicates `challenge.py` to it |
| Session persistence across restarts | instagrapi settings dump/load |
| Platform × mode as the unit of work | snscrape (`twitter-user` vs `twitter-search`) |
| Thin gateway → queue → stateless workers | SociaVault published architecture |
| Raw HTTP default, browser as exception | ScrapeCreators (measured 10–100× faster) |
| All Protocols in one directory, one object | `echooo_scraper_pipeline` — [ADR-0005](docs/decisions/ADR-0005-ports-in-one-directory.md) |
| Outcome/destination split with reason codes | `echooo_scraper_pipeline` |
| Per-field state / precision / provenance / comparability | `echooo_scraper_pipeline` |

**Deliberate divergence:** neither published competitor separates fetch from parse
with a raw store. That is a scale-dependent bet — at low volume re-scraping after a
parser break is cheap; at 1M/day a renamed field costs a 30M-record re-scrape.

---

## Documentation

| Document | Read it when |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | You want the shape — layers, boundaries, the two rules |
| [ADDING_A_PLATFORM](docs/ADDING_A_PLATFORM.md) | Onboarding platform #2 and after. **Start here** |
| [OUTCOMES](docs/OUTCOMES.md) | What happens when a capture fails |
| [PLATFORM_CONTROL](docs/PLATFORM_CONTROL.md) | Stopping a platform right now, without a deploy |
| [EGRESS_AND_SESSIONS](docs/EGRESS_AND_SESSIONS.md) | Rate limits, addresses, blocking, throughput |
| [STORAGE_AND_REPLAY](docs/STORAGE_AND_REPLAY.md) | Changing a parser, or recovering from a defect |
| [MEASUREMENTS](docs/MEASUREMENTS.md) | **Before quoting any number in a plan or contract** |
| [CAPACITY](docs/CAPACITY.md) | Sizing infrastructure, or "can we do a million a day" |
| [decisions/](docs/decisions/) | Why something is the way it is, before you change it |

Five ADRs: save-raw-before-parse · sessions-separate-from-egress · http-over-browser ·
fetch-runtime (**open**) · ports-in-one-directory.

---

## Open decisions

**Fetch runtime.** `FETCH_RUNTIME` selects `asyncio` (plain + curl_cffi) or
`crawlee`. Both drive the same adapter and write the same raw store, so the choice
stays reversible. Crawlee gives you SessionPool, ProxyConfiguration and autoscaling
free; the cost is that it owns the request lifecycle and its retry judges on status
codes — which cannot see Instagram's 200-with-empty-body throttle. **Crawlee has
never been executed.** Decide before the queue is built; after that it stops being a
swap and becomes a migration. [ADR-0004](docs/decisions/ADR-0004-fetch-runtime.md)

**Field qualifiers on `AccountSnapshot`.** The `Field` type is built and tested, but
counters are still bare ints. This must land **before** the storage layer —
retrofitting qualifiers onto stored records is the expensive version.

**Dormancy ratio.** Unmeasured, and the only input to the backfill question. ~1 day
of work: 10,000 accounts, pinged twice a week apart. Could halve required capacity.

---

## Conventions

**Every number is labelled.** `MEASURED` (someone ran the command — method and date
in MEASUREMENTS.md) · `DERIVED` (arithmetic, shown) · `ESTIMATE` (a judgement call,
and what would replace it) · `UNVERIFIED` (from another document, not checked here).

**Every component is labelled.** `RUNNING` (executes against real accounts) ·
`BUILT` (code exists, tests cover it) · `DESIGNED` (specified, no code) ·
`RESEARCHED` (investigated, not specified).

**Corrections stay visible.** When a document said something false, the correction
stays on the page. A reader who cannot see what changed cannot calibrate how much to
trust the rest.

Keep all three. They are what make the rest of the claims checkable — and CI now
derives the test count rather than trusting the prose, because a number written in
four places goes stale in at least one.
