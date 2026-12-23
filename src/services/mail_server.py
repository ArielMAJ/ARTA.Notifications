"""Talks to the mail server. The only place that knows it is SMTP."""

from email.message import EmailMessage

import aiosmtplib
from loguru import logger

from src.config.env import Config


class NotTaken(Exception):
    """The email surely wasn't sent."""


class MaybeTaken(Exception):
    """The connection fell after the message was given, so nobody knows."""


def _connection() -> aiosmtplib.SMTP:
    mail = Config.MAIL
    if mail.SECURITY not in ("starttls", "tls", "none"):
        raise NotTaken("SMTP_SECURITY has to be starttls, tls or none")
    if not mail.HOST or not mail.FROM:
        raise NotTaken("SMTP_HOST or SMTP_FROM is missing")
    if mail.PASSWORD and mail.SECURITY == "none":
        raise NotTaken("SMTP_SECURITY=none would show the password to the network")
    return aiosmtplib.SMTP(
        hostname=mail.HOST,
        port=mail.PORT,
        username=mail.USER or None,
        password=mail.PASSWORD or None,
        use_tls=mail.SECURITY == "tls",
        start_tls=mail.SECURITY == "starttls",
        timeout=mail.TIMEOUT_SECONDS,
    )


async def _connect() -> aiosmtplib.SMTP:
    connection = _connection()
    try:
        await connection.connect()
    except (aiosmtplib.SMTPException, OSError, ValueError) as error:
        connection.close()
        # The answer of a server can repeat what we sent, so only its kind is kept
        raise NotTaken(f"Connecting failed: {_kind(error)}") from None
    return connection


async def send(message: EmailMessage) -> None:
    connection = await _connect()
    try:
        await connection.send_message(message)
    except aiosmtplib.SMTPServerDisconnected as error:
        raise MaybeTaken(_kind(error)) from None
    except (
        aiosmtplib.SMTPResponseException,
        aiosmtplib.SMTPRecipientsRefused,
    ) as error:
        raise NotTaken(f"The server refused it: {_kind(error)}") from None
    except (aiosmtplib.SMTPException, OSError) as error:
        raise MaybeTaken(_kind(error)) from None
    finally:
        await _leave(connection)


async def find_problem() -> str | None:
    try:
        await _leave(await _connect())
    except NotTaken as problem:
        logger.error(f"Mail server: {problem}")
        return str(problem)
    return None


async def _leave(connection: aiosmtplib.SMTP) -> None:
    try:
        await connection.quit()
    except (aiosmtplib.SMTPException, OSError):
        connection.close()


def _kind(error: Exception) -> str:
    if isinstance(error, aiosmtplib.SMTPRecipientsRefused):
        codes = {str(refused.code) for refused in error.recipients}
        return f"SMTPRecipientsRefused {' '.join(sorted(codes))}"
    code = getattr(error, "code", None)
    return f"{type(error).__name__}{f' {code}' if code else ''}"
