import pytest
from starlette.datastructures import Headers
from starlette.requests import Request

from autorestify.core.security import SecurityManager


class _Scope(dict):
    def __init__(self):
        super().__init__(type="http", headers=[])


@pytest.mark.asyncio
async def test_default_security_allows_access():
    security = SecurityManager()
    request = Request(_Scope())

    user = await security.authenticate(request)
    assert user is not None

    security.authorize_read(user, "resource")
    security.authorize_write(user, "resource")
    security.authorize_delete(user, "resource")
