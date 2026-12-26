"""Emails that a project sends for apps that aren't in the settings."""

from uuid import uuid4

import pytest

from src.config.env import Config
from tests.conftest import PROJECT

pytestmark = pytest.mark.anyio
SHOP = {"name": "Loja", "url": "https://loja.apps.test"}


@pytest.fixture(autouse=True)
def speaks(monkeypatch):
    monkeypatch.setattr(Config, "SPEAK_FOR_APPS", frozenset({PROJECT.id}))
    monkeypatch.setattr(Config, "APPS_DOMAIN", "apps.test")


async def send(client, app=SHOP, link="https://loja.apps.test/confirm?token=1"):
    body = {
        "template": "confirm-email",
        "app": app,
        "to": f"{uuid4().hex}@example.com",
        "link": link,
        "idempotency_key": uuid4().hex,
    }
    return await client.post("/emails", json=body)


async def test_goes_out_as_the_app(client, mailbox):
    assert (await send(client)).status_code == 200
    [message] = mailbox.messages
    assert message["From"].addresses[0].display_name == "Loja"
    html = message.get_body(("html",)).get_content()
    assert "https://loja.apps.test/confirm" in html
    assert PROJECT.name not in message["Subject"] + html


@pytest.mark.parametrize(
    "link", [f"{PROJECT.origins[0]}/confirm", "https://other.apps.test/confirm"]
)
async def test_links_only_go_to_that_app(client, mailbox, link):
    assert (await send(client, link=link)).status_code == 422
    assert mailbox.messages == []


@pytest.mark.parametrize(
    "url",
    [
        "http://loja.apps.test",
        "https://apps.test.evil.com",
        "https://evilapps.test",
        "https://evil.com",
        "https://evil.com:1@loja.apps.test",
        "https://loja.apps.test:8443",
        "https://evil.com\\.apps.test",
    ],
)
async def test_only_apps_of_our_domain(client, mailbox, url):
    answer = await send(client, {"name": "Loja", "url": url}, f"{url}/confirm")
    assert answer.status_code in (403, 422)
    assert mailbox.messages == []


async def test_only_who_was_allowed(client, mailbox, monkeypatch):
    monkeypatch.setattr(Config, "SPEAK_FOR_APPS", frozenset())
    assert (await send(client)).status_code == 403
    monkeypatch.setattr(Config, "SPEAK_FOR_APPS", frozenset({PROJECT.id}))
    monkeypatch.setattr(Config, "APPS_DOMAIN", "")
    assert (await send(client)).status_code == 403
    assert mailbox.messages == []


@pytest.mark.parametrize("url", PROJECT.origins)
async def test_its_own_app_needs_no_permission(client, mailbox, monkeypatch, url):
    """And keeps its name and look."""
    monkeypatch.setattr(Config, "SPEAK_FOR_APPS", frozenset())
    answer = await send(client, {"name": "Other", "url": url}, f"{url}/confirm")
    assert answer.status_code == 200
    [message] = mailbox.messages
    assert message["From"].addresses[0].display_name == PROJECT.name
