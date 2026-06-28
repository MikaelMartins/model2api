import pytest
from starlette.testclient import TestClient

from autorestify import create_app
from autorestify.core.tenant import HeaderTenantResolver, SingleTenantResolver
from autorestify.storage.base import Database


@pytest.fixture
def mt_client():
    db = Database(database_url="sqlite:///:memory:")
    return TestClient(create_app(database=db, tenant_resolver=HeaderTenantResolver()))


def _h(tenant: str) -> dict:
    return {"X-Tenant-ID": tenant}


_PAYLOAD_A = {"collection": "products", "documents": [{"name": "Widget", "price": 9}]}
_PAYLOAD_B = {"collection": "products", "documents": [{"name": "Gadget", "price": 19}]}


def test_tenants_see_only_their_data(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    mt_client.post("/upload", json=_PAYLOAD_B, headers=_h("tenant-b"))

    r_a = mt_client.get("/products", headers=_h("tenant-a")).json()
    r_b = mt_client.get("/products", headers=_h("tenant-b")).json()

    assert r_a["total"] == 1 and r_a["data"][0]["name"] == "Widget"
    assert r_b["total"] == 1 and r_b["data"][0]["name"] == "Gadget"


def test_tenant_with_no_data_sees_empty(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    assert mt_client.get("/products", headers=_h("tenant-b")).json()["total"] == 0


def test_cross_tenant_get_returns_404(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    assert mt_client.get("/products/1", headers=_h("tenant-b")).status_code == 404


def test_cross_tenant_update_returns_404(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    assert mt_client.put("/products/1", json={"name": "Hacked"}, headers=_h("tenant-b")).status_code == 404
    assert mt_client.get("/products/1", headers=_h("tenant-a")).json()["name"] == "Widget"


def test_cross_tenant_delete_returns_404(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    assert mt_client.delete("/products/1", headers=_h("tenant-b")).status_code == 404
    assert mt_client.get("/products/1", headers=_h("tenant-a")).status_code == 200


def test_cannot_overwrite_tenant_id_via_put(mt_client):
    mt_client.post("/upload", json=_PAYLOAD_A, headers=_h("tenant-a"))
    mt_client.put("/products/1", json={"tenant_id": "tenant-b"}, headers=_h("tenant-a"))
    r = mt_client.get("/products/1", headers=_h("tenant-a"))
    assert r.status_code == 200
    assert r.json()["tenant_id"] == "tenant-a"


def test_no_header_uses_default_tenant():
    db = Database(database_url="sqlite:///:memory:")
    client = TestClient(create_app(database=db, tenant_resolver=HeaderTenantResolver()))
    client.post("/upload", json=_PAYLOAD_A)
    r = client.get("/products").json()
    assert r["total"] == 1
    assert r["data"][0]["tenant_id"] == "default"


def test_single_tenant_resolver_ignores_header():
    db = Database(database_url="sqlite:///:memory:")
    client = TestClient(create_app(database=db, tenant_resolver=SingleTenantResolver()))
    client.post("/upload", json=_PAYLOAD_A)
    assert client.get("/products", headers=_h("other")).json()["total"] == 1


def test_filtering_scoped_to_tenant(mt_client):
    mt_client.post("/upload", json={
        "collection": "orders",
        "documents": [{"status": "pending"}, {"status": "done"}, {"status": "pending"}],
    }, headers=_h("tenant-a"))
    mt_client.post("/upload", json={
        "collection": "orders",
        "documents": [{"status": "done"}],
    }, headers=_h("tenant-b"))

    assert mt_client.get("/orders?status=pending", headers=_h("tenant-a")).json()["total"] == 2
    assert mt_client.get("/orders?status=pending", headers=_h("tenant-b")).json()["total"] == 0
