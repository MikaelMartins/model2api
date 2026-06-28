from __future__ import annotations

from typing import Optional

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import JSONResponse

from autorestify.core.security import SecurityManager
from autorestify.core.tenant import TenantResolver
from autorestify.storage.base import Database

from .router_factory import create_router


async def _on_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


def create_app(
    security: Optional[SecurityManager] = None,
    database: Optional[Database] = None,
    tenant_resolver: Optional[TenantResolver] = None,
) -> Starlette:
    router = create_router(
        security=security,
        database=database,
        tenant_resolver=tenant_resolver,
    )
    return Starlette(
        routes=router.routes,
        exception_handlers={HTTPException: _on_http_error},
    )
