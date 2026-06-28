"""
Role-Based Access Control (RBAC) for AutoRESTify.

Provides concrete implementations of AuthProvider and AccessPolicy:

  - RBACUser         — user with a name and a list of roles
  - RBACPolicy       — maps (role, resource) → allowed actions
  - TokenAuthProvider — resolves a Bearer token to an RBACUser

Quickstart:

    from autorestify.core.rbac import RBACUser, RBACPolicy, TokenAuthProvider
    from autorestify.core.security import SecurityManager

    policy = RBACPolicy({
        "admin":  {"*":        {"read", "write", "delete"}},
        "reader": {"*":        {"read"}},
        "editor": {"products": {"read", "write"}},
    })

    auth = TokenAuthProvider({
        "tok-alice": RBACUser(name="alice", roles=["admin"]),
        "tok-bob":   RBACUser(name="bob",   roles=["reader"]),
    })

    security = SecurityManager(auth_provider=auth, access_policy=policy)
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Set

from autorestify.core.security import AuthProvider, AccessPolicy


@dataclass
class RBACUser:
    """Authenticated user carrying role membership."""

    name: str
    roles: list = field(default_factory=list)


class RBACPolicy(AccessPolicy):
    """
    Permission matrix: role → resource → set of actions.

    Use ``"*"`` as resource to grant access to every collection.
    Valid actions: ``"read"``, ``"write"``, ``"delete"``.
    """

    def __init__(
        self,
        permissions: Optional[Dict[str, Dict[str, Set[str]]]] = None,
    ) -> None:
        # Deep-copy so callers cannot mutate our internal state.
        self._permissions: Dict[str, Dict[str, Set[str]]] = {
            role: {res: set(actions) for res, actions in resources.items()}
            for role, resources in (permissions or {}).items()
        }

    def grant(self, role: str, resource: str, actions: Set[str]) -> None:
        """Add (or replace) permissions for a role on a resource."""
        if role not in self._permissions:
            self._permissions[role] = {}
        self._permissions[role][resource] = set(actions)

    def revoke(self, role: str, resource: str) -> None:
        """Remove permissions for a role on a resource."""
        self._permissions.get(role, {}).pop(resource, None)

    # ------------------------------------------------------------------
    # AccessPolicy interface
    # ------------------------------------------------------------------

    def can_read(self, user: Any, resource: str) -> bool:
        return self._check(user, resource, "read")

    def can_write(self, user: Any, resource: str) -> bool:
        return self._check(user, resource, "write")

    def can_delete(self, user: Any, resource: str) -> bool:
        return self._check(user, resource, "delete")

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _check(self, user: Any, resource: str, action: str) -> bool:
        roles = user.roles if isinstance(user, RBACUser) else []
        for role in roles:
            role_perms = self._permissions.get(role, {})
            if action in role_perms.get("*", set()):
                return True
            if action in role_perms.get(resource, set()):
                return True
        return False


class TokenAuthProvider(AuthProvider):
    """
    Bearer-token authentication provider.

    Reads the ``Authorization: Bearer <token>`` header and resolves
    the token to an ``RBACUser`` from the supplied mapping.
    Requests without a valid token are rejected (returns ``None``).
    """

    def __init__(self, token_map: Dict[str, RBACUser]) -> None:
        self._tokens: Dict[str, RBACUser] = dict(token_map)

    async def authenticate(self, request: Any) -> Optional[RBACUser]:
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        token = header[len("Bearer "):]
        return self._tokens.get(token)
