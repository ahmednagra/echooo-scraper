# app/Ports/__init__.py
"""Every Protocol in the system, in one directory.

WHY ONE DIRECTORY

Adopted from `echooo_scraper_pipeline` (Abdullah, 31 Aug 2026). The argument is
about test cost, and it is right:

    the contract suite runs roughly 26 tests x 9 scenarios x 45 platforms.
    If each test has to assemble the ports by hand, adding port #23 is a
    mechanical edit across all ~10,500 - and people quietly stop following
    a pattern that expensive.

Handing the set over as ONE object makes widening the seam a single edit.

    def make_ports(**overrides) -> Ports        # tests build one object
    engine = Engine(ports)                      # kernel takes one argument

WHY PROTOCOLS AND NOT BASE CLASSES

The kernel depends on the *shape* of a thing, never a concrete class, so an
implementation never imports from here. `curl_cffi` clients, in-memory fakes and
Crawlee crawlers all satisfy `TransportPort` without inheriting anything.

THE ONE RULE FOR THIS DIRECTORY

Protocols only. No implementations, no helpers, no base class carrying
behaviour. The moment a port grows a default method it stops being a boundary
and becomes an inheritance root, and the hand-over-one-object property dies
with it. Concrete bases live beside their implementations:

    app/Platforms/base.py                     PlatformAdapter (default sign/absorb)
    app/Egress/Providers/base_provider.py     EgressProvider
    app/Admission/Providers/base_provider.py  PolicyStore
    app/Core/RawStore/base_provider.py        RawStoreProvider

STATUS

6 ports exist. The `src/echooo` design names 22; the rest arrive with the
scheduler, the queue and the commit layer. `Ports` is deliberately a plain
dataclass with defaults so a new field never breaks an existing construction.
"""

from dataclasses import dataclass

from app.Ports.egress import EgressPort
from app.Ports.platform import PlatformPort
from app.Ports.policy import PolicyPort
from app.Ports.rawstore import RawStorePort
from app.Ports.session import SessionPort
from app.Ports.transport import TransportPort

__all__ = [
    "EgressPort",
    "PlatformPort",
    "PolicyPort",
    "Ports",
    "RawStorePort",
    "SessionPort",
    "TransportPort",
]


@dataclass(frozen=True, slots=True)
class Ports:
    """The whole boundary, handed over as one object.

    Every field defaults to None so a test names only what it exercises, and
    adding port #7 never touches an existing call site.
    """

    transport: TransportPort | None = None
    egress: EgressPort | None = None
    session: SessionPort | None = None
    rawstore: RawStorePort | None = None
    policy: PolicyPort | None = None
    platform: PlatformPort | None = None

    def require(self, name: str) -> object:
        """Fetch a port, failing loudly if it was not supplied.

        A missing port must not surface as an AttributeError three frames deep
        in a fetch loop; the caller forgot to wire it, and the message should
        say so.
        """
        port = getattr(self, name, None)
        if port is None:
            raise ValueError(f"Port {name!r} was not supplied to Ports(...)")
        return port
