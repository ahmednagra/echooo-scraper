# scripts/new_platform.py
"""Scaffold a new platform package from app/Platforms/_Template/.

    PYTHONPATH=. python scripts/new_platform.py twitch --root https://www.twitch.tv
    PYTHONPATH=. python scripts/new_platform.py twitch --root ... --dry-run

Creates app/Platforms/Twitch/ with every file renamed and every Template
reference rewritten, then prints the three lines you still have to add by hand.

Those three are deliberate. Getting to literally zero would need either a
directory scan at startup (slow, breaks packaged builds) or every adapter
registering itself on import (loads all 45 to find one). Both are worse
architectures bought to make a sentence sound better.
"""

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "app" / "Platforms" / "_Template"

SLUG_RE = re.compile(r"^[a-z][a-z0-9_]{1,29}$")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("slug", help="lowercase platform slug, e.g. twitch")
    parser.add_argument("--root", required=True, help="site root, e.g. https://www.twitch.tv")
    parser.add_argument("--domain", help="domain for URL matching (default: derived from --root)")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    slug = args.slug.lower()
    if not SLUG_RE.match(slug):
        print(f"error: {slug!r} is not a valid slug (lowercase, starts with a letter)", file=sys.stderr)
        return 2

    name = slug.title().replace("_", "")
    domain = args.domain or args.root.split("://")[-1].split("/")[0].removeprefix("www.")
    target = ROOT / "app" / "Platforms" / name

    if target.exists():
        print(f"error: {target.relative_to(ROOT)} already exists", file=sys.stderr)
        return 1
    if not TEMPLATE.is_dir():
        print(f"error: template missing at {TEMPLATE}", file=sys.stderr)
        return 1

    created: list[Path] = []
    for src in sorted(TEMPLATE.rglob("*.py")):
        rel = src.relative_to(TEMPLATE)
        dst = target / rel.parent / rel.name.replace("Template", name)
        text = (
            src.read_text(encoding="utf-8")
            # TEMPLATE before Template before template — longest first, and the
            # enum member must be rewritten or every record produced by the new
            # adapter is silently tagged Platform.TEMPLATE.
            .replace("Platform.TEMPLATE", f"Platform.{slug.upper()}")
            .replace("_Template", name)
            .replace("Template", name)
            .replace("template", slug)
            .replace("https://www.example.com", args.root)
            .replace("https://api.example.com", args.root.replace("://www.", "://api."))
            # The regex-escaped form first: patterns contain example\.com, which
            # the plain replace below would leave with a stray backslash.
            .replace("example\\.com", domain.replace(".", "\\."))
            .replace("example.com", domain)
        )
        created.append(dst)
        if args.dry_run:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(text, encoding="utf-8")

    if not args.dry_run:
        shutil.copystat(TEMPLATE, target)

    verb = "would create" if args.dry_run else "created"
    print(f"\n{verb} {len(created)} files in app/Platforms/{name}/")
    for path in created:
        print(f"  {path.relative_to(ROOT).as_posix()}")

    print(f"""
Three lines left, by hand:

1. app/Domain/enums.py — add to Platform
     {slug.upper()} = "{slug}"

2. app/Platforms/registry.py — add to _REGISTRY
     _Entry(
         platform="{slug}",
         path="app.Platforms.{name}.{name}Adapter:{name}Adapter",
         pattern=re.compile(r"(?:https?://)?(?:www\\.)?{domain.replace(".", chr(92) + chr(92) + ".")}/", re.IGNORECASE),
     ),

3. config/platforms.py — add a block, and SHIP IT DISABLED
     "{slug}": {{
         "state": "disabled",       # until the adapter actually works
         "requests_per_ip_per_hour": 60,
         "burst": 5,
         "impersonate": "chrome",
         "egress_provider": "residential",
         "session_pool_size": 8,
         "browser_engine": None,
         "parser_version": "v1",
     }},

Then work the TODOs in {name}Adapter.py, and read docs/ADDING_A_PLATFORM.md.
Ship it disabled: an admitted platform with no working adapter fails deep in the
fetch loop after spending an address, instead of being refused for free.
""")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
