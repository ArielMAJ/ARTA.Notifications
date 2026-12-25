"""The emails for who takes care of the platform. They look like the others."""

from datetime import UTC, datetime
from email.message import EmailMessage
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from src.config.env import Config
from src.config.palette import DEFAULT_ACCENT, Palette, mix
from src.languages import LANGUAGES, closest
from src.schemas.alert_schema import SignupRules
from src.services import writer

if TYPE_CHECKING:
    from src.services.alerts.spikes import Spike

NAME = "ARTA"


def _words() -> dict[str, Any]:
    return LANGUAGES[closest(Config.ALERTS_LANGUAGE)]["alerts"]


def _time(moment: datetime) -> str:
    here = moment.replace(tzinfo=UTC).astimezone(ZoneInfo(Config.ALERTS_TIME_ZONE))
    return f"{here:%Y-%m-%d %H:%M}"


def _write(subject: str, title: str, text: str, details: list[dict]) -> EmailMessage:
    language = closest(Config.ALERTS_LANGUAGE)
    words = LANGUAGES[language]
    return writer.compose(
        to=Config.ALERTS_TO,
        sender=NAME,
        subject=subject,
        values={
            "project": NAME,
            **mix(Palette(accent=DEFAULT_ACCENT), None, None),
            "language": language,
            "title": title,
            "text": text,
            "hello": None,
            "item": None,
            "details": details,
            "link": Config.ALERTS_LINK or None,
            "button": words["alerts"]["button"],
            "ending": words["alerts"]["ending"],
            "expires": None,
            "fallback": words["fallback"],
        },
    )


def about_signups(
    accounts: list[tuple[int, dict[str, Any]]], chosen: SignupRules
) -> EmailMessage:
    words = _words()
    first, last = accounts[0][0], accounts[-1][0]
    names = {
        "count": len(accounts),
        "first": first,
        "last": last,
        "app": _app(accounts[0][1]),
    }
    kind = words["one"] if len(accounts) == 1 else words["many"]
    text = kind["text"].format(**names)
    if last >= chosen.stop_at:
        text = f"{text} {words['last']}"
    return _write(
        kind["subject"].format(**names),
        kind["title"].format(**names),
        text,
        [_account(number, details, words) for number, details in accounts],
    )


def _app(details: dict[str, Any]) -> str:
    return details.get("app_name") or details["app"]


def _account(number: int, details: dict[str, Any], words: dict[str, Any]) -> dict:
    methods, unknown = words["methods"], words["unknown"]
    linked = ", ".join(methods[one] for one in details["linked"])
    said = {
        "email": details["email"],
        "app": _app(details),
        "method": methods[details["method"]],
        "linked": linked or words["none"],
        "other_apps": ", ".join(filter(None, details["other_apps"])) or words["none"],
        "confirmed": words["yes"] if details["is_email_confirmed"] else words["no"],
        "location": details["location"],
        "ip": details["ip"],
        "device": details["device"],
        "language": details["language"],
        "at": _time(datetime.fromisoformat(details["at"])),
    }
    return {
        "title": f"{number}. {details['name'] or unknown}",
        "rows": [(words["fields"][key], said[key] or unknown) for key in said],
    }


def about_spikes(found: list["Spike"], began: datetime) -> EmailMessage:
    words = _words()
    kinds = {one.kind for one in found}
    projects = list(dict.fromkeys(one.project for one in found))
    said = words["spikes" if len(kinds) > 1 else kinds.pop()]
    names = {"projects": ", ".join(projects), "time": _time(began)}
    # A subject has room for some names
    short = f"{projects[0]} +{len(projects) - 1}" if projects[1:] else projects[0]
    return _write(
        said["subject"].format(projects=short),
        said["title"],
        words["when"].format(**names),
        [_spike(one, words) for one in found],
    )


def _spike(one: "Spike", words: dict[str, Any]) -> dict:
    fields = words["fields"]
    usual = words["unknown"] if one.usual is None else f"{one.usual:.0f}"
    share = 100 * one.errors / one.requests if one.requests else 0
    rows = [
        (fields["requests"], str(one.requests)),
        (fields["usual"], usual),
        (fields["errors"], f"{one.errors} ({share:.1f}%)"),
    ]
    rows += [(place, str(count)) for place, count in one.places]
    return {"title": f"{one.project}: {words[one.kind]['short']}", "rows": rows}
