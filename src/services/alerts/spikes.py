"""Compares the last 15 minutes of each project with its usual."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi_async_sqlalchemy import db
from sqlalchemy import delete, func, select

from src.database.models.alert_model import CheckModel, SpikeModel, TrafficModel
from src.schemas.alert_schema import SpikeRules
from src.services.alerts import rules, vercel, writer
from src.services.email_service import EmailService

WINDOW = timedelta(minutes=15)
LATE = timedelta(minutes=2)
"""Vercel takes a while to count a request"""
USUAL = timedelta(days=7)
ENOUGH = 96
"""Checks to know what is usual, which is one day"""


@dataclass(frozen=True)
class Spike:
    kind: str
    """traffic or errors"""
    project: str
    requests: int
    errors: int
    usual: float | None
    """Requests in 15 minutes. Nothing while it isn't known"""
    places: tuple[tuple[str, int], ...] = ()


def last_window(now: datetime) -> datetime:
    """When the last 15 minutes that are complete began."""
    end = now - LATE
    end -= timedelta(
        minutes=end.minute % 15, seconds=end.second, microseconds=end.microsecond
    )
    return end - WINDOW


def find(
    uses: list[vercel.Use], usual: dict[str, float] | None, chosen: SpikeRules
) -> list[Spike]:
    found = []
    for use in uses:
        normal = usual.get(use.project, 0.0) if usual is not None else None
        about = (use.project, use.requests, use.errors, normal)
        if (
            chosen.traffic
            and normal is not None
            and use.requests >= chosen.traffic_minimum
            and use.requests >= chosen.traffic_times * normal
        ):
            found.append(Spike("traffic", *about))
        if (
            chosen.errors
            and use.errors >= chosen.errors_minimum
            and use.errors * 100 >= chosen.errors_percent * use.requests
        ):
            found.append(Spike("errors", *about))
    return found


async def _usual(began: datetime) -> dict[str, float] | None:
    """The average of each project. A check without it counts as zero."""
    since = began - USUAL
    checks = await db.session.scalar(
        select(func.count())
        .select_from(CheckModel)
        .where(
            CheckModel.began_at >= since,
            CheckModel.began_at < began,
            CheckModel.problem.is_(None),
        )
    )
    if checks < ENOUGH:
        return None
    rows = await db.session.execute(
        select(TrafficModel.project, func.sum(TrafficModel.requests))
        .where(TrafficModel.began_at >= since, TrafficModel.began_at < began)
        .group_by(TrafficModel.project)
    )
    return {project: total / checks for project, total in rows.tuples()}


async def _new_ones(found: list[Spike], chosen: SpikeRules) -> list[Spike]:
    since = rules.utc_now() - timedelta(hours=chosen.quiet_hours)
    told = await db.session.execute(
        select(SpikeModel.project, SpikeModel.kind).where(SpikeModel.created_at > since)
    )
    known = set(told.tuples())
    return [one for one in found if (one.project, one.kind) not in known]


async def check(now: datetime | None = None) -> list[Spike]:
    """Reads, remembers, and tells what is new."""
    chosen = (await rules.current()).spikes
    if not (chosen.traffic or chosen.errors):
        return []
    began = last_window(now or rules.utc_now())
    await rules.one_at_a_time()
    known = await CheckModel.get(began_at=began)
    if known and not known.problem:
        return []
    try:
        uses = await vercel.use_of_each(began, began + WINDOW)
        problem = None
    except vercel.CantRead as reason:
        uses, problem = [], str(reason)
    if known:
        await known.update(problem=problem)
    else:
        await CheckModel.new(began_at=began, problem=problem)
    for use in uses:
        await TrafficModel.new(
            project=use.project,
            began_at=began,
            requests=use.requests,
            errors=use.errors,
        )
    for model in (CheckModel, TrafficModel):
        await db.session.execute(delete(model).where(model.began_at < began - USUAL))
    found = await _new_ones(find(uses, await _usual(began), chosen), chosen)
    await db.session.commit()
    if not found:
        return []
    if any(one.kind == "errors" for one in found):
        places = await vercel.where_it_failed(began, began + WINDOW)
        found = [
            Spike(
                one.kind,
                one.project,
                one.requests,
                one.errors,
                one.usual,
                tuple(places.get(one.project, ())) if one.kind == "errors" else (),
            )
            for one in found
        ]
    message = writer.about_spikes(found, began)
    if await EmailService.send_to_owner(
        message, "spikes", f"spikes:{began:%Y%m%d%H%M}"
    ):
        for one in found:
            await SpikeModel.new(project=one.project, kind=one.kind)
        await db.session.commit()
    return found
