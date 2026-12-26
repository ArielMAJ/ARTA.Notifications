import string

import pytest
from pydantic import ValidationError

from src.config.env import Config
from src.config.projects import Project
from src.languages import LANGUAGES, closest
from src.schemas.email_schema import EmailRequest, Item
from src.services.writer import write

PROJECT = Project(
    id="tests", api_key="k" * 32, name="App", origins=["https://app.example.com"]
)
ALGORITHM = {"en": "an algorithm", "pt-BR": "um algoritmo", "es": "un algoritmo"}


@pytest.fixture(autouse=True)
def sender(monkeypatch):
    monkeypatch.setattr(Config.MAIL, "FROM", "no-reply@example.com")


def request(**changes):
    return EmailRequest(
        **{
            "template": "shared-with-you",
            "to": "ana@example.com",
            "from_name": "Bia Lima",
            "link": "https://app.example.com/x",
            "idempotency_key": "12345678",
            **changes,
        }
    )


def paths(words, before=()):
    """Every text, by where it is, with the names that go in it."""
    for key, value in words.items():
        if isinstance(value, dict):
            yield from paths(value, (*before, key))
        else:
            assert value.strip()
            yield (*before, key), {n for _, n, _, _ in string.Formatter().parse(value)}


def test_the_languages_have_the_same_texts():
    assert set(LANGUAGES) == {"en", "pt-BR", "es"}
    english = dict(paths(LANGUAGES["en"]))
    for words in LANGUAGES.values():
        assert dict(paths(words)) == english


@pytest.mark.parametrize(
    "wanted,found",
    [
        (["pt-BR"], "pt-BR"),
        (["PT-br"], "pt-BR"),
        (["pt-PT"], "pt-BR"),
        (["es-419"], "es"),
        (["fr"], "en"),
        (["fr", "es"], "es"),
        ([None, None], "en"),
    ],
)
def test_the_closest_language(wanted, found):
    assert closest(*wanted) == found


@pytest.mark.parametrize(
    "language,subject,button",
    [
        ("en", "Bia Lima shared an algorithm with you: Best fit", "Open"),
        ("pt-BR", "Bia Lima compartilhou um algoritmo com você: Best fit", "Abrir"),
        ("es", "Bia Lima compartió un algoritmo con usted: Best fit", "Abrir"),
    ],
)
def test_what_was_shared(language, subject, button):
    item = {"kind": ALGORITHM, "name": "Best fit"}
    message = write(PROJECT, request(language=language, item=item))
    assert message["Subject"] == subject
    html = message.get_body(("html",)).get_content()
    assert f'<html lang="{language}">' in html
    for text in ("Best fit", button):
        assert text in html
        assert text in message.get_body(("plain",)).get_content()


def test_without_saying_what():
    for item in (None, {}, {"kind": {"fr": "un algorithme"}}):
        message = write(PROJECT, request(language="es", item=item))
        assert message["Subject"] == "Bia Lima compartió algo con usted"


def test_the_language_of_the_project_is_the_default():
    project = PROJECT.model_copy(update={"language": "es"})
    normal, chosen = write(project, request()), write(project, request(language="en"))
    assert normal["Subject"].endswith("con usted")
    assert chosen["Subject"].endswith("with you")


@pytest.mark.parametrize(
    "name,shown",
    [
        ("Best fit v1.2", "Best fit v1.2"),
        ("Best\r\nBcc: x", None),
        ("  Two\n lines ", "Two lines"),
        ("win at evil.example", None),
        ("evil.example/x", None),
        ("<b>bold</b>", None),
        ("a" * 121, None),
        ("", None),
    ],
)
def test_a_title_cannot_be_a_link(name, shown):
    assert Item(name=name).name == shown


def test_a_kind_cannot_be_a_link():
    message = write(PROJECT, request(item={"kind": {"en": "evil.example"}}))
    assert message["Subject"] == "Bia Lima shared something with you"


@pytest.mark.parametrize(
    "changes",
    [
        {"language": "../en"},
        {"language": "a" * 40},
        {"item": {"kind": {"en": "a" * 41}}},
        {"item": {"other": "x"}},
    ],
)
def test_wrong_requests(changes):
    with pytest.raises(ValidationError):
        request(**changes)


@pytest.mark.parametrize(
    "minutes,time",
    [(1, "1 minuto"), (90, "90 minutos"), (60, "1 hora"), (1440, "24 horas")],
)
def test_how_long_the_link_works(minutes, time):
    message = write(
        PROJECT,
        request(
            template="reset-password", language="pt-BR", expires_in_minutes=minutes
        ),
    )
    text = message.get_body(("plain",)).get_content()
    assert f"Este link é válido por {time} e para um único uso." in text
