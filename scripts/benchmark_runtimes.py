# scripts/benchmark_runtimes.py
"""Compare the two fetch runtimes against the same adapter and the same handles.

Both drive the identical InstagramAdapter and write to the identical rawstore, so
the only variable is the runtime. Run it before committing to either.

    python scripts/benchmark_runtimes.py --handles nasa,natgeo --runtime asyncio
    python scripts/benchmark_runtimes.py --handles nasa,natgeo --runtime crawlee

Without proxies configured this will mostly report RATE_LIMITED after a handful
of requests, which is itself the useful result: it is the per-IP ceiling that
sizes the modem farm.
"""

import argparse
import asyncio
import time
from collections import Counter

from app.Core.Logger import logger
from app.Fetch.fetch_factory import get_fetch_client


async def run(runtime: str, platform: str, handles: list[str]) -> None:
    client = get_fetch_client(runtime)
    started = time.perf_counter()

    try:
        results = await client.fetch_many(platform, handles)
    finally:
        await client.aclose()

    elapsed = time.perf_counter() - started
    outcomes = Counter(r.outcome.value for r in results)
    ok = [r for r in results if r.outcome.value == "ok"]
    total_bytes = sum(r.bytes_in for r in results)

    print(f"\nruntime            {runtime}")
    print(f"requested          {len(handles)}")
    print(f"returned           {len(results)}")
    print(f"wall clock         {elapsed:.2f}s  ({len(handles) / elapsed:.1f} req/s)")
    print(f"outcomes           {dict(outcomes)}")
    print(f"bytes              {total_bytes:,}")
    if ok:
        print(f"bytes per success  {total_bytes / len(ok):,.0f}")
        print(f"median latency     {sorted(r.elapsed_ms for r in ok)[len(ok) // 2]}ms")

    stats = getattr(client, "stats", None)
    if callable(stats):
        print(f"pool               {stats()}")

    for result in ok[:3]:
        adapter_ref = result.request.ref
        print(f"  sample           {adapter_ref.handle} -> raw_key={result.raw_key}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", default="asyncio", choices=["asyncio", "crawlee"])
    parser.add_argument("--platform", default="instagram")
    parser.add_argument("--handles", default="nasa,natgeo,bbcearth")
    args = parser.parse_args()

    handles = [h.strip() for h in args.handles.split(",") if h.strip()]
    logger.info("Benchmarking %s over %d handles", args.runtime, len(handles))
    asyncio.run(run(args.runtime, args.platform, handles))


if __name__ == "__main__":
    main()
