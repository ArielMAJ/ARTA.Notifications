from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field

from src.config.palette import Palette

TemplateName = Literal[
    "confirm-email",
    "reset-password",
    "password-changed",
    "shared-with-you",
    "approval-requested",
]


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


class EmailRequest(BaseModel):
    # The errors are an answer to the project, but could end in a log with the link
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    template: TemplateName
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
    link: Annotated[str | None, Field(max_length=2000)] = None
    """Needed by the templates with a button. Only to the origins of the project"""
    expires_in_minutes: Annotated[int | None, Field(ge=1, le=60 * 24 * 30)] = None
    """When the link stops working, to say it in the email"""
    palette: Palette | None = None
    """Colors of only this email, over the ones of the project"""
    idempotency_key: Annotated[
        str, Field(min_length=8, max_length=100, pattern=r"^[\w.:-]+$")
    ]
    """The same key never sends twice, so a request can be repeated"""


class EmailResult(BaseModel):
    status: Literal["sent", "already_sent"]


class MailServerStatus(BaseModel):
    ready: bool
    problem: str | None = None
