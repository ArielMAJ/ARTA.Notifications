import json
from datetime import datetime, timedelta

import httpx
import pytest

from src.config.env import Config
from src.services.alerts import vercel

pytestmark = pytest.mark.anyio
BEGIN = datetime(2026, 12, 25, 10)
END = BEGIN + timedelta(minutes=15)


@pytest.fixture
def answers(monkeypatch):
    monkeypatch.setattr(Config, "VERCEL_TOKEN", "token")
    monkeypatch.setattr(Config, "VERCEL_TEAM_ID", "team_1")
    asked, next_ones = [], []

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        one = next_ones.pop(0)
        if isinstance(one, Exception):
            raise one
        return one

    real = httpx.AsyncClient
    monkeypatch.setattr(
        vercel.httpx,
        "AsyncClient",
        lambda **more: real(transport=httpx.MockTransport(answer), **more),
    )
    return asked, next_ones


def body(rows):
    names = [{"id": "prj_1", "name": "api"}]
    return httpx.Response(200, json={"summary": rows, "meta": {"projects": names}})


async def test_reads_each_project(answers):
    asked, next_ones = answers
    rows = [
        {"dimensions": {"projectId": "prj_1"}, "values": {"requests": 9, "errors": 2}},
        {"dimensions": {"projectId": "x"}, "values": {"requests": 1, "errors": None}},
    ]
    next_ones.append(body(rows))
    assert await vercel.use_of_each(BEGIN, END) == [
        vercel.Use("api", 9, 2),
        vercel.Use("x", 1, 0),
    ]
    sent = json.loads(asked[0].content)
    assert sent["timeRange"] == {
        "start": "2026-12-25T10:00:00Z",
        "end": "2026-12-25T10:15:00Z",
    }
    assert asked[0].headers["Authorization"] == "Bearer token"


async def test_says_where_it_failed(answers):
    of = {"projectId": "prj_1", "requestPath": "/runs", "httpStatus": 500}
    answers[1].append(body([{"dimensions": of, "values": {"errors": 4}}]))
    found = await vercel.where_it_failed(BEGIN, END)
    assert found == {"api": [("/runs (500)", 4)]}


@pytest.mark.parametrize(
    ("answer", "why"),
    [
        (httpx.Response(403), "refused"),
        (httpx.Response(500), "no_answer"),
        (httpx.ConnectError("no"), "no_answer"),
    ],
)
async def test_problems(answers, answer, why):
    answers[1].extend([answer, answer])
    with pytest.raises(vercel.CantRead, match=why):
        await vercel.use_of_each(BEGIN, END)
    assert await vercel.where_it_failed(BEGIN, END) == {}


async def test_without_a_token(monkeypatch):
    monkeypatch.setattr(Config, "VERCEL_TOKEN", "")
    with pytest.raises(vercel.CantRead, match="no_token"):
        await vercel.use_of_each(BEGIN, END)
