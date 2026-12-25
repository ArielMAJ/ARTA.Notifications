import hashlib
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Literal

from fastapi import HTTPException
from fastapi_async_sqlalchemy import db
from loguru import logger
from sqlalchemy import func, select, text, update

from src.config.env import Config
from src.config.projects import Project
from src.database.models.email_model import EmailModel
from src.exceptions.http_exceptions import (
    BeingSentException,
    MaybeSentException,
    NotSentException,
    TooManyEmailsException,
)
from src.schemas.email_schema import EmailRequest
from src.services import mail_server, writer

OWNER = "_owner"
"""Instead of a project, whose id can't have this"""


class EmailService:
    """
    Each email is written down before it is sent, one at a time. So of many equal
    requests at once only the first one sends, and none can pass the limits.
    """

    @classmethod
    async def send(
        cls, project: Project, request: EmailRequest
    ) -> Literal["sent", "already_sent"]:
        message = writer.write(project, request)
        email_id = await cls._reserve(
            project.id, request.template, request.idempotency_key, request.to
        )
        if email_id is None:
            return "already_sent"
        await cls._deliver(email_id, message)
        logger.info(f"Email {email_id} sent: {project.id} {request.template}")
        return "sent"

    @classmethod
    async def send_to_owner(
        cls, message: EmailMessage, template: str, key: str
    ) -> bool:
        """
        What the platform tells who takes care of it. If it can't go now, it is asked for
        again later. True when it was sent, now or before.
        """
        try:
            email_id = await cls._reserve(OWNER, template, key, message["To"])
            if email_id is not None:
                await cls._deliver(email_id, message)
        except HTTPException as problem:
            logger.error(f"The {template} email waits: {problem.detail}")
            return False
        return True

    @classmethod
    async def _deliver(cls, email_id: int, message: EmailMessage) -> None:
        try:
            await mail_server.send(message)
        except mail_server.NotTaken as problem:
            await cls._finish(email_id, "failed")
            logger.error(f"Email {email_id} wasn't sent. {problem}")
            raise NotSentException() from None
        except mail_server.MaybeTaken as problem:
            await cls._finish(email_id, "unknown")
            logger.error(f"Email {email_id} may have been sent. {problem}")
            raise MaybeSentException() from None
        await cls._finish(email_id, "sent")

    @classmethod
    async def _reserve(
        cls, project: str, template: str, key: str, to: str
    ) -> int | None:
        """The id of the email to send now, or nothing if it was already sent."""
        # Ends with the transaction, which is short, as the sending comes later
        await db.session.execute(text("SELECT pg_advisory_xact_lock(5150004)"))
        email = await EmailModel.get(project=project, idempotency_key=key)
        if email and email.status == "sent":
            return None
        if email and email.status != "failed":
            # Also when an instance stopped in the middle. Twice is worse than never,
            # since who asked can ask for another one with a new key
            raise BeingSentException()

        recipient = cls._hash(to)
        await cls._require_room(recipient, project)
        now = datetime.utcnow()
        if email:
            await email.update(
                status="sending",
                created_at=now,
                recipient_hash=recipient,
                template=template,
            )
        else:
            email = await EmailModel.new(
                project=project,
                idempotency_key=key,
                template=template,
                recipient_hash=recipient,
                status="sending",
                created_at=now,
            )
        email_id = email.id
        await db.session.commit()
        return email_id

    @staticmethod
    async def _finish(email_id: int, status: str) -> None:
        await db.session.execute(
            update(EmailModel).where(EmailModel.id == email_id).values(status=status)
        )
        # Now, because an error would undo it
        await db.session.commit()

    @classmethod
    async def _require_room(cls, recipient: str, project: str) -> None:
        hour, day = timedelta(hours=1), timedelta(days=1)
        if project == OWNER:
            # Never the room of the ones that people wait for, such as a new password
            own = [EmailModel.project == OWNER]
            limits = (
                (hour, Config.MAX_PER_HOUR // 2, "to the owner", own),
                (day, Config.MAX_PER_DAY // 2, "to the owner", own),
            )
        else:
            same = [EmailModel.recipient_hash == recipient, EmailModel.project != OWNER]
            limits = (
                (hour, Config.MAX_PER_RECIPIENT_PER_HOUR, "to this address", same),
                (day, Config.MAX_PER_RECIPIENT_PER_DAY, "to this address", same),
            )
        for period, limit, whose, which in (
            *limits,
            (hour, Config.MAX_PER_HOUR, "this hour", []),
            (day, Config.MAX_PER_DAY, "today", []),
        ):
            result = await db.session.execute(
                select(func.count())
                .select_from(EmailModel)
                .where(
                    EmailModel.created_at > datetime.utcnow() - period,
                    EmailModel.status != "failed",
                    *which,
                )
            )
            if result.scalar_one() >= limit:
                logger.warning(f"Limit of {limit} emails {whose} reached")
                raise TooManyEmailsException(whose)

    @staticmethod
    def _hash(address: str) -> str:
        return hashlib.sha256(address.strip().lower().encode()).hexdigest()
