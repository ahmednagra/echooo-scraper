# ADR-0002 — Identities and addresses are separate resources

**Status:** Accepted · `BUILT`
**Date:** 30 August 2026

## Context

Two things get you refused: your network address, and your identity (cookie jar, csrf
and auth tokens, header profile). They fail independently and they recover differently.

An early version of this system pooled addresses only. A checkpoint response was
classified as a block, which rotated the address and retried with the same dead cookie
jar — burning a healthy address, failing again, and driving the account toward
retry-exhaustion for entirely the wrong reason.

## Decision

`SessionPool` (identities) and `EgressPool` (addresses) are separate, each with its own
health tracking and recovery. `CHALLENGE` and `BLOCKED` are distinct outcomes that
retire different resources:

```python
EJECT_SESSION_OUTCOMES = {CHALLENGE}   # burn the identity, keep the address
EJECT_EGRESS_OUTCOMES  = {BLOCKED}     # burn the address, keep the identity
```

While an identity is healthy it stays bound to its address — the cookies were issued to
that address, and rotating one under the other is itself a detection signal.

## Alternatives

**One pool of (address + cookies) pairs.** Simpler. But it throws away a good address
every time an identity is challenged, and a warm identity every time an address is
blocked. At a million a day both are scarce.

**No identity concept — fresh cookies per request.** As anomalous as one identity for a
million requests, and it forfeits the warming that `absorb()` provides.

## Evidence

Two mature codebases converged on this boundary independently:

- **Crawlee** ships `SessionPool` alongside a distinct `ProxyConfiguration`.
- **TikTok-Api** maintains a session pool where each session carries its own cookies,
  tokens and proxy, with `is_valid` health and a separate `_recover_sessions()` path.
- **instagrapi** dedicates a whole module (`mixins/challenge.py`) to challenge
  handling, which is a strong signal it is not an edge case.

## Consequences

**Good.** A challenge costs one identity, not an address. A block costs one address,
not a warm cookie jar. Identities persist across restarts via `dump()` / `load()`.

**Cost.** Two pools to reason about, and a sticky binding that must be released on
every path including failure.

**Open.** The `src/echooo` system has no identity concept in its 22 ports. Adding one
is a 23rd port, not a change to the existing 22 — see the alignment review.
