from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class TenantResolver(ABC):
    """Resolves the current tenant ID from an incoming request."""

    @abstractmethod
    async def resolve(self, request: Any) -> str:
        pass


class HeaderTenantResolver(TenantResolver):
    """
    Reads the tenant ID from a request header.

    Default header: ``X-Tenant-ID``.
    Falls back to ``"default"`` when the header is absent.
    """

    __slots__ = ("_header",)

    def __init__(self, header: str = "X-Tenant-ID") -> None:
        self._header = header

    async def resolve(self, request: Any) -> str:
        return request.headers.get(self._header) or "default"


class SingleTenantResolver(TenantResolver):
    """Always returns ``"default"`` — single-tenant / no-op mode."""

    async def resolve(self, request: Any) -> str:
        return "default"
