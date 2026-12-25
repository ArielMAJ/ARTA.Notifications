"""
The words of the emails, in one file for each language. To add one, copy a file,
translate it, and name it with its code.
"""

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field

LanguageTag = Annotated[
    str, Field(max_length=35, pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8})*$")
]
"""Like the ones that browsers use: `pt-BR`, `es`, `en-US`"""

DEFAULT = "en"
LANGUAGES: dict[str, dict[str, Any]] = {
    file.stem: json.loads(file.read_text(encoding="utf-8"))
    for file in sorted(Path(__file__).parent.glob("*.json"))
}


def closest(*wanted: str | None, among: Iterable[str] = LANGUAGES) -> str:
    """
    The first of them that there is, also from another country. An email in English is
    better than none, so an unknown language isn't an error.
    """
    for tag in filter(None, wanted):
        for matches in (_is_same, _is_from_elsewhere):
            for language in among:
                if matches(language, tag):
                    return language
    return DEFAULT


def _is_same(language: str, tag: str) -> bool:
    return language.lower() == tag.lower()


def _is_from_elsewhere(language: str, tag: str) -> bool:
    return language.split("-")[0].lower() == tag.split("-")[0].lower()
