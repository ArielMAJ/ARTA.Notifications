"""Writes the emails: what each template says, and how it looks."""

from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from src.config.env import Config
from src.config.projects import Project
from src.exceptions.http_exceptions import (
    LinkNotAllowedException,
    UnreadableColorsException,
)
from src.schemas.email_schema import EmailRequest


@dataclass(frozen=True)
class Template:
    """`{project}` becomes its name, and `{someone}` the name of who did it."""

    subject: str
    title: str
    text: str
    ending: str
    button: str
    needs_link: bool = True


TEMPLATES = {
    "confirm-email": Template(
        subject="Confirm your email for {project}",
        title="Confirm your email",
        text="Someone created an account in {project} with this address. If it was you, "
        "confirm it to use everything.",
        button="Confirm email",
        ending="If it wasn't you, ignore this email.",
    ),
    "reset-password": Template(
        subject="Choose a new password for {project}",
        title="Choose a new password",
        text="Someone asked to change the password of your account in {project}.",
        button="Choose a new password",
        ending="If it wasn't you, ignore this email. Your password stays the same.",
    ),
    "password-changed": Template(
        subject="Your password for {project} was changed",
        title="Your password was changed",
        text="The password of your account in {project} was just changed, and every "
        "device was logged out.",
        button="It wasn't me",
        ending="If it was you, there is nothing to do.",
        needs_link=False,
    ),
    "shared-with-you": Template(
        subject="Something was shared with you in {project}",
        title="Something was shared with you",
        text="{someone} shared something with you in {project}. It opens with an "
        "account that has this email.",
        button="Open it",
        ending="If you don't know who this is, ignore this email.",
    ),
    "approval-requested": Template(
        subject="Something is waiting for your approval in {project}",
        title="Something is waiting for you",
        text="{someone} asked to show something to everyone in {project}. Read it, and "
        "say if it can be public.",
        button="See the request",
        ending="You get this because you take care of {project}.",
    ),
}

FOLDER = Path(__file__).parent.parent / "templates"
_html = Environment(
    loader=FileSystemLoader(FOLDER), autoescape=True, undefined=StrictUndefined
)
_text = Environment(
    loader=FileSystemLoader(FOLDER),
    # Plain text, where nothing is HTML. The HTML version escapes everything
    # nosemgrep: python.jinja2.security.audit.autoescape-disabled-false.incorrect-autoescape-disabled
    autoescape=False,
    undefined=StrictUndefined,
    trim_blocks=True,
)


def write(project: Project, request: EmailRequest) -> EmailMessage:
    template = TEMPLATES[request.template]
    if request.link or template.needs_link:
        require_allowed(project, request.link)
    names = {"project": project.name, "someone": request.from_name or "Someone"}
    values = {
        "project": project.name,
        **_colors(project, request),
        "name": request.name,
        "title": template.title,
        "text": template.text.format(**names),
        "button": template.button,
        "ending": template.ending.format(**names),
        "link": request.link,
        "expires": _duration(request.expires_in_minutes),
    }

    sender = Config.MAIL.FROM
    message = EmailMessage()
    message["Subject"] = template.subject.format(project=project.name)
    message["From"] = Address(display_name=project.name, addr_spec=sender)
    message["To"] = request.to
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2])
    # So that nobody's "out of office" answers it
    message["Auto-Submitted"] = "auto-generated"
    if project.reply_to:
        message["Reply-To"] = project.reply_to
    message.set_content(_text.get_template("email.txt").render(values))
    message.add_alternative(
        _html.get_template("email.html").render(values), subtype="html"
    )
    return message


def _colors(project: Project, request: EmailRequest) -> dict[str, dict[str, str]]:
    try:
        return project.colors(request.palette)
    except ValueError as problem:
        raise UnreadableColorsException(str(problem)) from None


def require_allowed(project: Project, link: str | None) -> None:
    """
    The link has to begin exactly like one of the origins. Comparing what a parser
    understood isn't enough, as browsers understand some strange links in another way.
    """
    if not link or not link.isascii() or not link.isprintable():
        raise LinkNotAllowedException()
    if any(mark in link for mark in " \\\"'<>`"):
        raise LinkNotAllowedException()
    parts = urlsplit(link)
    origin = f"{parts.scheme}://{parts.netloc}"
    if origin not in project.origins or not link.startswith(f"{origin}/"):
        raise LinkNotAllowedException()


def _duration(minutes: int | None) -> str | None:
    if minutes is None:
        return None
    amount, unit = (minutes, "minute") if minutes % 60 else (minutes // 60, "hour")
    return f"{amount} {unit}{'' if amount == 1 else 's'}"
