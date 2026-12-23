from sqlalchemy import Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from src.database.models.model_base import ModelBase


class EmailModel(ModelBase):
    """
    One line for each email that was asked for. It says that an email was sent, never
    what it said: neither the link nor the address are here.
    """

    __tablename__ = "emails"
    __table_args__ = (
        # So that the same request can't be sent twice
        UniqueConstraint("project", "idempotency_key", name="uq_emails_request"),
        Index("ix_emails_recipient_created_at", "recipient_hash", "created_at"),
        Index("ix_emails_created_at", "created_at"),
    )

    project: Mapped[str] = mapped_column(String(40), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    template: Mapped[str] = mapped_column(String(40), nullable=False)
    recipient_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    """Enough to count how many emails an address got"""
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    """
    sending; sent; failed, when it surely wasn't sent and can be tried again; or unknown,
    when the connection fell after the message was given to the mail server
    """
