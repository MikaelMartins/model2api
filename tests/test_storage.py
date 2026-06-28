import pytest

from autorestify.storage.base import Database
from autorestify.storage.repository import Repository


@pytest.mark.asyncio
async def test_crud_operations(tmp_path):
    db = Database(database_url=f"sqlite:///{tmp_path}/test.db")
    repo = Repository(db)

    schema = {"name": "string", "age": "integer"}
    await repo.create_tables_from_schema("users", schema)

    user_id = await repo.insert("users", {"name": "Ana", "age": 30})
    assert user_id == 1

    user = await repo.get("users", user_id)
    assert user["name"] == "Ana"
    assert user["age"] == 30

    assert await repo.update("users", user_id, {"age": 31})
    assert (await repo.get("users", user_id))["age"] == 31

    result = await repo.list("users")
    assert result["total"] == 1
    assert len(result["data"]) == 1

    assert await repo.delete("users", user_id)
    assert await repo.get("users", user_id) is None
