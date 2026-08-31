# app/Domain/field.py
"""A value plus what is known about it.

Adopted from `echooo_scraper_pipeline`, which is right that this is the hardest
thing to add later - and therefore has to land before the storage layer.

THE PROBLEM IT SOLVES

Without qualifiers, three completely different situations collapse into `None`:

    we measured zero
    the platform does not publish this at all
    we tried and the request failed

A consumer cannot tell them apart, and every average computed downstream is
quietly wrong. A brand asking why a creator with two million followers shows as
zero is the version of this that reaches a customer.

FOUR QUALIFIERS

    state          did we observe it, calculate it, or is it absent - and why
    precision      exact, or did the platform round it
    provenance     which request produced this number
    comparability  who this may honestly be compared against

The last one is what makes this a product rather than a spreadsheet. An
Instagram view and a YouTube view are not the same unit, and Instagram itself
publishes two numbers for the same clip that differ by roughly 4x
(98,431,045 against 25,259,557 on one measured media item). The format says so,
per field, instead of letting the client discover it.
"""

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Generic, TypeVar

T = TypeVar("T")


class FieldState(StrEnum):
    OBSERVED = "observed"  # read directly from the platform's response
    CALCULATED = "calculated"  # derived by us from observed values
    ABSENT = "absent"  # the platform does not publish this
    WITHHELD = "withheld"  # exists but is private to us (private account)
    FAILED = "failed"  # we tried to read it and could not


class Precision(StrEnum):
    EXACT = "exact"
    ROUNDED = "rounded"  # "1.2M" — the platform rounded before we saw it
    ESTIMATED = "estimated"  # we inferred it
    UNKNOWN = "unknown"


class Comparability(StrEnum):
    """Who this value may honestly be compared against."""

    CROSS_PLATFORM = "cross_platform"  # a follower is a follower everywhere
    PLATFORM_ONLY = "platform_only"  # only against the same platform
    METRIC_ONLY = "metric_only"  # only against the identical metric+endpoint
    INCOMPARABLE = "incomparable"  # definition is ambiguous — views vs plays


@dataclass(frozen=True, slots=True)
class Field(Generic[T]):
    """One value and everything a consumer needs to use it responsibly."""

    value: T | None
    state: FieldState = FieldState.OBSERVED
    precision: Precision = Precision.EXACT
    provenance: str | None = None  # rawstore key or endpoint that produced it
    comparability: Comparability = Comparability.PLATFORM_ONLY
    note: str | None = None

    @property
    def is_usable(self) -> bool:
        """True only when a number is actually present and was really seen."""
        return self.value is not None and self.state in (FieldState.OBSERVED, FieldState.CALCULATED)

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "value": self.value,
            "state": self.state.value,
            "precision": self.precision.value,
            "comparability": self.comparability.value,
        }
        if self.provenance:
            out["provenance"] = self.provenance
        if self.note:
            out["note"] = self.note
        return out


def observed(
    value: T,
    *,
    provenance: str | None = None,
    precision: Precision = Precision.EXACT,
    comparability: Comparability = Comparability.PLATFORM_ONLY,
) -> Field[T]:
    return Field(
        value=value,
        state=FieldState.OBSERVED,
        precision=precision,
        provenance=provenance,
        comparability=comparability,
    )


def absent(note: str | None = None) -> Field[Any]:
    """The platform does not publish this. Distinct from a failure to read it."""
    return Field(value=None, state=FieldState.ABSENT, precision=Precision.UNKNOWN, note=note)


def withheld(note: str | None = None) -> Field[Any]:
    """Exists but is not visible to us — a private account, most often."""
    return Field(value=None, state=FieldState.WITHHELD, precision=Precision.UNKNOWN, note=note)


def failed(note: str | None = None) -> Field[Any]:
    """We tried to read it and could not. Never conflate this with a real zero."""
    return Field(value=None, state=FieldState.FAILED, precision=Precision.UNKNOWN, note=note)


def ambiguous_views(value: int, *, provenance: str | None = None) -> Field[int]:
    """Instagram publishes two numbers for the same clip that differ ~4x —
    98,431,045 against 25,259,557 on one measured item. Until the product
    decides which one we mean and says so in the contract, any play/view count
    carries INCOMPARABLE so a client cannot silently cross-check it against
    their own dashboard and conclude we are wrong.
    """
    return Field(
        value=value,
        state=FieldState.OBSERVED,
        precision=Precision.EXACT,
        provenance=provenance,
        comparability=Comparability.INCOMPARABLE,
        note="Instagram publishes play and view counts that differ ~4x; unit undecided",
    )
