# Turning a platform on and off

How to stop capturing a platform without a deploy, and what happens to work
already queued for it.

## The four states

Binary on/off is not enough. There are three distinct reasons a platform stops
being captured, and they need different handling of the work already queued.

| State | Capture | Replay | Queued work | Use when |
|---|:---:|:---:|---|---|
| `enabled` | yes | yes | proceeds | Normal |
| `paused` | no | **yes** | **requeued** — resumes on re-enable | The platform broke and you are fixing it |
| `replay_only` | no | yes | requeued | Fixing a parser: replay is safe, live traffic is not |
| `disabled` | no | no | **held** for a person | Compliance, legal, or cost |

Two distinctions carry the weight:

**`paused` still allows replay.** A platform is usually paused *because* its parser
broke, and replay over stored bytes is how that gets fixed. Blocking replay while
paused would block the repair.

**`disabled` holds work rather than requeueing or dropping it.** Requeueing captures
for a platform stopped on legal advice is wrong. So is silently dropping them. It
waits for a person — this is the deck's `hold` destination.

## Where the check happens

At admission — **before** a queue row is claimed, before an address is leased, before
an identity is acquired. Checking any later would mean the check itself costs money.

```
request ──► ADMISSION ──► claim ──► lease address ──► acquire identity ──► fetch
               │
               └─► refused: 0 bytes, 0 addresses, 0 identities
```

Measured with the kill switch on: three accounts refused in **0.8 ms, zero bytes, no
address leased**, and egress pool `attempts: 0`.

That last number matters. A refusal is not a failure. If refusals counted as failures,
a paused platform would drag down the success rate that sizes your address fleet, and
you would buy addresses to fix a problem that does not exist.

## Precedence

Highest wins. First store with an opinion decides.

| # | Source | Status | Changing it needs |
|---|---|---|---|
| 1 | `env` | `BUILT` | An environment variable and a worker restart |
| 2 | `runtime` — database or Redis | `DESIGNED` | An API call. Nothing yet |
| 3 | `config/platforms.py` | `BUILT` | A deploy |

## Stopping a platform right now

The 3am control. No database, no deploy, no code change.

```bash
export ECHOOO_DISABLED_PLATFORMS=tiktok,youtube
```

Then restart the workers. Anything listed is `disabled`. It is deliberately blunt and
trivially typeable, because the situations that need it are not the ones where you want
to be remembering syntax.

For a specific state:

```bash
export ECHOOO_PLATFORM_STATE=instagram=replay_only,tiktok=paused
```

Both may be set; the precise form wins for platforms named in both.

Check what is in effect:

```bash
PYTHONPATH=. python scripts/platforms.py          # table
PYTHONPATH=. python scripts/platforms.py --json   # machine-readable
```

```
PLATFORM   STATE        CAPTURE  REPLAY  SOURCE   WHY
-----------------------------------------------------------
instagram  capturing    yes      yes     config   static default
tiktok     off          no       no      config   static default
youtube    off          no       no      config   static default
```

## Two ways this fails closed

Both are deliberate, and both are tested.

**An unknown platform is refused, not allowed.** A platform with no entry in
`config/platforms.py` is one nobody set a budget for. Defaulting it on is how
unbudgeted spend starts.

**A typo in an override is treated as `disabled`.** `ECHOOO_PLATFORM_STATE=instagram=enabledd`
resolves to `disabled` with an error logged. An unparseable override means someone was
trying to stop something; refusing is the safe reading of that intent. Failing open
would ignore the attempt precisely when it mattered.

## Current shipped state

| Platform | State | Why |
|---|---|---|
| `instagram` | `enabled` | The reference adapter. `RUNNING` |
| `tiktok` | `disabled` | No adapter built |
| `youtube` | `disabled` | No adapter built |

A platform with no adapter that was nonetheless admitted would fail deep in the fetch
loop *after* spending an address. Shipping the unbuilt ones disabled makes that failure
free and legible instead.

## What is not built

**The runtime store.** Today the only no-deploy control is an environment variable,
which needs a worker restart and does not survive as a queryable record of who changed
what and when. `PlatformPolicy` already takes an ordered list of stores, so a
Postgres-backed one slots between `env` and `config` without touching callers — but it
does not exist yet.

Until it does, `scripts/platforms.py` is read-only on purpose. A control that silently
fails to persist is worse than no control, so it prints the command to run instead of
pretending to write.

**Per-tenant and per-account overrides.** Platform-level only. Stopping capture for one
brand's accounts, or one region under a compliance rule, needs the runtime store first.

**Automatic pausing.** Nothing watches the block rate and pauses a platform on its own.
The deck's alarm thresholds exist; wiring them to this gate is the obvious next step and
is not done. Today a human notices and types the variable.
