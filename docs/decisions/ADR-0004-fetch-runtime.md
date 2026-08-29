# ADR-0004 — Fetch runtime: asyncio or Crawlee

**Status:** **Open** — both implemented, neither committed to
**Date:** 30 August 2026

## Context

The fetch loop needs concurrency, retries, session rotation and proxy selection. Three
candidates: plain asyncio, Scrapy, Crawlee-Python.

This is the one architectural choice deliberately left reversible, because it is not
yet decidable on evidence.

## Decision

Both runtimes are implemented behind one interface (`app/Fetch/base_client.py`). They
drive the identical adapter and write the identical raw store, so the only variable is
the runtime. `FETCH_RUNTIME` selects between them.

**Scrapy is ruled out.** Its spider, pipeline and HTML machinery is overhead once the
workload is pure JSON, and its scheduler and throttling would both have to be
overridden to get per-address budgets — leaving little of Scrapy actually in use.

## The two candidates

| | asyncio + curl_cffi | Crawlee-Python |
|---|---|---|
| Status | `RUNNING` — verified live | `DESIGNED` — **never executed** |
| Session rotation | Ours (`SessionPool`) | Built in |
| Proxy configuration | Ours (`EgressPool`) | Built in |
| Autoscaling | None | Built in, system-metric driven |
| Request dedup | None yet | Built into `RequestQueue` |
| Retry judgement | Ours, body-based | Status-code based — **cannot see a 200-with-empty-body throttle**, so disabled (`max_request_retries=0`) |
| Raw-store placement | Around the call | Inside its handler |
| Lines we own | ~200 | ~90, plus a framework |

## The real trade

Crawlee gives away the hardest third of `app/Egress/` — session pool, proxy
configuration, autoscaling, dedup — all proven at Apify's volume.

The cost is that Crawlee owns the request lifecycle. Our save-raw-before-parse ordering
moves inside its handler rather than wrapping it, its `Dataset` abstraction goes unused
because records go to Postgres, and its retry logic is already disabled for being
unable to see the failure mode that matters most here.

## Why this stays open

**Crawlee has never been run.** The dependency is not installed and the code path has
never executed. Choosing it on paper would be choosing on faith.

## How to close it

Run `scripts/benchmark_runtimes.py` under both against the same 100 accounts, on real
addresses, and compare: success rate, wall clock, wire bytes, and whether the raw-store
ordering survives inside Crawlee's handler.

Decide before the queue and scheduler are built. After that, the runtime stops being a
swap and starts being a migration.
