"""Writes the emails: what each template says, and how it looks."""

from datetime import date
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from src.config.env import Config
from src.config.projects import Project
from src.exceptions.http_exceptions import (
    AppNotAllowedException,
    LinkNotAllowedException,
    ReportNotAllowedException,
    UnreadableColorsException,
)
from src.languages import LANGUAGES, closest
from src.schemas.email_schema import (
    EmailRequest,
    Item,
    ReportPart,
    ReportRequest,
    Trial,
)

NO_LINK_NEEDED = {"password-changed", "login-code", "login-connected"}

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


def _who_speaks(project: Project, request: EmailRequest) -> Project:
    if not request.app or request.app.url in project.origins:
        return project  # Its own app, which has its name and look in the settings
    parts, domain = urlsplit(request.app.url), Config.APPS_DOMAIN
    # The exact host, so nothing like a user or a port passes for the domain
    is_ours = parts.scheme == "https" and parts.netloc.endswith(f".{domain}")
    is_ours = is_ours and parts.netloc.replace(".", "").replace("-", "").isalnum()
    if not (domain and is_ours and project.id in Config.SPEAK_FOR_APPS):
        raise AppNotAllowedException()
    return project.speaking_for(request.app)


def write(project: Project, request: EmailRequest) -> EmailMessage:
    project = _who_speaks(project, request)
    if request.link or request.template not in NO_LINK_NEEDED:
        require_allowed(project, request.link)
    language = closest(request.language, project.language)
    words = LANGUAGES[language]
    names = {
        "project": project.name,
        "someone": request.from_name or words["someone"],
        "what": _what(request.item, language) or words["something"],
    }
    if request.trial:
        names["plan"] = request.trial.plan
        names["day"] = _day(request.trial.ends_on, words)
    template = {
        part: text.format(**names)
        for part, text in words["templates"][request.template].items()
    }
    values = {
        "project": project.name,
        **_colors(project, request),
        **template,
        "language": language,
        "hello": request.name and words["hello"].format(name=request.name),
        "item": request.item and request.item.name,
        "code": request.code,
        "details": _details(request.trial, words),
        "link": request.link,
        "expires": _expires(request, words),
        "fallback": words["fallback"],
    }

    return compose(
        to=request.to,
        sender=project.name,
        # What it is about goes last, as phones only show the beginning
        subject=": ".join(filter(None, (template["subject"], values["item"]))),
        values=values,
        reply_to=project.reply_to,
    )


def _who_gets(project: Project, request: ReportRequest) -> str:
    """Only addresses of the settings, never another one that a project says."""
    to = request.to or Config.REPORTS_TO
    if not to or (request.to and not project.can_report_to(to)):
        raise ReportNotAllowedException()
    return to


def write_report(project: Project, request: ReportRequest) -> EmailMessage:
    to = _who_gets(project, request)
    if request.link:
        require_allowed(project, request.link)
    language = closest(request.language, project.language)
    sender = request.sender or project.name
    values = {
        "project": sender,
        **project.colors(),
        "language": language,
        "title": request.title,
        "text": request.text,
        "hello": None,
        "item": None,
        "code": None,
        "details": request.parts,
        "link": request.link,
        "button": request.button,
        "ending": request.ending,
        "expires": None,
        "fallback": LANGUAGES[language]["fallback"],
    }
    return compose(
        to=to,
        sender=sender,
        subject=request.subject,
        values=values,
        reply_to=project.reply_to,
    )


def compose(
    *,
    to: str,
    sender: str,
    subject: str,
    values: dict[str, Any],
    reply_to: str | None = None,
) -> EmailMessage:
    address = Config.MAIL.FROM
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = Address(display_name=sender, addr_spec=address)
    message["To"] = to
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain=address.rpartition("@")[2])
    # So that nobody's "out of office" answers it
    message["Auto-Submitted"] = "auto-generated"
    if reply_to:
        message["Reply-To"] = reply_to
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


def _day(day: date, words: dict[str, Any]) -> str:
    return words["day"].format(
        day=f"{day:%d}",
        number=day.day,
        month=f"{day:%m}",
        name=f"{day:%B}",
        year=day.year,
    )


def _money(cents: int, currency: str, words: dict[str, Any]) -> str:
    whole, rest = divmod(cents, 100)
    amount = f"{whole:,}".replace(",", words["thousands"])
    symbol = "R$" if currency == "BRL" else currency
    return f"{symbol} {amount}{words['decimals']}{rest:02}"


def _details(trial: Trial | None, words: dict[str, Any]) -> list[ReportPart]:
    """What was agreed, all of it, as the companies of the cards ask."""
    if not trial:
        return []
    says = words["trial"]
    every = says["every_month" if trial.months == 1 else "every_months"]
    first = _money(trial.first_amount, trial.currency, words)
    then = _money(trial.amount, trial.currency, words)
    day = _day(trial.ends_on, words)
    rows = [
        (says["plan"], trial.plan),
        (says["account"], trial.account),
        (says["ends"], day),
        (says["first"], says["first_value"].format(amount=first, day=day)),
        (says["then"], every.format(amount=then, months=trial.months)),
        (says["card"], trial.card and says["card_value"].format(digits=trial.card)),
    ]
    return [ReportPart(title=says["title"], rows=[row for row in rows if row[1]])]


def _what(item: Item | None, language: str) -> str | None:
    """In the language of the email, or nothing when the project didn't send that one."""
    kinds = item.kind if item else {}
    return kinds.get(closest(language, among=kinds))


def _expires(request: EmailRequest, words: dict[str, Any]) -> str | None:
    """Of the link or of the code. Without any of them there is nothing to say."""
    minutes = request.expires_in_minutes
    if minutes is None or not (request.link or request.code):
        return None
    amount, unit = (minutes, "minute") if minutes % 60 else (minutes // 60, "hour")
    time = words[unit if amount == 1 else f"{unit}s"].format(amount=amount)
    return words["code_expires" if request.code else "expires"].format(time=time)
