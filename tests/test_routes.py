import pytest
from starlette.testclient import TestClient

from autorestify import create_app
from autorestify.storage.base import Database


@pytest.fixture
def client():
    db = Database(database_url="sqlite:///:memory:")
    return TestClient(create_app(database=db))


_UPLOAD_PAYLOAD = {
    "collection": "clientes",
    "documents": [
        {"name": "Ana", "age": 30},
        {"name": "Carlos", "age": 25},
        {"name": "Beatriz", "age": 30},
        {"name": "Diego", "age": 22},
        {"name": "Elisa", "age": 22},
    ],
}


def test_upload_and_crud(client: TestClient):
    payload = {
        "collection": "clientes",
        "documents": [
            {"name": "Ana", "age": 30},
            {"name": "Carlos", "age": 25},
        ],
    }

    response = client.post("/upload", json=payload)
    assert response.status_code == 200

    response = client.get("/clientes")
    assert response.status_code == 200
    body = response.json()
    assert "data" in body
    assert body["total"] == 2
    assert len(body["data"]) == 2

    response = client.post("/clientes", json={"name": "Joao", "age": 40})
    assert response.status_code == 200
    new_id = response.json()["id"]
    assert isinstance(new_id, int)

    response = client.get(f"/clientes/{new_id}")
    assert response.status_code == 200
    item = response.json()
    assert item["name"] == "Joao"
    assert item["age"] == 40

    response = client.put(f"/clientes/{new_id}", json={"age": 41})
    assert response.status_code == 200
    assert client.get(f"/clientes/{new_id}").json()["age"] == 41

    response = client.delete(f"/clientes/{new_id}")
    assert response.status_code == 200
    assert client.get(f"/clientes/{new_id}").status_code == 404


def test_pagination(client: TestClient):
    client.post("/upload", json=_UPLOAD_PAYLOAD)

    body = client.get("/clientes?page=1&page_size=2").json()
    assert body["total"] == 5
    assert body["pages"] == 3
    assert len(body["data"]) == 2

    body = client.get("/clientes?page=3&page_size=2").json()
    assert len(body["data"]) == 1


def test_ordering(client: TestClient):
    client.post("/upload", json=_UPLOAD_PAYLOAD)

    ages_asc = [r["age"] for r in client.get("/clientes?order_by=age&order=asc").json()["data"]]
    assert ages_asc == sorted(ages_asc)

    ages_desc = [r["age"] for r in client.get("/clientes?order_by=age&order=desc").json()["data"]]
    assert ages_desc == sorted(ages_desc, reverse=True)


def test_filtering(client: TestClient):
    client.post("/upload", json=_UPLOAD_PAYLOAD)

    body = client.get("/clientes?age=30").json()
    assert body["total"] == 2
    assert all(r["age"] == 30 for r in body["data"])

    body = client.get("/clientes?name=Ana").json()
    assert body["total"] == 1
    assert body["data"][0]["name"] == "Ana"

    assert client.get("/clientes?name=Ana&age=30").json()["total"] == 1


def test_filter_and_order_combined(client: TestClient):
    client.post("/upload", json=_UPLOAD_PAYLOAD)

    body = client.get("/clientes?age=22&order_by=name&order=asc").json()
    assert body["total"] == 2
    names = [r["name"] for r in body["data"]]
    assert names == sorted(names)
