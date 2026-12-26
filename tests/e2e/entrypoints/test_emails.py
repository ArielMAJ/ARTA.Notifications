import asyncio
from collections import Counter
from uuid import uuid4

import pytest
from loguru import logger
from sqlalchemy import NullPool, text
from sqlalchemy.ext.asyncio import create_async_engine

from src.config.env import Config
from src.config.projects import Project
from tests.conftest import KEY, PROJECT

pytestmark = pytest.mark.anyio

LINK = "https://app.example.com/reset-password#token=very-secret-token"


def email(**changes):
    return {
        "template": "reset-password",
        "to": "ana@example.com",
        "name": "Ana Souza",
        "link": LINK,
        "expires_in_minutes": 60,
        "idempotency_key": str(uuid4()),
        **changes,
    }


async def send(client, **changes):
    return await client.post("/emails", json=email(**changes))


async def test_what_arrives(client, mailbox):
    response = await send(client)
    assert (response.status_code, response.json()) == (200, {"status": "sent"})
    [message] = mailbox.messages
    assert message["To"] == "ana@example.com"
    assert message["From"] == "Tests & Co <no-reply@example.com>"
    assert message["Subject"] == "Set a new password for Tests & Co"
    assert message["Message-ID"].endswith("@example.com>")
    plain = message.get_body(("plain",)).get_content()
    html = message.get_body(("html",)).get_content()
    for body in (plain, html):
        assert LINK in body
        assert "Dear Ana Souza," in body
        assert "for 1 hour and" in body
    assert "Tests &amp; Co" in html


async def test_colors_of_a_request(client, mailbox):
    palette = {"accent": "#ffd400", "dark": {"surface": "#0b1614"}}
    assert (await send(client, palette=palette)).status_code == 200
    await send(client)
    changed, normal = (
        message.get_body(("html",)).get_content() for message in mailbox.messages
    )
    for color in ("#ffd400", "#0b1614"):
        assert color in changed and color not in normal


@pytest.mark.parametrize(
    "palette", [{"accent": "red"}, {"text": "#ffffff"}, {"accent": '"><script>'}]
)
async def test_wrong_colors(client, mailbox, palette):
    assert (await send(client, palette=palette)).status_code == 422
    assert mailbox.messages == []


@pytest.mark.parametrize("template", ["confirm-email", "password-changed"])
async def test_other_templates(client, mailbox, template):
    link = None if template == "password-changed" else LINK
    response = await send(client, template=template, link=link, name=None)
    assert response.status_code == 200
    plain = mailbox.messages[0].get_body(("plain",)).get_content()
    assert "None" not in plain and "Hi" not in plain


@pytest.mark.parametrize("template", ["shared-with-you", "approval-requested"])
@pytest.mark.parametrize(
    "name,shown",
    [
        ("Bia Lima", "Bia Lima "),
        ("Win at evil.example", "Someone "),
        ("Call me now " * 10, "Someone "),
        (None, "Someone "),
    ],
)
async def test_who_did_it(client, mailbox, template, name, shown):
    response = await send(
        client,
        template=template,
        from_name=name,
        name=None,
        expires_in_minutes=None,
        link="https://app.example.com/algorithms",
    )
    assert response.status_code == 200
    plain = mailbox.messages[0].get_body(("plain",)).get_content()
    assert f"\n{shown}" in plain
    assert "Tests & Co" in plain and "{" not in plain and "works once" not in plain


async def test_the_same_request_is_sent_once(client, mailbox):
    request = email()
    responses = await asyncio.gather(
        *(client.post("/emails", json=request) for _ in range(50))
    )
    assert len(mailbox.messages) == 1
    assert {response.status_code for response in responses} <= {200, 409}
    sent = [r for r in responses if r.json().get("status") == "sent"]
    assert len(sent) == 1
    again = await client.post("/emails", json=request)
    assert again.json() == {"status": "already_sent"}
    assert len(mailbox.messages) == 1


async def test_a_refused_email_can_be_tried_again(client, mailbox):
    request = email()
    mailbox.answer = "451 Try later"
    assert (await client.post("/emails", json=request)).status_code == 502
    mailbox.answer = "250 OK"
    assert (await client.post("/emails", json=request)).json()["status"] == "sent"
    assert len(mailbox.messages) == 1


async def test_nobody_knows_if_it_was_sent(client, mailbox):
    request = email()
    mailbox.answer = "hang up"
    assert (await client.post("/emails", json=request)).status_code == 504
    mailbox.answer = "250 OK"
    # It may have arrived, so it isn't sent again
    assert (await client.post("/emails", json=request)).status_code == 409
    assert mailbox.messages == []


async def test_limit_of_an_address(client, mailbox, monkeypatch):
    monkeypatch.setattr(Config, "MAX_PER_RECIPIENT_PER_HOUR", 3)
    responses = await asyncio.gather(*(send(client) for _ in range(20)))
    codes = Counter(response.status_code for response in responses)
    assert codes == {200: 3, 429: 17}
    assert (await send(client, to="ANA@example.com")).status_code == 429
    assert (await send(client, to="bia@example.com")).status_code == 200


async def test_limit_of_the_day(client, mailbox, monkeypatch):
    monkeypatch.setattr(Config, "MAX_PER_DAY", 4)
    responses = await asyncio.gather(
        *(send(client, to=f"person{i}@example.com") for i in range(20))
    )
    assert Counter(r.status_code for r in responses) == {200: 4, 429: 16}


@pytest.mark.parametrize(
    "link",
    [
        None,
        "https://evil.example.com/reset",
        "https://app.example.com.evil.com/reset",
        "https://app.example.com@evil.com/reset",
        "https://app.example.com",
        "https://app.example.com\\@evil.com/",
        "https://evil.com/https://app.example.com/",
        "//app.example.com/reset",
        "javascript:alert(1)//https://app.example.com/",
        'https://app.example.com/"><script>',
        "http://app.example.com/reset",
        "https://app.example.com/\nBcc: someone@example.com",
    ],
)
async def test_links_only_to_the_project(client, mailbox, link):
    response = await send(client, link=link)
    assert response.status_code == 422
    assert mailbox.messages == []


async def test_a_name_cannot_be_a_link_or_code(client, mailbox):
    await send(client, name="visit evil.com now")
    await send(client, name="Ana & <b>Bia</b>")
    await send(client, name="Ana & Bia")
    first, second, third = mailbox.messages
    for message in (first, second):
        assert "Dear " not in message.get_body(("plain",)).get_content()
    assert "Dear Ana &amp; Bia," in third.get_body(("html",)).get_content()


@pytest.mark.parametrize(
    "changes",
    [
        {"to": "not an address"},
        {"to": "a@example.com\nBcc: b@example.com"},
        {"to": "a@example.com, b@example.com"},
        {"template": "anything"},
        {"idempotency_key": "short"},
        {"subject": "Mine"},
    ],
)
async def test_wrong_requests(client, mailbox, changes):
    assert (await send(client, **changes)).status_code == 422
    assert mailbox.messages == []


async def test_only_with_a_key(client, mailbox):
    for key in ("", "wrong", KEY + "k"):
        response = await client.post("/emails", json=email(), headers={"API-KEY": key})
        assert response.status_code == 401


async def test_each_project_has_its_own(client, mailbox, monkeypatch):
    other = Project(
        id="other", api_key="o" * 32, name="Other", origins=["https://other.com"]
    )
    monkeypatch.setattr(Config, "PROJECTS", [PROJECT, other])
    request = email()
    await client.post("/emails", json=request)
    headers = {"API-KEY": "o" * 32}
    refused = await client.post("/emails", json=request, headers=headers)
    assert refused.status_code == 422
    # The same key of another project is another request
    request["link"] = "https://other.com/x"
    response = await client.post("/emails", json=request, headers=headers)
    assert response.json() == {"status": "sent"}
    assert mailbox.messages[1]["From"] == "Other <no-reply@example.com>"


async def test_secrets_stay_out_of_the_log_and_the_database(client, mailbox, capfd):
    lines = []
    sink = logger.add(lines.append, level="DEBUG")
    await send(client)
    mailbox.answer = "554 Refused very-secret-token"
    await send(client)
    await send(client, link="https://evil.com/#very-secret-token")
    logger.remove(sink)
    output = "".join(lines) + "".join(capfd.readouterr())
    engine = create_async_engine(Config.DATABASE.DB_URL, poolclass=NullPool)
    async with engine.connect() as connection:
        rows = (await connection.execute(text("select * from emails"))).all()
    assert len(rows) == 2
    for place in (output, str(rows)):
        assert "very-secret-token" not in place
        assert "ana@example.com" not in place


async def test_check_of_the_mail_server(client, mailbox, monkeypatch):
    assert (await client.get("/mail-server")).json() == {"ready": True, "problem": None}
    monkeypatch.setattr(Config.MAIL, "PASSWORD", "wrong")
    answer = (await client.get("/mail-server")).json()
    assert answer["ready"] is False and "535" in answer["problem"]
    assert mailbox.messages == []


async def test_needs_encryption(client, mailbox, monkeypatch):
    monkeypatch.setattr(Config.MAIL, "SECURITY", "none")
    assert (await send(client)).status_code == 502
    # Not even with a certificate nobody vouches for
    monkeypatch.setattr(Config.MAIL, "SECURITY", "starttls")
    monkeypatch.delenv("SSL_CERT_FILE")
    assert (await send(client)).status_code == 502
    assert mailbox.messages == []
