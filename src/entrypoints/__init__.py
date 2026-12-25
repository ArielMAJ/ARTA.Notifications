from fastapi.routing import APIRouter

from src.entrypoints import alerts, email

router = APIRouter()
router.include_router(email.router, tags=["Emails"])
router.include_router(alerts.router, tags=["Alerts"])

__all__ = ["router"]
