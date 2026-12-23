"""Component registry for pluggable engines, adapters, and models.

Settings refer to component names, not classes. The registry rejects duplicate and
unknown names with a clear error. Phase 0 provides the registry only; components
register themselves in later phases.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

KINDS = frozenset(
    {
        "data_source",
        "engine",
        "model_runtime",
        "storage",
        "chart",
        "secrets",
        "broker",
        "clock",
        "cost_preset",
    }
)


class RegistryError(ValueError):
    """Raised for an unknown kind, duplicate name, or missing component."""

    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Component:
    """Small manifest entry for a registered component."""

    name: str
    kind: str
    version: str
    factory: Callable[..., Any]
    capabilities: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()
    terms_note: str = ""


class Registry:
    """Maps (kind, name) to a component manifest."""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], Component] = {}

    def register(self, component: Component) -> None:
        if component.kind not in KINDS:
            raise RegistryError("UNKNOWN_KIND", f"Component kind is not allowed: {component.kind}")
        if not component.name or not component.version:
            raise RegistryError("BAD_COMPONENT", "Component name and version must be non-empty")
        key = (component.kind, component.name)
        if key in self._items:
            raise RegistryError("DUPLICATE_COMPONENT", f"A {component.kind} named {component.name} is already registered")
        self._items[key] = component

    def get(self, kind: str, name: str) -> Component:
        try:
            return self._items[(kind, name)]
        except KeyError:
            raise RegistryError("UNKNOWN_COMPONENT", f"No {kind} named {name} is registered") from None

    def names(self, kind: str | None = None) -> list[str]:
        return sorted(name for (item_kind, name) in self._items if kind is None or item_kind == kind)

    def manifests(self) -> list[Component]:
        return [self._items[key] for key in sorted(self._items)]


REGISTRY = Registry()
