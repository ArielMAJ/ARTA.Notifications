"""
Reads how much each project was used. Vercel only shows the last 30 minutes to who doesn't
pay for more, so the history is kept here.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
from loguru import logger

from src.config.env import Config

METRIC = "vercel.function_invocation.count"
FAILED = "httpStatus >= 500 and httpStatus < 600"
URL = "https://api.vercel.com/v1/observability/metrics"


class CantRead(Exception):
    """Its text is a name, which the backoffice explains."""


@dataclass(frozen=True)
class Use:
    project: str
    requests: int
    errors: int


async def _ask(begin: datetime, end: datetime, **more: Any) -> dict[str, Any]:
    if not (Config.VERCEL_TOKEN and Config.VERCEL_TEAM_ID):
        raise CantRead("no_token")
    body = {
        "scope": {"ownerId": Config.VERCEL_TEAM_ID},
        "timeRange": {
            "start": f"{begin:%Y-%m-%dT%H:%M:%SZ}",
            "end": f"{end:%Y-%m-%dT%H:%M:%SZ}",
        },
        "filter": 'environment:"production"',
        **more,
    }
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                URL,
                params={"teamId": Config.VERCEL_TEAM_ID},
                json=body,
                headers={"Authorization": f"Bearer {Config.VERCEL_TOKEN}"},
            )
    except httpx.HTTPError as error:
        logger.error(f"Vercel didn't answer: {type(error).__name__}")
        raise CantRead("no_answer") from None
    if response.status_code in (401, 403):
        raise CantRead("refused")
    if not response.is_success:
        logger.error(f"Vercel answered {response.status_code}")
        raise CantRead("no_answer")
    return response.json()


def _names(answer: dict[str, Any]) -> dict[str, str]:
    return {one["id"]: one["name"] for one in answer["meta"].get("projects", [])}


async def use_of_each(begin: datetime, end: datetime) -> list[Use]:
    answer = await _ask(
        begin,
        end,
        metrics={
            "requests": {"metric": METRIC, "aggregation": "count"},
            "errors": {"metric": METRIC, "aggregation": "count", "filter": FAILED},
        },
        groupBy=["projectId"],
        rowLimit=500,
    )
    names = _names(answer)
    found = []
    for row in answer["summary"]:
        id = row["dimensions"]["projectId"]
        values = row["values"]
        found.append(
            Use(
                names.get(id, id)[:100],
                int(values["requests"] or 0),
                int(values["errors"] or 0),
            )
        )
    return found


async def where_it_failed(
    begin: datetime, end: datetime
) -> dict[str, list[tuple[str, int]]]:
    """The addresses with the most errors in each project. Without it, the email goes."""
    try:
        answer = await _ask(
            begin,
            end,
            metrics={
                "errors": {"metric": METRIC, "aggregation": "count", "filter": FAILED}
            },
            groupBy=["projectId", "requestPath", "httpStatus"],
            orderBy=[{"metric": "errors", "direction": "desc"}],
            rowLimit=100,
        )
    except CantRead:
        return {}
    names, found = _names(answer), {}
    for row in answer["summary"]:
        count = int(row["values"]["errors"] or 0)
        if count:
            of = row["dimensions"]
            place = f"{str(of['requestPath'])[:120]} ({of['httpStatus']})"
            name = names.get(of["projectId"], of["projectId"])
            found.setdefault(name, []).append((place, count))
    return {name: places[:5] for name, places in found.items()}
