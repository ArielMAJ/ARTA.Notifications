import pytest

from src.utils import dependencies
from src.utils.rate_limits import RateLimit

pytestmark = pytest.mark.anyio


async def test_wrong_keys_are_counted(client, monkeypatch):
    monkeypatch.setattr(dependencies, "WRONG_KEYS", RateLimit(2))
    wrong = {"API-KEY": "wrong"}
    answers = [await client.post("/emails", headers=wrong) for _ in range(3)]
    assert [answer.status_code for answer in answers] == [401, 401, 429]
    # Who has the right key is not affected
    assert (await client.post("/emails", json={})).status_code == 422


async def test_each_project_has_a_limit(client, monkeypatch):
    monkeypatch.setattr(dependencies, "REQUESTS", RateLimit(2))
    answers = [await client.post("/emails", json={}) for _ in range(3)]
    assert [answer.status_code for answer in answers] == [422, 422, 429]
