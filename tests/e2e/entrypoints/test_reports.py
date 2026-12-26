import pytest

from src.config.env import Config
from tests.conftest import PROJECT

pytestmark = pytest.mark.anyio
OWNER = "owner@example.com"
REPORT = {
    "to": OWNER,
    "subject": "New account in My app",
    "title": "New account",
    "text": "It is number 1.",
    "parts": [{"title": "1. Ana Souza", "rows": [["App", "My app"]]}],
    "link": "https://app.example.com/alerts",
    "button": "Open the alerts",
    "ending": "You take care of it.",
    "idempotency_key": "signups:1-1",
}


@pytest.fixture(autouse=True)
def allowed(monkeypatch):
    project = PROJECT.model_copy(update={"reports_to": ["Owner@example.com"]})
    monkeypatch.setattr(Config, "PROJECTS", [project])


async def report(client, **changes):
    return await client.post("/reports", json={**REPORT, **changes})


async def test_says_what_the_project_wrote(client, mailbox):
    assert (await report(client)).json() == {"status": "sent"}
    assert (await report(client)).json() == {"status": "already_sent"}
    [message] = mailbox.messages
    assert (message["To"], message["Subject"]) == (OWNER, REPORT["subject"])
    assert message["From"].addresses[0].display_name == PROJECT.name
    text = message.get_body(("plain",)).get_content()
    for said in ("It is number 1.", "1. Ana Souza", "App: My app", REPORT["link"]):
        assert said in text


@pytest.mark.parametrize("to", ["ana@example.com", "owner@example.com.br"])
async def test_only_goes_to_who_takes_care_of_it(client, mailbox, to):
    assert (await report(client, to=to)).status_code == 403
    assert mailbox.messages == []


async def test_a_project_without_addresses_cant_report(client, mailbox, monkeypatch):
    monkeypatch.setattr(Config, "PROJECTS", [PROJECT])
    assert (await report(client)).status_code == 403


async def test_what_people_write_is_only_text(client, mailbox):
    part = {"title": "<img src=x>\r\nBcc: a@example.com", "rows": [["Name", "<b>"]]}
    await report(client, parts=[part], subject="Hi\r\nBcc: a@example.com")
    [message] = mailbox.messages
    assert message["Bcc"] is None
    html = message.get_body(("html",)).get_content()
    assert "<img src=x" not in html and "&lt;img" in html


@pytest.mark.parametrize(
    "wrong",
    [
        {"link": "https://bad.example/x"},
        {"button": ""},
        {"subject": "\n"},
        {"parts": [{"title": "x"}] * 101},
        {"idempotency_key": "short"},
        {"template": "reset-password"},
    ],
)
async def test_refuses_what_is_wrong(client, mailbox, wrong):
    assert (await report(client, **wrong)).status_code == 422
    assert mailbox.messages == []


async def test_leaves_room_for_the_ones_that_people_wait_for(
    client, mailbox, monkeypatch
):
    monkeypatch.setattr(Config, "MAX_PER_HOUR", 6)
    answers = [
        (await report(client, idempotency_key=f"signups:{n}")).status_code
        for n in range(5)
    ]
    assert answers == [200, 200, 200, 429, 429]
    # Nor do they count as emails to that person
    monkeypatch.setattr(Config, "MAX_PER_RECIPIENT_PER_HOUR", 1)
    password = {
        "template": "password-changed",
        "to": OWNER,
        "idempotency_key": "password-1",
    }
    assert (await client.post("/emails", json=password)).status_code == 200


async def test_without_an_address_it_goes_to_the_one_of_the_settings(
    client, mailbox, monkeypatch
):
    monkeypatch.setattr(Config, "PROJECTS", [PROJECT])
    assert (await report(client, to=None)).status_code == 403
    monkeypatch.setattr(Config, "REPORTS_TO", "all@example.com")
    assert (await report(client, to=None)).json() == {"status": "sent"}
    # It opens nothing to a project that says an address
    assert (await report(client, to="all@example.com")).status_code == 403
    assert [message["To"] for message in mailbox.messages] == ["all@example.com"]


async def test_can_come_from_the_service_that_tells_it(client, mailbox):
    assert (await report(client, sender="ARTA SSO")).status_code == 200
    [message] = mailbox.messages
    assert message["From"].addresses[0].display_name == "ARTA SSO"
    assert (await report(client, sender="<a>")).status_code == 422
