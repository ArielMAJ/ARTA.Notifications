import re
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    model_validator,
)

from src.config.palette import Palette
from src.config.projects import NAME, SpokenApp
from src.languages import LanguageTag

TemplateName = Literal[
    "confirm-email",
    "reset-password",
    "password-changed",
    "login-code",
    "login-connected",
    "shared-with-you",
    "approval-requested",
    "trial-started",
]


IdempotencyKey = Annotated[
    str, Field(min_length=8, max_length=100, pattern=r"^[\w.:-]+$")
]
"""The same key never sends twice, so a request can be repeated"""

MAX_TITLE = 120
MAX_NAME = 80
"""Longer ones are a message, and not a name"""


def _plain_name(name: str) -> str | None:
    """
    People choose their names, and the email goes out in the name of the project. So a
    name that could pass for a link is left out.
    """
    name = " ".join(name.split())
    if len(name) > MAX_NAME:
        return None
    return None if not name or any(mark in name for mark in "/:@.<>") else name


def _plain_title(title: str | None) -> str | None:
    """
    Like a name, but people write versions in the titles of what they make. So a dot is
    fine before a number, and not before a letter, as in an address.
    """
    title = " ".join((title or "").split())
    if len(title) > MAX_TITLE or re.search(r"[/:@<>]|\.[^\W\d_]", title):
        return None
    return title or None


class Item(BaseModel):
    """What the email is about, such as something that was shared."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    kind: Annotated[
        dict[LanguageTag, Annotated[str, Field(min_length=1, max_length=40)]],
        Field(max_length=20),
        AfterValidator(
            lambda kinds: {
                tag: plain for tag in kinds if (plain := _plain_name(kinds[tag]))
            }
        ),
    ] = {}
    """By language, as it goes in the middle of a text: `{"en": "an algorithm"}`"""
    name: Annotated[str | None, Field(max_length=500), AfterValidator(_plain_title)] = (
        None
    )
    """The title that a person gave it"""


class Trial(BaseModel):
    """What someone agreed to pay when the trial of a plan ends. Amounts are in cents."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    plan: Annotated[str, Field(min_length=1, max_length=40, pattern=NAME)]
    account: Annotated[
        str | None,
        Field(max_length=255),
        AfterValidator(lambda n: n and _plain_name(n)),
    ] = None
    """Whose plan it is, such as a company"""
    ends_on: date
    """The day of the first payment"""
    first_amount: Annotated[int, Field(ge=0, le=100_000_000)]
    """Of that payment, with its discount"""
    amount: Annotated[int, Field(ge=0, le=100_000_000)]
    """Of the next ones"""
    currency: Annotated[str, Field(pattern=r"^[A-Z]{3}$")] = "BRL"
    months: Annotated[int, Field(ge=1, le=12)]
    """From one payment to the next"""
    card: Annotated[str | None, Field(pattern=r"^[0-9]{4}$")] = None
    """Its last four digits"""


class EmailRequest(BaseModel):
    # The errors are an answer to the project, but could end in a log with the link
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    template: TemplateName
    app: SpokenApp | None = None
    """Whose email it is, when it isn't of the project itself"""
    to: Annotated[EmailStr, Field(max_length=254)]
    name: Annotated[
        str | None,
        Field(max_length=255),
        AfterValidator(lambda n: n and _plain_name(n)),
    ] = None
    """Of the person"""
    from_name: Annotated[
        str | None,
        Field(max_length=255),
        AfterValidator(lambda n: n and _plain_name(n)),
    ] = None
    """Of who did what the email is about"""
    item: Item | None = None
    """What was shared, waits for approval, or was connected"""
    code: Annotated[str | None, Field(pattern=r"^[0-9]{4,10}$")] = None
    """To write in the page that asked for it. Only in `login-code`, never in the subject"""
    trial: Trial | None = None
    """Only in `trial-started`"""
    link: Annotated[str | None, Field(max_length=2000)] = None
    """Needed by the templates with a button. Only to the origins of the project"""
    expires_in_minutes: Annotated[int | None, Field(ge=1, le=60 * 24 * 30)] = None
    """When the link or the code stops working, to say it in the email"""
    language: LanguageTag | None = None
    """Of the person who gets it. Without it, or without that one, the project's"""
    palette: Palette | None = None
    """Colors of only this email, over the ones of the project"""
    idempotency_key: IdempotencyKey

    @model_validator(mode="after")
    def _only_one_template_has_a_code(self) -> "EmailRequest":
        if (self.template == "login-code") != (self.code is not None):
            raise ValueError("A code goes in `login-code`, which needs one")
        return self

    @model_validator(mode="after")
    def _only_one_template_has_a_trial(self) -> "EmailRequest":
        if (self.template == "trial-started") != (self.trial is not None):
            raise ValueError("A trial goes in `trial-started`, which needs one")
        return self


def _one_line(text: str) -> str:
    """People choose some of it. Control characters could change how it is read."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _line(longest: int) -> type[str]:
    return Annotated[str, Field(max_length=longest), AfterValidator(_one_line)]


class ReportPart(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    title: _line(300)
    rows: Annotated[list[tuple[_line(200), _line(1000)]], Field(max_length=30)] = []
    """Each one is a name and its value"""


class ReportRequest(BaseModel):
    """
    What a service tells who takes care of it. The project writes all of it, so it only
    goes to the addresses in the settings.
    """

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    to: Annotated[EmailStr | None, Field(max_length=254)] = None
    """Without it, `REPORTS_TO` of the settings"""
    sender: Annotated[str, Field(min_length=1, max_length=60, pattern=NAME)] | None = (
        None
    )
    """The name it comes from. Without it, the one of the project"""
    subject: Annotated[_line(200), Field(min_length=1)]
    title: Annotated[_line(200), Field(min_length=1)]
    text: _line(1000)
    parts: Annotated[list[ReportPart], Field(max_length=100)] = []
    link: Annotated[str | None, Field(max_length=2000)] = None
    button: _line(60) = ""
    ending: _line(300) = ""
    language: LanguageTag | None = None
    idempotency_key: IdempotencyKey

    @model_validator(mode="after")
    def _button_has_a_name(self) -> "ReportRequest":
        if self.link and not self.button:
            raise ValueError("A link needs the text of its button")
        return self


class EmailResult(BaseModel):
    status: Literal["sent", "already_sent"]


class MailServerStatus(BaseModel):
    ready: bool
    problem: str | None = None
