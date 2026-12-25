import secrets
from typing import Annotated

from fastapi import Depends, Header, Request

from src.config.env import Config
from src.config.projects import Project
from src.exceptions.http_exceptions import CredentialsException
from src.utils.rate_limits import REQUESTS, WRONG_KEYS, address_of


def project_dependency(
    request: Request, api_key: str = Header("", alias="API-KEY")
) -> Project:
    """The project is the one that has this key."""
    found = None
    # Always all of them, so the time it takes says nothing
    for project in Config.PROJECTS:
        if secrets.compare_digest(api_key.encode(), project.api_key.encode()):
            found = project
    if not found:
        WRONG_KEYS.consume(address_of(request))
        raise CredentialsException()
    REQUESTS.consume(found.id)
    return found


CurrentProject = Annotated[Project, Depends(project_dependency)]
