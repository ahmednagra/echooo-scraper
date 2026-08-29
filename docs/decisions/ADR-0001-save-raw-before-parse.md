# ADR-0001 — Save the raw reply before anything parses it

**Status:** Accepted · `BUILT`
**Date:** 30 August 2026

## Context

Parsers break. Platforms rename fields, change envelopes and rotate query identifiers
without notice — Instagram roughly every 3–6 months. When a parser is wrong, the
question is what it costs to fix.

At a million captures a day the answer determines whether the system is maintainable.

## Decision

The raw response is written to durable storage **before** any parser reads it, enforced
in shared code (`app/Fetch/base_client.py:persist_and_classify()`) rather than left to
each adapter.

## Alternatives

**Parse as it arrives, discard the bytes.** Cheaper on disk. But if a field was read
wrong, the evidence is gone and every affected account must be fetched again — weeks of
wall clock, the entire request budget, and a burst of traffic that raises the block
rate exactly when you are already behind.

**Save only on parse failure.** Sounds thrifty, and misses the case that matters: a
parser that *succeeds* while producing a wrong value. Every real defect found in the
`src/echooo` codebase so far was of that shape `UNVERIFIED` — right type, right field
name, wrong value. Those parses do not fail, so nothing would be saved.

## Consequences

**Good.** A parser defect becomes a re-parse: zero network calls, hours instead of
weeks, no additional block risk. It makes `quarantine` a cheap destination rather than
an expensive one, which is what lets [OUTCOMES.md](../OUTCOMES.md) route parse failures
somewhere recoverable.

**Cost.** ~2.6 TB/month of raw storage at a million captures a day `DERIVED`. Cheap,
but it needs a retention policy that does not yet exist.

**Obligation.** Parsers must be versioned and never edited in place, or replay runs
stored bytes through code that no longer means the same thing.

## Notes

The ordering must live in the kernel, not in a style guide. With 45 adapters, a rule
enforced by convention is a rule that eventually one author gets wrong — and the
failure is silent until the day you need the bytes.
