from fastapi import HTTPException, status


class CredentialsException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unauthorized: Invalid or missing API-KEY",
        )


class LinkNotAllowedException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The link is missing, or goes to a site this project can't use",
        )


class AppNotAllowedException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This project can't send emails of this app",
        )


class ReportNotAllowedException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This project can't send reports to this address",
        )


class UnreadableColorsException(HTTPException):
    def __init__(self, problem: str):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem
        )


class BeingSentException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            detail="This email is being sent, or it isn't known if it was sent",
        )


class TooManyEmailsException(HTTPException):
    def __init__(self, whose: str):
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many emails {whose}. Try again later.",
            headers={"Retry-After": "3600"},
        )


class NotSentException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="The mail server didn't take the email. It can be tried again.",
        )


class MaybeSentException(HTTPException):
    def __init__(self):
        super().__init__(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="The mail server didn't say if it took the email.",
        )
