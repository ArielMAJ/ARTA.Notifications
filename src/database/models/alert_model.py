from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.database.models.model_base import ModelBase


class AlertSettingsModel(ModelBase):
    """Each change is a new line, with who did it. The last one is in use."""

    __tablename__ = "alert_settings"

    settings: Mapped[dict] = mapped_column(JSONB, nullable=False)
    changed_by: Mapped[str] = mapped_column(String(80), nullable=False)


class SignupModel(ModelBase):
    """
    One line for each new account, to count them. What it says about the person is only
    here until the email with it goes out.
    """

    __tablename__ = "signups"
    __table_args__ = (UniqueConstraint("app", "account", name="uq_signups_account"),)

    app: Mapped[str] = mapped_column(String(40), nullable=False)
    account: Mapped[str] = mapped_column(String(80), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False, unique=True)
    details: Mapped[dict | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )
    """Empty after it was sent"""


class TrafficModel(ModelBase):
    """How much each project was used in each check."""

    __tablename__ = "traffic"
    __table_args__ = (
        UniqueConstraint("project", "began_at", name="uq_traffic_project_began_at"),
        Index("ix_traffic_began_at", "began_at"),
    )

    project: Mapped[str] = mapped_column(String(100), nullable=False)
    began_at: Mapped[datetime] = mapped_column(DateTime(), nullable=False)
    requests: Mapped[int] = mapped_column(Integer, nullable=False)
    errors: Mapped[int] = mapped_column(Integer, nullable=False)


class CheckModel(ModelBase):
    """A time that the traffic was read, also when nobody used anything."""

    __tablename__ = "checks"

    began_at: Mapped[datetime] = mapped_column(DateTime(), nullable=False, unique=True)
    problem: Mapped[str | None] = mapped_column(String(40), nullable=True)
    """Why it couldn't be read"""


class SpikeModel(ModelBase):
    """What was already told, so that one problem isn't many emails."""

    __tablename__ = "spikes"
    __table_args__ = (Index("ix_spikes_project_kind", "project", "kind"),)

    project: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
