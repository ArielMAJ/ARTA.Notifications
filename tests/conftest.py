"""Tests need a migrated Postgres database: `make up-database migrate test`."""

import ssl
from dataclasses import dataclass, field
from email import message_from_bytes, policy
from email.message import EmailMessage

import pytest
from aiosmtpd.controller import Controller
from aiosmtpd.smtp import AuthResult
from httpx import ASGITransport, AsyncClient
from sqlalchemy import NullPool, delete
from sqlalchemy.ext.asyncio import create_async_engine

from src.app import get_app
from src.config.env import Config
from src.config.projects import Project
from src.database.models.alert_model import (
    AlertSettingsModel,
    CheckModel,
    SignupModel,
    SpikeModel,
    TrafficModel,
)
from src.database.models.email_model import EmailModel
from src.utils import rate_limits
from tests.certificate import make_certificate

KEY = "k" * 32
PROJECT = Project(
    id="tests",
    api_key=KEY,
    name="Tests & Co",
    origins=["https://app.example.com", "http://localhost:5173"],
)


@pytest.fixture(scope="session")
def anyio_backend():
    """This fixture sets up asyncio as the async backend."""
    return "asyncio"


@pytest.fixture
async def clean_database():
    engine = create_async_engine(Config.DATABASE.DB_URL, poolclass=NullPool)
    async with engine.begin() as connection:
        for model in (
            EmailModel,
            AlertSettingsModel,
            CheckModel,
            SignupModel,
            SpikeModel,
            TrafficModel,
        ):
            await connection.execute(delete(model))
    await engine.dispose()


@pytest.fixture(autouse=True)
def settings(monkeypatch):
    monkeypatch.setattr(Config, "PROJECTS", [PROJECT])
    monkeypatch.setattr(rate_limits.REQUESTS, "_windows", {})


@pytest.fixture(scope="session")
async def app():
    """One for all the tests, as each app connects to the database by itself."""
    return get_app()


@pytest.fixture
async def client(app, clean_database):
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"API-KEY": KEY},
        timeout=60,
    ) as client:
        yield client


@dataclass
class Mailbox:
    """A real mail server, with encryption and a password, that keeps what it gets."""

    messages: list[EmailMessage] = field(default_factory=list)
    answer: str = "250 OK"
    """To the next messages. With `hang up` it leaves without a word."""

    async def handle_DATA(self, server, session, envelope):
        assert session.ssl, "The message came without encryption"
        if self.answer == "hang up":
            server.transport.close()
        elif self.answer.startswith("250"):
            self.messages.append(
                message_from_bytes(envelope.content, policy=policy.default)
            )
        return self.answer


@pytest.fixture(scope="session")
def certificate(tmp_path_factory):
    return make_certificate(tmp_path_factory.mktemp("certificate"))


@pytest.fixture
def mailbox(monkeypatch, certificate):
    cert, key = certificate
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    mailbox = Mailbox()

    def authenticate(server, session, envelope, mechanism, data):
        right = (data.login, data.password) == (b"sender", b"secret")
        return AuthResult(success=right, handled=False)

    controller = Controller(
        mailbox,
        hostname="localhost",
        port=0,
        tls_context=context,
        require_starttls=True,
        auth_required=True,
        authenticator=authenticate,
    )
    # The library finds out the port only when it isn't zero
    controller.port = _free_port()
    controller.start()
    monkeypatch.setenv("SSL_CERT_FILE", str(cert))
    mail = Config.MAIL
    monkeypatch.setattr(mail, "HOST", "localhost")
    monkeypatch.setattr(mail, "PORT", controller.port)
    monkeypatch.setattr(mail, "USER", "sender")
    monkeypatch.setattr(mail, "PASSWORD", "secret")
    monkeypatch.setattr(mail, "FROM", "no-reply@example.com")
    monkeypatch.setattr(mail, "SECURITY", "starttls")
    yield mailbox
    controller.stop()


def _free_port() -> int:
    import socket

    with socket.socket() as opened:
        opened.bind(("localhost", 0))
        return opened.getsockname()[1]
