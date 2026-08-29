# Outcomes and routing

What can happen to one account, and where it ends up.

## Two rules

**Rule 1 — Every ending is a real ending.** No outcome may lack a destination. A box
with arrows in and none out is not a design, it is a hole: an account sitting in it has
silently disappeared and nobody finds out. This rule is taken directly from the
*Creator Analytics* deck and it is the most valuable sentence in it.

**Rule 2 — A failure is never just "it failed".** Every failed capture is stored with a
reason code *and* a prescribed action, so the table answers *why*, not merely *that*.

## Outcomes, as built

`app/Domain/enums.py`. Status `BUILT`, covered by tests.

| Outcome | Means | Whose fault |
|---|---|---|
| `OK` | We got what we asked for | — |
| `NOT_FOUND` | Account is gone. **This is a success** — a deleted account is a correct answer | — |
| `GONE` | Permanently removed | — |
| `RATE_LIMITED` | Slow down. Address and identity both still good | Ours |
| `CHALLENGE` | Checkpoint or captcha. **The identity is burned, the address is fine** | Ours |
| `BLOCKED` | The address is refused. **The identity is fine** | Ours |
| `TRANSPORT_ERROR` | Connection failed, timed out, or a 5xx | Theirs |
| `PARSE_ERROR` | Bytes arrived; our parser could not read them | Ours |

### The distinction that earns its keep

`CHALLENGE` and `BLOCKED` look alike — both often arrive as HTTP 403 — and folding them
together is the most expensive easy mistake in this system.

- A **checkpoint** burns the *identity*: the cookie jar is dead. Rotating the address
  throws away a perfectly good IP and retries with the same dead session, which fails
  again, and drives the account toward retry-exhaustion for entirely the wrong reason.
- A **block** burns the *address*. The identity is fine and should be kept warm.

They are told apart by the body, not the status line:

```python
if payload.get("checkpoint_url") or payload.get("challenge") or payload.get("require_login"):
    return FetchOutcome.CHALLENGE      # eject the session, keep the IP
```

instagrapi dedicates an entire module (`mixins/challenge.py`) to this case. That is a
strong signal it is not an edge case.

The consequences are wired through three frozensets, so the recovery is mechanical
rather than remembered:

```python
EJECT_SESSION_OUTCOMES = {CHALLENGE}            # burn the identity, keep the address
EJECT_EGRESS_OUTCOMES  = {BLOCKED}              # burn the address, keep the identity
TERMINAL_OUTCOMES      = {OK, NOT_FOUND, GONE}  # never retried, nothing penalised
```

## Destinations

`DESIGNED`. Adopted from the deck's model, which is better than anything here.

An outcome says *what happened*. A destination says *what now*. Keeping them as
separate axes is what lets ten outcomes collapse into five queues without losing the
reason.

| Destination | Means | Who acts |
|---|---|---|
| `done` | Finished. The record is served | Nobody |
| `retry` | Back on the queue with a fresh address. After `max_attempts` (default 3) becomes `dead_letter` | Nobody |
| `quarantine` | Bytes arrived, the parser could not read them. **Held, not lost** — fix the parser and replay at zero network cost | An engineer |
| `dead_letter` | Attempts exhausted, still failing | A person reviews |
| `needs_decision` | Cannot classify, or the database write failed | A person decides |

> **Correction — carried from the deck, 28 August 2026.** An earlier version showed
> **six** destinations as if all six existed. `DestinationEnum` has five. `hold`
> (suspended under compliance policy, not deleted) is designed and not built. It is
> also absent here.

### Why quarantine is the cheap one

Because [Rule 1 of the architecture](ARCHITECTURE.md) saved the bytes before anything
read them, a parser defect costs a re-parse rather than a re-scrape. At a million
accounts a day that is an afternoon instead of a month.

> **Known limitation, carried from the deck** `UNVERIFIED`. In the `src/echooo`
> system, `replay_quarantine()` re-reads **one hard-coded endpoint** — the profile
> page, page 1. A defect in the *feed* parser cannot be replayed even though the feed
> pages were saved. The saving worked; the reading back does not cover them.
>
> This repository avoids the problem structurally: raw-store keys carry
> `(platform, parser, date, identity-hash)`, so replay enumerates a capture's blobs
> rather than reconstructing one known path. See
> [STORAGE_AND_REPLAY.md](STORAGE_AND_REPLAY.md).

## Routing table

`DESIGNED`. The mapping from outcome to destination, with the reason code that gets
written down so a human never has to guess.

| Outcome | Destination | Reason code |
|---|---|---|
| `OK` | `done` | — |
| `NOT_FOUND` | `done` | `ACCOUNT_GONE` |
| `GONE` | `done` | `ACCOUNT_GONE` |
| `RATE_LIMITED` | `retry` | `RATE_LIMITED` |
| `CHALLENGE` | `retry` | `IDENTITY_CHALLENGED` |
| `BLOCKED` | `retry` | `IP_REFUSED` |
| `TRANSPORT_ERROR` | `retry` | `WALK_INTERRUPTED` |
| `PARSE_ERROR` | `quarantine` | `SCHEMA_UNKNOWN` |
| any, attempts ≥ max | `dead_letter` | `RETRY_EXHAUSTED` |
| unclassifiable, or a failed write | `needs_decision` | `PERSISTENCE_FAILED` |

The last two rows are the safety net. An outcome not in the table routes to
`needs_decision` — never to `done`, and never silently dropped.

## All or nothing

A failed capture produces a failure row and **no served document**. There is no such
thing as a partially written record.

Half-written records are worse than absent ones: a consumer cannot tell a real zero
from a field that was never fetched, and the error propagates into every average
computed downstream.

> **Status.** The all-or-nothing property is `DESIGNED`. It depends on the commit
> layer, which is not built. Today `persist_and_classify()` writes raw bytes only on
> `OK`, which is consistent with the rule but is not the same as enforcing it across a
> transactional write.

## Never release a lease only on success

Every path releases its address and its identity, including failure. `try/finally`,
not discipline.

A lease that is never returned is capacity you paid for and cannot reuse. Across ~1,800
addresses, a leak on the failure path drains the pool faster than the success path
refills it — and the failure path is the one that runs most under load, exactly when
you can least afford it.
