"""
AutoRESTify — Dynamic REST API engine from JSON collections.

Quickstart::

    from autorestify import create_app
    import uvicorn

    uvicorn.run(create_app(), host="0.0.0.0", port=8000)

With RBAC and multi-tenancy::

    from autorestify import (
        create_app, Database,
        RBACUser, RBACPolicy, TokenAuthProvider, SecurityManager,
        HeaderTenantResolver,
    )
"""

from autorestify.api.app_factory import create_app
from autorestify.api.router_factory import create_router
from autorestify.core.security import SecurityManager, AuthProvider, AccessPolicy
from autorestify.core.rbac import RBACUser, RBACPolicy, TokenAuthProvider
from autorestify.core.tenant import TenantResolver, HeaderTenantResolver, SingleTenantResolver
from autorestify.storage.base import Database

__version__ = "2.0.0"

__all__ = [
    "create_app",
    "create_router",
    "Database",
    "SecurityManager",
    "AuthProvider",
    "AccessPolicy",
    "RBACUser",
    "RBACPolicy",
    "TokenAuthProvider",
    "TenantResolver",
    "HeaderTenantResolver",
    "SingleTenantResolver",
]
