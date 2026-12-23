from fastapi import APIRouter

from src.schemas.email_schema import EmailRequest, EmailResult, MailServerStatus
from src.services import mail_server
from src.services.email_service import EmailService
from src.utils.dependencies import CurrentProject

router = APIRouter()


@router.post("/emails", response_model=EmailResult)
async def send_email(project: CurrentProject, request: EmailRequest):
    """
    Sends one email, and answers when the mail server took it. Repeating it with the same
    `idempotency_key` doesn't send it again.
    """
    return EmailResult(status=await EmailService.send(project, request))


@router.get("/mail-server", response_model=MailServerStatus)
async def check_mail_server(_: CurrentProject):
    """Whether the mail server takes our user and password. Sends nothing."""
    problem = await mail_server.find_problem()
    return MailServerStatus(ready=problem is None, problem=problem)
