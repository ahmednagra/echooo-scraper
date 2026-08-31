# Architecture

The shape of the system, and the two rules that hold it together.

## The problem, stated once

A brand wants to pay a creator. Before paying, it needs to know how many real people
watch that creator and whether they react. The creator can claim any number; the
platform's own dashboard is private. So the brand is guessing.

Reading one public profile is easy. **Reading a million a day without being blocked,
and being able to prove where every number came from, is the entire engineering
problem.** Platforms limit requests per IP, per credential, or per app project — which
makes this an infrastructure and coordination problem wearing a data-collection
costume. Almost every decision below follows from that one sentence.

## The two rules

Everything else is detail.

### Rule 1 — Save the reply before anything reads it

The raw response is written to durable storage *before* a parser touches it.

The cost is disk. What it buys is that a parsing defect becomes a re-parse instead of
a re-scrape. At a million accounts a day, that is the difference between a fix taking
an afternoon and a fix taking a month, and it is the only reason the recovery paths in
[OUTCOMES.md](OUTCOMES.md) are affordable.

Enforced in `app/Fetch/base_client.py:persist_and_classify()`, which writes to the raw
store before returning, so no adapter can get the ordering wrong on its own.

### Rule 2 — Adapters never touch the network

A platform adapter resolves identifiers, builds requests, classifies replies and parses
bytes. It never opens a connection, never writes a file, never spends money — because
it is never handed anything that can.

Every request funnels through one client. This is the hub-and-spoke shape TikTok-Api
arrived at for the same reason: hard rules (retries, budgets, save-before-parse) are
then enforced **once**, in shared code, and 45 platform authors cannot each get them
wrong in their own way.

The practical payoff is that `resolve`, `build_request`, `classify` and `parse` are
pure functions. All 106 tests run with no network, no proxies and no fixtures beyond
recorded bytes.

## Layers

Work flows down. Nothing reaches back up.

```
  Driver        an API request, the scheduler, a backfill worker, a replay
     |
  Admission     may this platform be captured at all? Refuses before          [BUILT]
     |          anything is claimed, leased or spent
  Resolve       identifier (handle | id | url) -> canonical AccountRef
     |
  Queue         atomic claim, lease with expiry, priority lanes      [DESIGNED]
     |
  Egress        lease an address; acquire an identity; check the budget
     |
  Fetch         make the request                            <-- the only I/O
     |
  Capture       write raw bytes to the store              <-- before any parse
     |
  Classify      what does this reply mean?                        (pure)
     |
  Parse         raw fields -> one universal record                (pure)
     |
  Route         outcome -> destination                              [DESIGNED]
     |
  Commit        persist, release the lease on every path    [DESIGNED]
```

Two things worth noticing:

**One pipeline, several drivers.** A live customer lookup and an overnight
million-account backfill are not two systems. They are these layers with a different
driver on top. That is what stops the retry rules, the budgets and the
save-before-parse ordering from drifting into two divergent implementations.

**The lease is released on every path, including failure.** An address that is leased
and never returned is capacity you paid for and cannot use again. On a fleet of ~1,800
addresses, a leak on the failure path drains the pool faster than the success path
refills it. In `AsyncioFetchClient._attempt()` the release runs on the transport-error
branch as well as the normal one.

## Where platform knowledge is allowed to live

Exactly one place: `app/Platforms/<Name>/`.

No platform name appears anywhere else — not in the fetch client, not in the egress
pool, not in the raw store. The test is mechanical: **if onboarding platform #12 means
editing a file, that file is not shared code.** It is one platform's code that got
promoted by accident.

| Layer | Knows a platform exists? |
|---|---|
| `app/Domain/` | No — `Platform` enum only |
| `app/Fetch/` | No |
| `app/Egress/` | No — reads per-platform config by key |
| `app/Admission/` | No — resolves state by slug |
| `app/Ports/` | No — Protocols are platform-agnostic |
| `app/Core/RawStore/` | No — keys are opaque strings |
| `app/Platforms/<Name>/` | **Yes. Only here.** |
| `config/platforms.py` | Names them, but holds no logic |

> **Correction — 30 August 2026.** An earlier draft of this section claimed the
> invariant is enforced by a test. **There is no such test.** It currently holds by
> inspection only. `config/platforms.py` and `app/Platforms/registry.py` both name
> platforms by design; both are configuration rather than logic, but nothing stops a
> third file joining them. A CI check that greps shared modules for platform names is
> `DESIGNED`, not written.

## Components as built

| Module | Does | Status |
|---|---|---|
| `app/Domain/entities.py` | `AccountRef`, `FetchRequest`, `FetchResult`, `AccountSnapshot` — the universal shapes | `BUILT` |
| `app/Domain/enums.py` | `Platform`, `FetchOutcome`, and the retry / eject sets | `BUILT` |
| `app/Ports/` | Every Protocol in the system, handed over as one object | `BUILT` |
| `app/Domain/routing.py` | Outcome → destination, with reason codes | `BUILT` |
| `app/Domain/field.py` | Per-field state / precision / provenance / comparability | `BUILT` |
| `app/Admission/PlatformPolicy.py` | The admission gate — per-platform enable/disable | `BUILT` |
| `app/Platforms/base.py` | The adapter contract | `BUILT` |
| `app/Platforms/registry.py` | Lazy adapter lookup, plus URL-pattern dispatch | `BUILT` |
| `app/Platforms/Instagram/` | The reference adapter | `RUNNING` |
| `app/Fetch/AsyncioFetchClient.py` | asyncio + curl_cffi runtime | `RUNNING` |
| `app/Fetch/CrawleeFetchClient.py` | Crawlee runtime, same interface | `DESIGNED` — never executed |
| `app/Egress/SessionPool.py` | Identities: cookies, tokens, health, recovery | `BUILT` |
| `app/Egress/EgressPool.py` | Addresses, plus cost accounting | `BUILT` |
| `app/Egress/TokenBucket.py` | Per-address request budget | `BUILT` |
| `app/Core/RawStore/` | Immutable raw responses, date-partitioned keys | `BUILT` |

## The universal record

Every platform normalises into one shape — `AccountSnapshot`. This is yt-dlp's
`info_dict` idea: whatever the site, every extractor emits the same structure, which is
why adding the thousandth extractor does not ripple through the pipeline.

`AccountSnapshot` carries `parser_version` and `captured_at` on every row, so a record
can always be traced back to the code that produced it and the bytes it came from.

**Per-field qualifiers** now exist in `app/Domain/field.py` — state, precision,
provenance, comparability — adopted from `echooo_scraper_pipeline`. Without them,
*we measured zero*, *the platform does not publish this* and *we tried and failed*
all collapse into `None`, and every downstream average is quietly wrong.

> **Half done.** The `Field` type is built and tested. It is **not yet threaded
> through `AccountSnapshot`**, whose counters are still bare ints. Doing that is
> the remaining work, and it has to land before the storage layer — retrofitting
> qualifiers onto stored records is the expensive version. `DESIGNED`.

## Extending

See [ADDING_A_PLATFORM.md](ADDING_A_PLATFORM.md). The short version: add one directory
under `app/Platforms/`, register one row, write no shared code.
