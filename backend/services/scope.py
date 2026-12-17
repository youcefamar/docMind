"""Category selectors for public queries and server-defined reader permissions."""
from __future__ import annotations

CategoryScope = str | frozenset[str] | None


def matches_scope(category: str, scope: CategoryScope) -> bool:
    if isinstance(scope, frozenset):
        return category in scope
    return not scope or scope.casefold() in ("all", category.casefold())
