"""The projects that can send emails, each one with its key, name and look."""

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


def _origin(value: str) -> str:
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("An origin is like https://example.com")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError("An origin has nothing after the domain")
    return f"{parts.scheme}://{parts.netloc}".lower()


class Project(BaseModel):
    # So that a wrong key isn't shown in the error
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    id: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")]
    """Separates what each project sent. Changing it begins again from zero."""
    api_key: Annotated[str, Field(min_length=32)]
    name: Annotated[str, Field(min_length=1, max_length=60, pattern=r"^[^\r\n<>\"]+$")]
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

    @model_validator(mode="after")
    def _has_readable_colors(self) -> "Project":
        self.colors()
        return self

    def colors(self, palette: Palette | None = None) -> dict[str, dict[str, str]]:
        """In light and dark mode, with what a request changes."""
        return mix(Palette(accent=self.color), self.palette, palette)


def read_projects(text: str) -> list[Project]:
    if not text.strip():
        return []
    try:
        projects = TypeAdapter(list[Project]).validate_json(text)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}"
            for problem in error.errors(include_input=False, include_url=False)
        )
        # Without the original, which has the keys
        raise ValueError(f"PROJECTS is wrong. {problems}") from None
    for field in ("id", "api_key"):
        values = [getattr(project, field) for project in projects]
        if len(set(values)) != len(values):
            raise ValueError(f"PROJECTS is wrong. Two projects have the same {field}")
    return projects
