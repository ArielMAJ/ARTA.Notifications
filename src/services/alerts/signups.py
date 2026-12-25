"""
Each new account is written down when it arrives, and told by the next check. So who signs
up never waits for an email to go out, and an email that fails is only told later.
"""

from fastapi_async_sqlalchemy import db
from sqlalchemy import func, select, update

from src.database.models.alert_model import SignupModel
from src.schemas.alert_schema import SignupIn, SignupRules
from src.services.alerts import rules, writer
from src.services.email_service import EmailService

MOST_EMAILS = 20
"""In one check. The others go in the next one"""


async def add(new: SignupIn) -> bool:
    """If it is going to be told."""
    await rules.one_at_a_time()
    chosen = (await rules.current()).signups
    if not chosen.enabled:
        return False
    details = {
        **new.model_dump(exclude={"account"}),
        "at": rules.utc_now().isoformat(timespec="seconds"),
    }
    known = await SignupModel.get(app=new.app, account=new.account)
    if known:
        if known.details is None:
            return False
        await known.update(details={**details, "at": known.details["at"]})
        return True
    last = await db.session.scalar(select(func.max(SignupModel.number))) or 0
    if last >= chosen.stop_at:
        return False
    await SignupModel.new(
        app=new.app, account=new.account, number=last + 1, details=details
    )
    return True


def split(numbers: list[int], chosen: SignupRules) -> list[list[int]]:
    """The emails that are due, each with its accounts. What is left waits."""
    emails: list[list[int]] = []
    waiting: list[int] = []
    for number in numbers:
        waiting.append(number)
        if len(waiting) >= chosen.size_at(number) or number >= chosen.stop_at:
            emails.append(waiting)
            waiting = []
    return emails


async def tell() -> int:
    """How many emails went out."""
    chosen = (await rules.current()).signups
    if not chosen.enabled:
        return 0
    waiting = {
        one.number: one.details
        for one in await db.session.scalars(
            select(SignupModel)
            .where(SignupModel.details.is_not(None))
            .order_by(SignupModel.number)
        )
    }
    sent = 0
    for numbers in split(list(waiting), chosen)[:MOST_EMAILS]:
        message = writer.about_signups([(n, waiting[n]) for n in numbers], chosen)
        # The same accounts are never told twice, also if this stops in the middle
        key = f"signups:{numbers[0]}-{numbers[-1]}"
        if not await EmailService.send_to_owner(message, "signups", key):
            break
        await db.session.execute(
            update(SignupModel)
            .where(SignupModel.number.in_(numbers))
            .values(details=None)
        )
        await db.session.commit()
        sent += 1
    return sent
