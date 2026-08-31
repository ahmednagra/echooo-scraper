# app/Ports/platform.py
"""Platform: the one port a platform author implements.

Declared here rather than in `app/Platforms/` so that every Protocol in the
system lives in one directory. See `app/Ports/__init__.py` for why that matters.

The concrete base class with its default `sign()` and `absorb()` stays at
`app/Platforms/base.py` — a Protocol may not carry behaviour, or it stops being
a boundary and becomes an inheritance root.
"""

import re
from typing import ClassVar, Protocol, runtime_checkable

from app.Domain.entities import AccountRef, AccountSnapshot, FetchRequest
from app.Domain.enums import FetchOutcome, Platform


@runtime_checkable
class PlatformPort(Protocol):
    """Five pure methods. No I/O in any of them.

    The kernel does the fetching, the leasing, the budgeting and the saving, so
    a platform author cannot get retries, budgets or save-before-parse wrong —
    they are never handed anything that could.
    """

    category: ClassVar[str]
    subcategory: ClassVar[str]
    pattern: ClassVar[re.Pattern[str]]
    root: ClassVar[str]
    platform: ClassVar[Platform]

    def resolve(self, identifier: str) -> AccountRef: ...

    def build_request(self, ref: AccountRef, mode: str = "profile") -> FetchRequest: ...

    def sign(self, request: FetchRequest, session: object) -> FetchRequest: ...

    def absorb(self, session: object, response_headers: dict[str, str], body: bytes) -> None: ...

    def classify(self, status_code: int, body: bytes) -> FetchOutcome: ...

    def parse(self, body: bytes, ref: AccountRef) -> AccountSnapshot: ...
