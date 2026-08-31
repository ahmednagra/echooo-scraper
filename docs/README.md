# echooo-scraper documentation

Multi-platform social account capture. One request in, one normalised record out.

These documents follow three conventions borrowed from the *Creator Analytics* deck
(28 Aug 2026), because they are what make architecture documentation trustworthy.
Keep them. A cleaner-looking document that drops them is a downgrade.

## The three conventions

**1 — Every number carries its provenance.**

| Label | Means |
|---|---|
| `MEASURED` | Someone ran a command and read the output. The date and method are recorded in [MEASUREMENTS.md](MEASUREMENTS.md). |
| `DERIVED` | Arithmetic on measured values. The arithmetic is shown. |
| `ESTIMATE` | A judgement call. Says so, and says what would replace it with a measurement. |
| `UNVERIFIED` | Taken from another document, not checked against source here. |

**2 — Every component carries its status.**

| Status | Means |
|---|---|
| `RUNNING` | Executes against real accounts today. |
| `BUILT` | Code exists and tests cover it. Not yet run in anger. |
| `DESIGNED` | Specified. No code. |
| `RESEARCHED` | Investigated. Not specified. |

**3 — Corrections stay visible.**

When a document said something that turned out to be false, the correction stays on
the page rather than being quietly edited out. A reader who cannot see what changed
cannot calibrate how much to trust the rest.

## Reading order

| Document | Read it when |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | You want the shape of the system — layers, ports, what talks to what |
| [ADDING_A_PLATFORM.md](ADDING_A_PLATFORM.md) | You are onboarding platform #2 and after. Start here for day-to-day work |
| [OUTCOMES.md](OUTCOMES.md) | You need to know what happens when a capture fails |
| [PLATFORM_CONTROL.md](PLATFORM_CONTROL.md) | You need to stop a platform right now, without a deploy |
| [EGRESS_AND_SESSIONS.md](EGRESS_AND_SESSIONS.md) | You are working on rate limits, IPs, blocking, or throughput |
| [STORAGE_AND_REPLAY.md](STORAGE_AND_REPLAY.md) | You are changing a parser, or recovering from a parser defect |
| [MEASUREMENTS.md](MEASUREMENTS.md) | You are about to quote a number in a plan or a contract |
| [CAPACITY.md](CAPACITY.md) | You are sizing infrastructure or answering "can we do a million a day" |
| [decisions/](decisions/) | You want to know why something is the way it is, before changing it |

## Where this actually stands — 30 August 2026

Honest summary. The detail is in each document.

| Piece | Status | Evidence |
|---|---|---|
| Instagram adapter — resolve, request, classify, parse | `RUNNING` | Live fetch verified; 106 tests |
| Session pool — identities, health, recovery, persistence | `BUILT` | Tests cover retirement, recovery, round-robin, restart |
| Egress pool + token-bucket budgets | `BUILT` | Direct provider only; residential and modem farm are `DESIGNED` |
| Raw store — write before parse | `BUILT` | Local filesystem provider; GCS is `DESIGNED` |
| Versioned parsers + dual endpoint modes | `BUILT` | `ProfileParserV1`, `IdentityParserV1` |
| Asyncio fetch runtime | `RUNNING` | Verified live against Instagram |
| Crawlee fetch runtime | `DESIGNED` | Code written, **never executed** — dependency not installed |
| Admission gate — per-platform enable/disable | `BUILT` | Env kill switch + config defaults; runtime store is `DESIGNED` |
| `app/Ports/` — the kernel boundary | `BUILT` | 6 Protocols of 22 designed; real classes verified against them by test |
| Outcome → destination routing | `BUILT` | Full table with reason codes; every outcome provably routed |
| Field qualifiers — state / precision / provenance / comparability | `BUILT` | Type exists and is tested; **not yet threaded through `AccountSnapshot`** |
| Platform scaffold + generator | `BUILT` | `_Template/` plus `scripts/new_platform.py`; TikTok and YouTube generated |
| CI | `BUILT` | Lint and tests blocking, types reporting, test-count drift check, `ECHOOO_OFFLINE=1` |
| Destination routing (done / retry / quarantine / …) | `DESIGNED` | Outcomes exist; the routing table does not |
| Postgres models and migrations | `DESIGNED` | Directories stubbed, no code |
| Scheduler and tiered TTL | `DESIGNED` | The largest unbuilt lever on total cost |
| Queue consumers | `DESIGNED` | — |
| API layer | `DESIGNED` | `routes/` is empty |
| Platforms other than Instagram | `DESIGNED` | TikTok and YouTube scaffolded with research notes; neither registered, both `disabled` |

## Relationship to the `src/echooo` system

A separate implementation of the same problem exists, described in the *Creator
Analytics* deck. Its 22-port kernel boundary and its outcome/destination split are
better than what is built here, and this documentation adopts both.

Numbers attributed to that system are marked `UNVERIFIED` throughout: its source is
not present in this repository and has not been read. Where the two systems disagree,
these documents describe **this** codebase and say so.
