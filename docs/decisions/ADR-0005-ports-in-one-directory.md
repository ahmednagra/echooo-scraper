# ADR-0005 — Every Protocol lives in `app/Ports/`

**Status:** Accepted · `BUILT`
**Date:** 31 August 2026
**Supersedes:** the implicit convention of declaring contracts beside their implementations

## Context

Contracts were declared in two different places, and nobody had noticed:

| Pattern | Files |
|---|---|
| Contract at the layer root | `app/Platforms/base.py`, `app/Fetch/base_client.py` |
| Contract inside `Providers/` | `app/Egress/Providers/base_provider.py`, `app/Core/RawStore/base_provider.py`, `app/Admission/Providers/base_provider.py` |

Two shapes for one job. At four seams that is survivable; the `src/echooo` design
names **22**, and at that count it is not.

Abdullah raised the question in *Two Repos, Nine Agreements* (31 Aug 2026),
arguing that `app/Ports/` follows the `echooo-backend` convention rather than
bending it: `Ports` is a PascalCase layer directory under `app/`, and the
convention describes where *implementations* live, not contracts. He cited
`app/Platforms/base.py` as precedent. He was right, and the inconsistency above —
which he could not see — argues his case harder than anything in his document.

## Decision

Every Protocol lives in `app/Ports/`, one file per port, exported through
`app/Ports/__init__.py` along with a `Ports` dataclass that carries the whole
boundary as **one object**.

```python
Ports(transport=..., egress=..., session=..., rawstore=..., policy=..., platform=...)
```

Every field defaults to `None`, so a test names only what it exercises and
adding port #7 never touches an existing call site.

## Why one object

The contract suite is projected at roughly **26 tests × 9 scenarios × 45
platforms ≈ 10,500 runs**. If each test assembles the ports by hand, adding port
#23 is a mechanical edit across all of them — and people quietly stop following a
pattern that expensive. Widening the seam has to be one edit, not ten thousand.

## Why Protocols, not base classes

The kernel depends on the *shape* of a thing, never a concrete class. Nothing
imports from `app/Ports/` in order to implement a port. Verified by test:
`InstagramAdapter`, `AsyncioFetchClient`, `LocalRawStoreProvider` and
`ConfigPolicyStore` all satisfy their Protocols without inheriting from them.

That is what lets an in-memory fake, a `curl_cffi` client and a Crawlee crawler
be interchangeable at the seam.

## Consequences

**Good.** One place to read the whole boundary. One edit to widen it. Tests build
one object. The two-pattern inconsistency is gone.

**The rule this directory lives under.** Protocols only — no implementations, no
helpers, no base class carrying behaviour. **The moment a port grows a default
method it stops being a boundary and becomes an inheritance root**, and the
hand-over-one-object property dies with it.

Concrete bases stay beside their implementations, and keep their defaults:

```
app/Platforms/base.py                     PlatformAdapter — default sign() / absorb()
app/Egress/Providers/base_provider.py     EgressProvider
app/Admission/Providers/base_provider.py  PolicyStore
app/Core/RawStore/base_provider.py        RawStoreProvider
```

**Open.** 6 ports exist against 22 in the design. The rest arrive with the
scheduler, the queue and the commit layer. Nothing enforces the Protocols-only
rule yet — a CI check that fails if `app/Ports/` contains a function body is
`DESIGNED`, not written.
