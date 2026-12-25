import secrets
from typing import Annotated

from fastapi import Depends, Header, Request

from src.config.env import Config
from src.config.projects import Project, is_admin_key
from src.exceptions.http_exceptions import CredentialsException
from src.utils.rate_limits import REQUESTS, WRONG_KEYS, address_of


def project_dependency(
    request: Request, api_key: str = Header("", alias="API-KEY")
) -> Project:
    """The project is the one that has this key."""
    found = None
    # Always all of them, so the time it takes says nothing
    for project in Config.PROJECTS:
        if project.has_key(api_key):
            found = project
    if not found:
        WRONG_KEYS.consume(address_of(request))
        raise CredentialsException()
    REQUESTS.consume(found.id)
    return found


CurrentProject = Annotated[Project, Depends(project_dependency)]


def admin_dependency(
    request: Request, api_key: str = Header("", alias="API-KEY")
) -> None:
    """Who takes care of all the projects, with a key that no project has."""
    if not is_admin_key(Config.ADMIN_KEYS_SHA256, api_key):
        WRONG_KEYS.consume(address_of(request))
        raise CredentialsException()
    REQUESTS.consume("_admin")


def cron_dependency(request: Request, authorization: str = Header("")) -> None:
    expected = f"Bearer {Config.CRON_SECRET}"
    if not Config.CRON_SECRET or not secrets.compare_digest(
        authorization.encode(), expected.encode()
    ):
        WRONG_KEYS.consume(address_of(request))
        raise CredentialsException()
