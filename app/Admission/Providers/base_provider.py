# app/Admission/Providers/base_provider.py
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.Domain.enums import PlatformState


@dataclass(frozen=True, slots=True)
class StateRecord:
    """One source's opinion about a platform, with why and who.

    reason and actor are not decoration. A platform found disabled at 3am is
    useless information without them - the first question is always whether it
    was turned off deliberately or by accident.
    """

    state: PlatformState
    reason: str | None = None
    actor: str | None = None


class PolicyStore(ABC):
    """A source of platform state.

    Stores are consulted in precedence order and the first hit wins, so each one
    returns None for platforms it holds no opinion about rather than guessing a
    default. Only the lowest-precedence store is allowed to answer for everything.
    """

    name: str

    @abstractmethod
    def get(self, platform: str) -> StateRecord | None: ...

    @abstractmethod
    def all(self) -> dict[str, StateRecord]: ...

    def set(self, platform: str, record: StateRecord) -> None:
        """Optional. Immutable stores (env, config file) raise."""
        raise NotImplementedError(f"{self.name} store is read-only")
