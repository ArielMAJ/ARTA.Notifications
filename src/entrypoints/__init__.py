from fastapi.routing import APIRouter

from src.entrypoints import email

router = APIRouter()
router.include_router(email.router, tags=["Emails"])

__all__ = ["router"]
