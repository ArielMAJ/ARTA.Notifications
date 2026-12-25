from fastapi import APIRouter, Depends
from loguru import logger

from src.config.env import Config
from src.schemas.alert_schema import AlertRulesIn, AlertsOut, SignupIn, SignupOut
from src.services.alerts import rules, signups, spikes
from src.utils.dependencies import CurrentProject, admin_dependency, cron_dependency

router = APIRouter()


@router.post("/signups", response_model=SignupOut)
async def add_signup(_: CurrentProject, new: SignupIn) -> SignupOut:
    """Someone created an account. The next check tells it, or puts it in a batch."""
    is_waiting = bool(Config.ALERTS_TO) and await signups.add(new)
    return SignupOut(status="waiting" if is_waiting else "ignored")


@router.get("/alerts", dependencies=[Depends(admin_dependency)])
async def get_alerts() -> AlertsOut:
    return await rules.show()


@router.put("/alerts", dependencies=[Depends(admin_dependency)])
async def change_alerts(new: AlertRulesIn) -> AlertsOut:
    """Applies to the next check."""
    await rules.change(new)
    return await rules.show()


@router.get("/alerts/check", dependencies=[Depends(cron_dependency)])
async def check() -> dict[str, int]:
    """Vercel asks for it every 15 minutes. It only knows how to do it with a GET."""
    if not Config.ALERTS_TO:
        logger.warning("ALERTS_TO is missing, so nobody is told anything")
        return {"signups": 0, "spikes": 0}
    # First, as reading the traffic depends on someone else
    told = await signups.tell()
    return {"signups": told, "spikes": len(await spikes.check())}
