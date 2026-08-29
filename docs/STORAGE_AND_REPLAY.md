# Storage and replay

Why the bytes are saved before anyone reads them, and what that buys.

## The ordering

```
fetch  ->  WRITE RAW BYTES  ->  classify  ->  parse  ->  persist record
                  ^
          nothing reads them before this point
```

Enforced in `app/Fetch/base_client.py:persist_and_classify()`. The write happens inside
shared code rather than in each adapter, so no platform author can get the ordering
wrong on their own. That matters more as adapter count grows: with the rule in the
kernel, all of them get it right; with the rule in a style guide, eventually one does
not.

## What it buys

A parser defect becomes a **re-parse**, not a **re-scrape**.

| | Re-parse | Re-scrape |
|---|---|---|
| Network calls | Zero | 6 per account `UNVERIFIED` |
| Wall clock at 30M records | Hours | Weeks |
| Request budget consumed | None | The entire budget |
| Risk of being blocked | None | Real, and elevated by the burst |

This is not theoretical. A parsing defect of exactly this kind was found in the
`src/echooo` codebase and fixed by re-reading saved replies with zero new requests
`UNVERIFIED`.

It also changes what a bug *is*. Without saved bytes, a parser defect discovered a
month later is unrecoverable — the evidence is gone and the affected accounts must be
collected again. With them, the bytes from a month ago are still exactly as the
platform sent them.

## Keys

`app/Core/RawStore/rawstore_keys.py`:

```
{platform}/{parser}/{YYYY}/{MM}/{DD}/{sha256(identity)[:16]}-{HHMMSSffffff}.json
```

Three deliberate properties:

- **Date first** — lifecycle rules and replay-by-day scans stay cheap. Object stores
  charge for listing, and a date prefix is what keeps that bounded.
- **Hashed identity** — an arbitrarily long handle can never blow the key length limit.
- **`parser` in the path** — replay can enumerate everything a capture produced rather
  than reconstructing one known path.

That third property is the fix for a limitation the deck reports honestly
`UNVERIFIED`: in `src/echooo`, `replay_quarantine()` re-reads one hard-coded endpoint,
the profile page, page 1. A feed-parser defect cannot be replayed at all, even though
the feed pages were saved — the saving worked; the reading back does not cover them.

> **Requirement for multi-page captures.** The current key includes `parser` but not a
> page number, which is sufficient for single-request captures and **not** sufficient
> once a capture walks paginated feed pages. Before the first paginated adapter ships,
> the key must carry `(capture_id, endpoint, page)`. `DESIGNED`.

## Versioned parsers

**Never edit a parser in place once it has run against production data.**

Add `ProfileParserV2`; leave V1 intact. Every `AccountSnapshot` carries
`parser_version`, so a record can always be traced to the code that produced it, and
`replay` can run stored bytes through the version they were captured under.

Editing V1 in place silently changes the meaning of every historical record that
claims to be V1, and there is no way to tell afterwards which rows were produced by
which behaviour.

## Parsers must fail loudly

```python
user = (payload.get("data") or {}).get("user")
if not user:
    raise ProfileParseError("Missing data.user — payload shape changed or account is gone")
```

Never return a silent `None` on a shape change. A null follower count that looks like a
real zero poisons every downstream average, and nobody finds out until a client asks
why a creator with two million followers shows as zero.

A raised error routes to `quarantine`, which is a queue someone looks at. A silent null
routes to `done`, which is a queue nobody looks at.

### The shape of every real defect found so far

The deck reports that all eight defects found in the `src/echooo` codebase had the same
shape `UNVERIFIED`:

> a value of the right type, in a field with the right name, that was wrong.

None was caught by a passing test, by lint, or by a success-rate dashboard. Every one
was caught by someone recomputing the value instead of reading it. That is worth
knowing before trusting a green build.

## Two envelopes, one platform

A real defect found in this codebase on 30 August 2026, kept here as a worked example.

Instagram returns two different response shapes:

```
web_profile_info    ->  {"data": {"user": {...}}}
users/{id}/info/    ->  {"user": {...}}
```

`classify()` matched only the nested form, so **every healthy identity response was
classified `NOT_FOUND`** — with HTTP 200 the whole time. It was found by running the
endpoint, not by reading the code, and it would have been invisible in any
status-code-based health metric.

The fix matches both, and the test that locks it names the failure rather than the
assertion:

```python
def test_identity_envelope_is_not_misread_as_missing() -> None:
```

## Providers

| Provider | Status | Use |
|---|---|---|
| `local_provider` | `BUILT` | Development and tests |
| GCS | `DESIGNED` | Production |

Behind `base_provider.py` + `Providers/` + `rawstore_factory.py` — the same pluggable
shape `echooo-backend` uses in `app/Core/Storage/`, so swapping the backing store never
touches calling code.

## Retention

`DESIGNED`. Not built, and it needs deciding before production.

At a million captures a day and ~86 KB each `MEASURED`, the raw store grows about
**2.6 TB/month**. Object storage is cheap, but unbounded growth is not a plan.

The tension is real and worth stating rather than defaulting: raw bytes are only
valuable while you might still re-parse them, but the defects worth replaying are
exactly the ones discovered late. A tiered policy — hot for 30 days, cold to 12 months,
then delete — is the obvious shape. The number needs a decision, not a default.
