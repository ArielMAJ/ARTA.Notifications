"""What the one who takes care of the platform is told by email, and when."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

Whole = Annotated[int, Field(ge=0, le=10_000)]
Batch = Annotated[int, Field(ge=1, le=100)]


class SignupRules(BaseModel):
    """
    The first ones come one by one, then in batches, and then not anymore. Each batch has
    the accounts since the last email.
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    each_until: Whole = 20
    """One email for each account until this one"""
    batch: Batch = 10
    """After that, one email for this many"""
    batch_until: Whole = 100
    later_batch: Batch = 25
    """And after that, one for this many"""
    stop_at: Whole = 200
    """The last account that is told"""

    @model_validator(mode="after")
    def _in_order(self) -> "SignupRules":
        if not self.each_until <= self.batch_until <= self.stop_at:
            raise ValueError("Each part begins after the one before")
        return self

    def size_at(self, number: int) -> int:
        """How many accounts make an email, when this one arrives."""
        if number <= self.each_until:
            return 1
        return self.batch if number <= self.batch_until else self.later_batch


class SpikeRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    traffic: bool = True
    traffic_times: Annotated[int, Field(ge=2, le=100)] = 5
    """How many times the usual, which is the average of the last 7 days"""
    traffic_minimum: Annotated[int, Field(ge=10, le=1_000_000)] = 300
    """Requests in 15 minutes. Less than this is never a spike"""
    errors: bool = True
    errors_percent: Annotated[int, Field(ge=1, le=100)] = 5
    errors_minimum: Annotated[int, Field(ge=1, le=100_000)] = 10
    """Errors in 15 minutes"""
    quiet_hours: Annotated[int, Field(ge=1, le=168)] = 3
    """Before telling the same thing about the same project again"""


class AlertRules(BaseModel):
    model_config = ConfigDict(extra="forbid")

    signups: SignupRules = SignupRules()
    spikes: SpikeRules = SpikeRules()


class AlertRulesIn(AlertRules):
    changed_by: Annotated[str, Field(min_length=1, max_length=80)]


class AlertsOut(AlertRules):
    to: str
    """Who gets the emails. It is only changed in the settings of this service"""
    signups_so_far: int
    signups_waiting: int
    """For the next batch"""
    checked_at: datetime | None
    problem: str | None
    """Why the traffic can't be read"""


def _one_line(text: str | None) -> str | None:
    """People choose some of these. Control characters could change how it is read."""
    clean = " ".join("".join(c if c.isprintable() else " " for c in text or "").split())
    return clean or None


Text = Annotated[str | None, Field(max_length=500), AfterValidator(_one_line)]
Method = Literal["password", "arta", "google", "github", "apple"]


class SignupIn(BaseModel):
    """A new account. Sent again while it waits, it changes what is told about it."""

    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    app: Annotated[str, Field(pattern=r"^[a-z0-9-]{1,40}$")]
    app_name: Text = None
    account: Annotated[str, Field(pattern=r"^[\w-]{1,80}$")]
    name: Text = None
    email: Text = None
    method: Method
    """How it was opened"""
    linked: Annotated[list[Method], Field(max_length=10)] = []
    """Accounts of somewhere else that open this one"""
    other_apps: Annotated[list[Text], Field(max_length=20)] = []
    """Where the same email already has an account"""
    is_email_confirmed: bool = False
    language: Text = None
    ip: Text = None
    location: Text = None
    device: Text = None


class SignupOut(BaseModel):
    status: Literal["waiting", "ignored"]
