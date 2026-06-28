import pytest
from starlette.testclient import TestClient

from autorestify import create_app
from autorestify.core.rbac import RBACUser, RBACPolicy, TokenAuthProvider
from autorestify.core.security import SecurityManager
from autorestify.storage.base import Database


_POLICY = RBACPolicy({
    "admin":  {"*":        {"read", "write", "delete"}},
    "reader": {"*":        {"read"}},
    "editor": {"clientes": {"read", "write"}},
})

_TOKEN_MAP = {
    "tok-admin":  RBACUser(name="alice", roles=["admin"]),
    "tok-reader": RBACUser(name="bob",   roles=["reader"]),
    "tok-editor": RBACUser(name="carol", roles=["editor"]),
}

_UPLOAD_PAYLOAD = {
    "collection": "clientes",
    "documents": [
        {"name": "Ana", "age": 30},
        {"name": "Carlos", "age": 25},
    ],
}


@pytest.fixture
def rbac_client():
    auth = TokenAuthProvider(_TOKEN_MAP)
    security = SecurityManager(auth_provider=auth, access_policy=_POLICY)
    db = Database(database_url="sqlite:///:memory:")
    return TestClient(create_app(security=security, database=db))


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# Admin — full access

def test_admin_can_upload(rbac_client):
    assert rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin")).status_code == 200


def test_admin_full_crud(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))

    assert rbac_client.get("/clientes", headers=_auth("tok-admin")).status_code == 200

    r = rbac_client.post("/clientes", json={"name": "Novo", "age": 18}, headers=_auth("tok-admin"))
    assert r.status_code == 200
    iid = r.json()["id"]

    assert rbac_client.put(f"/clientes/{iid}", json={"age": 19}, headers=_auth("tok-admin")).status_code == 200
    assert rbac_client.delete(f"/clientes/{iid}", headers=_auth("tok-admin")).status_code == 200


# Reader — read-only

def test_reader_can_get(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))
    r = rbac_client.get("/clientes", headers=_auth("tok-reader"))
    assert r.status_code == 200
    assert r.json()["total"] == 2


def test_reader_cannot_upload(rbac_client):
    assert rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-reader")).status_code == 403


def test_reader_cannot_post(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))
    assert rbac_client.post("/clientes", json={"name": "X", "age": 1}, headers=_auth("tok-reader")).status_code == 403


def test_reader_cannot_delete(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))
    assert rbac_client.delete("/clientes/1", headers=_auth("tok-reader")).status_code == 403


# Editor — scoped to "clientes", no delete

def test_editor_can_read_and_write(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))
    assert rbac_client.get("/clientes", headers=_auth("tok-editor")).status_code == 200
    assert rbac_client.post("/clientes", json={"name": "Novo", "age": 20}, headers=_auth("tok-editor")).status_code == 200


def test_editor_cannot_delete(rbac_client):
    rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-admin"))
    assert rbac_client.delete("/clientes/1", headers=_auth("tok-editor")).status_code == 403


def test_editor_cannot_upload(rbac_client):
    assert rbac_client.post("/upload", json=_UPLOAD_PAYLOAD, headers=_auth("tok-editor")).status_code == 403


# No / invalid token

def test_no_token_rejected(rbac_client):
    assert rbac_client.get("/clientes").status_code == 403


def test_invalid_token_rejected(rbac_client):
    assert rbac_client.get("/clientes", headers=_auth("fake")).status_code == 403


# RBACPolicy unit tests

def test_wildcard_grants_all_resources():
    policy = RBACPolicy({"admin": {"*": {"read", "write", "delete"}}})
    user = RBACUser(name="u", roles=["admin"])
    assert policy.can_read(user, "anything")
    assert policy.can_write(user, "anything")
    assert policy.can_delete(user, "anything")


def test_role_limited_to_resource():
    policy = RBACPolicy({"editor": {"products": {"read", "write"}}})
    user = RBACUser(name="u", roles=["editor"])
    assert policy.can_read(user, "products")
    assert not policy.can_delete(user, "products")
    assert not policy.can_read(user, "orders")


def test_grant_adds_permission():
    policy = RBACPolicy()
    policy.grant("viewer", "*", {"read"})
    user = RBACUser(name="u", roles=["viewer"])
    assert policy.can_read(user, "anything")
    assert not policy.can_write(user, "anything")


def test_revoke_removes_permission():
    policy = RBACPolicy({"mod": {"posts": {"read", "write"}}})
    policy.revoke("mod", "posts")
    assert not policy.can_read(RBACUser(name="u", roles=["mod"]), "posts")


def test_multiple_roles_union():
    policy = RBACPolicy({
        "reader": {"*": {"read"}},
        "writer": {"orders": {"write"}},
    })
    user = RBACUser(name="u", roles=["reader", "writer"])
    assert policy.can_read(user, "orders")
    assert policy.can_write(user, "orders")
    assert not policy.can_delete(user, "orders")


def test_non_rbac_user_denied():
    policy = RBACPolicy({"admin": {"*": {"read", "write", "delete"}}})
    assert not policy.can_read({"anonymous": True}, "anything")
