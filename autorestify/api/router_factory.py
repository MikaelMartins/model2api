from __future__ import annotations

from typing import Any, Optional

from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route, Router

from autorestify.core.schema_inference import SchemaInferer
from autorestify.core.security import SecurityManager
from autorestify.core.tenant import TenantResolver, SingleTenantResolver
from autorestify.storage.base import Database
from autorestify.storage.repository import Repository

_RESERVED = frozenset({"page", "page_size", "order_by", "order", "tenant_id"})


def _json(data: Any, status: int = 200) -> JSONResponse:
    return JSONResponse(data, status_code=status)


def _err(detail: str, status: int) -> JSONResponse:
    return JSONResponse({"detail": detail}, status_code=status)


def create_router(
    security: Optional[SecurityManager] = None,
    database: Optional[Database] = None,
    tenant_resolver: Optional[TenantResolver] = None,
) -> Router:

    db = database or Database()
    repo = Repository(db)
    inferer = SchemaInferer()
    sec = security or SecurityManager()
    tenant = tenant_resolver or SingleTenantResolver()

    # ------------------------------------------------------------------
    # Health
    # ------------------------------------------------------------------

    async def health(request: Request) -> JSONResponse:
        return _json({"status": "AutoRESTify running"})

    # ------------------------------------------------------------------
    # Upload
    # ------------------------------------------------------------------

    async def upload(request: Request) -> JSONResponse:
        try:
            user = await sec.authenticate(request)
            sec.authorize_write(user, "system")
        except PermissionError as exc:
            return _err(str(exc), 403)

        try:
            body: dict[str, Any] = await request.json()
        except Exception:
            return _err("Invalid JSON body", 400)

        collection = body.get("collection")
        documents = body.get("documents")

        if not collection:
            return _err("Missing 'collection'", 400)
        if not isinstance(documents, list):
            return _err("'documents' must be a list", 400)

        schema = inferer.infer(documents)
        tid = await tenant.resolve(request)

        await repo.create_tables_from_schema(collection, schema)
        for doc in documents:
            await repo.insert(collection, doc, tenant_id=tid)

        return _json({"message": "Collection registered", "collection": collection, "schema": schema})

    # ------------------------------------------------------------------
    # Collection list + create
    # ------------------------------------------------------------------

    async def collection_get(request: Request) -> JSONResponse:
        collection = request.path_params["collection"]

        try:
            user = await sec.authenticate(request)
            sec.authorize_read(user, collection)
        except PermissionError as exc:
            return _err(str(exc), 403)

        if not repo.table_exists(collection):
            return _err("Collection not found", 404)

        try:
            page = max(1, int(request.query_params.get("page", "1")))
        except ValueError:
            page = 1
        try:
            page_size = min(max(1, int(request.query_params.get("page_size", "20"))), 1000)
        except ValueError:
            page_size = 20

        order_by = request.query_params.get("order_by")
        order = request.query_params.get("order", "asc")
        if order not in ("asc", "desc"):
            order = "asc"

        filters = {k: v for k, v in request.query_params.items() if k not in _RESERVED}
        tid = await tenant.resolve(request)

        result = await repo.list(
            collection,
            filters=filters or None,
            page=page,
            page_size=page_size,
            order_by=order_by,
            order=order,
            tenant_id=tid,
        )
        return _json(result)

    async def collection_post(request: Request) -> JSONResponse:
        collection = request.path_params["collection"]

        try:
            user = await sec.authenticate(request)
            sec.authorize_write(user, collection)
        except PermissionError as exc:
            return _err(str(exc), 403)

        if not repo.table_exists(collection):
            return _err("Collection not found", 404)

        try:
            payload: dict[str, Any] = await request.json()
        except Exception:
            return _err("Invalid JSON body", 400)

        tid = await tenant.resolve(request)
        item_id = await repo.insert(collection, payload, tenant_id=tid)
        return _json({"id": item_id})

    # ------------------------------------------------------------------
    # Item get / update / delete
    # ------------------------------------------------------------------

    async def item_get(request: Request) -> JSONResponse:
        collection = request.path_params["collection"]
        item_id = request.path_params["item_id"]

        try:
            user = await sec.authenticate(request)
            sec.authorize_read(user, collection)
        except PermissionError as exc:
            return _err(str(exc), 403)

        tid = await tenant.resolve(request)
        item = await repo.get(collection, item_id, tenant_id=tid)
        return _json(item) if item else _err("Item not found", 404)

    async def item_put(request: Request) -> JSONResponse:
        collection = request.path_params["collection"]
        item_id = request.path_params["item_id"]

        try:
            user = await sec.authenticate(request)
            sec.authorize_write(user, collection)
        except PermissionError as exc:
            return _err(str(exc), 403)

        try:
            payload: dict[str, Any] = await request.json()
        except Exception:
            return _err("Invalid JSON body", 400)

        tid = await tenant.resolve(request)
        updated = await repo.update(collection, item_id, payload, tenant_id=tid)
        return _json({"status": "updated"}) if updated else _err("Item not found", 404)

    async def item_delete(request: Request) -> JSONResponse:
        collection = request.path_params["collection"]
        item_id = request.path_params["item_id"]

        try:
            user = await sec.authenticate(request)
            sec.authorize_delete(user, collection)
        except PermissionError as exc:
            return _err(str(exc), 403)

        tid = await tenant.resolve(request)
        deleted = await repo.delete(collection, item_id, tenant_id=tid)
        return _json({"status": "deleted"}) if deleted else _err("Item not found", 404)

    return Router([
        Route("/", health),
        Route("/upload", upload, methods=["POST"]),
        Route("/{collection}", collection_get, methods=["GET"]),
        Route("/{collection}", collection_post, methods=["POST"]),
        Route("/{collection}/{item_id:int}", item_get, methods=["GET"]),
        Route("/{collection}/{item_id:int}", item_put, methods=["PUT"]),
        Route("/{collection}/{item_id:int}", item_delete, methods=["DELETE"]),
    ])
