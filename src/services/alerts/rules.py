from datetime import UTC, datetime

from fastapi_async_sqlalchemy import db
from sqlalchemy import func, select, text, update

from src.config.env import Config
from src.database.models.alert_model import (
    AlertSettingsModel,
    CheckModel,
    SignupModel,
)
from src.schemas.alert_schema import AlertRules, AlertRulesIn, AlertsOut


async def one_at_a_time() -> None:
    """Until the end of the transaction, also with other instances."""
    await db.session.execute(text("SELECT pg_advisory_xact_lock(5150005)"))


async def current() -> AlertRules:
    found = await db.session.scalar(
        select(AlertSettingsModel).order_by(AlertSettingsModel.id.desc()).limit(1)
    )
    return AlertRules.model_validate(found.settings) if found else AlertRules()


async def change(new: AlertRulesIn) -> None:
    await one_at_a_time()
    settings = new.model_dump(exclude={"changed_by"})
    await AlertSettingsModel.new(settings=settings, changed_by=new.changed_by)
    if not new.signups.enabled:
        # Nobody is going to be told, so there is no reason to keep it
        await db.session.execute(update(SignupModel).values(details=None))


async def show() -> AlertsOut:
    rules = await current()
    so_far, waiting = (
        await db.session.execute(
            select(func.count(), func.count(SignupModel.details)).select_from(
                SignupModel
            )
        )
    ).one()
    last = await db.session.scalar(
        select(CheckModel).order_by(CheckModel.began_at.desc()).limit(1)
    )
    problem = last.problem if last else None
    if not (Config.VERCEL_TOKEN and Config.VERCEL_TEAM_ID):
        problem = "no_token"
    return AlertsOut(
        **rules.model_dump(),
        to=Config.ALERTS_TO,
        signups_so_far=so_far,
        signups_waiting=waiting,
        checked_at=last.created_at.replace(tzinfo=UTC) if last else None,
        problem=problem,
    )


def utc_now() -> datetime:
    """As the database keeps it, without the zone."""
    return datetime.now(UTC).replace(tzinfo=None)
