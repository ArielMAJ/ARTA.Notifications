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
            names = {n for _, n, _, _ in string.Formatter().parse(value)}
            # A date has the parts that each language uses
            yield (*before, key), None if key == "day" else names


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


@pytest.mark.parametrize("language", ["en", "pt-BR", "es"])
def test_a_code_is_only_inside_the_email(language):
    message = write(
        PROJECT,
        request(
            template="login-code",
            language=language,
            link=None,
            code="048213",
            expires_in_minutes=10,
        ),
    )
    # A subject shows on the screen of a locked phone
    assert "048213" not in message["Subject"]
    for kind in ("html", "plain"):
        text = message.get_body((kind,)).get_content()
        assert "048213" in text and "10 minut" in text
        assert "http" not in text.replace("http://www.w3.org", "")


@pytest.mark.parametrize(
    "changes",
    [
        {"template": "login-code"},
        {"template": "login-code", "code": "evil.example"},
        {"template": "login-code", "code": "1" * 11},
        {"template": "reset-password", "code": "123456"},
    ],
)
def test_wrong_codes(changes):
    with pytest.raises(ValidationError):
        request(**changes)


def test_what_was_connected():
    changes = {"template": "login-connected", "item": {"name": "Google"}}
    message = write(PROJECT, request(**changes, link="https://app.example.com/"))
    assert message["Subject"].endswith("connected to App: Google")
    plain = write(PROJECT, request(**changes, link=None)).get_body(("plain",))
    assert "Google" in plain.get_content() and "http" not in plain.get_content()


TRIAL = {
    "plan": "Essencial",
    "account": "Guincho Ana",
    "ends_on": "2027-01-04",
    "first_amount": 5310,
    "amount": 123456,
    "months": 1,
    "card": "4242",
}


@pytest.mark.parametrize(
    "language,subject,shown",
    [
        (
            "pt-BR",
            "Seu teste do plano Essencial começou",
            ["R$ 53,10 em 04/01/2027", "R$ 1.234,56 por mês", "Final 4242"],
        ),
        (
            "en",
            "Your trial of the Essencial plan has started",
            ["R$ 53.10 on January 4, 2027", "R$ 1,234.56 per month"],
        ),
        (
            "es",
            "Su prueba del plan Essencial comenzó",
            ["R$ 53,10 el 04/01/2027", "R$ 1.234,56 por mes"],
        ),
    ],
)
def test_a_trial_says_what_was_agreed(language, subject, shown):
    changes = {"template": "trial-started", "trial": TRIAL, "language": language}
    message = write(PROJECT, request(**changes))
    assert message["Subject"] == subject
    for kind in ("html", "plain"):
        text = message.get_body((kind,)).get_content()
        for part in (*shown, "Guincho Ana", "https://app.example.com/x"):
            assert part in text


def test_a_trial_without_what_is_optional():
    trial = {**TRIAL, "account": "win at evil.example", "card": None, "months": 6}
    changes = {"template": "trial-started", "trial": trial, "language": "pt-BR"}
    text = write(PROJECT, request(**changes)).get_body(("plain",)).get_content()
    assert "R$ 1.234,56 a cada 6 meses" in text
    for missing in ("evil", "Assinante", "Cartão", "None"):
        assert missing not in text


@pytest.mark.parametrize(
    "changes",
    [
        {"template": "trial-started"},
        {"template": "reset-password", "trial": TRIAL},
        {"template": "trial-started", "trial": {**TRIAL, "amount": -1}},
        {"template": "trial-started", "trial": {**TRIAL, "card": "4242424242424242"}},
    ],
)
def test_wrong_trials(changes):
    with pytest.raises(ValidationError):
        request(**changes)
