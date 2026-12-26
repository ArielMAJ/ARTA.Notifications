"""The projects that can send emails, each one with its key, name and look."""

import secrets
from hashlib import sha256
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from src.config.palette import DEFAULT_ACCENT, Color, Palette, mix
from src.languages import DEFAULT, LanguageTag


NAME = r"^[^\r\n<>\"]+$"


def _origin(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("An origin is like https://example.com")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("An origin has nothing after the domain")
    return f"{parts.scheme}://{parts.netloc}".lower()


def _hash(key: str) -> str:
    """Enough for keys that are long and random."""
    return sha256(key.encode()).hexdigest()


class Project(BaseModel):
    # So that a wrong key isn't shown in the error
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")]
    """Separates what each project sent. Changing it begins again from zero."""
    api_key: Annotated[str, Field(min_length=32)] | None = None
    api_key_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    """In the place of the key. With it, nothing of the project is a secret"""
    name: Annotated[str, Field(min_length=1, max_length=60, pattern=NAME)]
    """As people see it, in the sender and in the text"""
    color: Color = DEFAULT_ACCENT
    """The accent, for who doesn't need to choose the other colors"""
    palette: Palette | None = None
    """Every color of the emails. A request can change them for one email"""
    language: LanguageTag = DEFAULT
    """For when a request doesn't say the one of the person"""
    origins: Annotated[
        list[Annotated[str, AfterValidator(_origin)]], Field(min_length=1)
    ]
    """Links of the emails can only go to these sites"""
    reply_to: EmailStr | None = None
    reports_to: Annotated[list[EmailStr], Field(max_length=10)] = []
    """Who gets reports, which have any text. Only for the ones who take care of it"""

    @model_validator(mode="after")
    def _has_one_key(self) -> "Project":
        if (self.api_key is None) == (self.api_key_sha256 is None):
            raise ValueError("A project has api_key or api_key_sha256")
        return self

    @property
    def key_hash(self) -> str:
        if self.api_key is None:
            return self.api_key_sha256
        return _hash(self.api_key)

    def can_report_to(self, address: str) -> bool:
        return address.lower() in {one.lower() for one in self.reports_to}

    def has_key(self, key: str) -> bool:
        return secrets.compare_digest(_hash(key), self.key_hash)

    def speaking_for(self, app: "SpokenApp") -> "Project":
        """The same project, with the name and the links of that app."""
        if app.url in self.origins:
            return self  # It is its own app, which has its look here
        return Project(
            id=self.id,
            api_key_sha256=self.key_hash,
            name=app.name,
            origins=[app.url],
            language=self.language,
        )

    @model_validator(mode="after")
    def _has_readable_colors(self) -> "Project":
        self.colors()
        return self

    def colors(self, palette: Palette | None = None) -> dict[str, dict[str, str]]:
        """In light and dark mode, with what a request changes."""
        return mix(Palette(accent=self.color), self.palette, palette)


class SpokenApp(BaseModel):
    """An app that isn't here, in the emails that a project sends for it."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=60, pattern=NAME)]
    url: Annotated[str, Field(max_length=255), AfterValidator(_origin)]
    """Links of its emails can only go there"""


def read_projects(*settings: str) -> list[Project]:
    """Of every setting together. Two of them can't have the same id or key."""
    projects = [project for text in settings for project in _read(text)]
    for what in ("id", "key_hash"):
        values = [getattr(project, what) for project in projects]
        if len(set(values)) != len(values):
            name = "id" if what == "id" else "api_key"
            raise ValueError(f"PROJECTS is wrong. Two projects have the same {name}")
    return projects


def _read(text: str) -> list[Project]:
    if not text.strip():
        return []
    try:
        return TypeAdapter(list[Project]).validate_json(text)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}"
            for problem in error.errors(include_input=False, include_url=False)
        )
        # Without the original, which has the keys
        raise ValueError(f"PROJECTS is wrong. {problems}") from None
