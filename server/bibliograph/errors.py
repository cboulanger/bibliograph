"""Errors that the API turns into responses. Code that raises them needs no knowledge of HTTP."""


class BibliographError(Exception):
    """An error with a message for the user. The response is `{"code": …, "message": …}` plus `details`."""

    status_code = 400
    code = "error"

    def __init__(self, message: str, **details: str | bool | dict[str, str]):
        super().__init__(message)
        self.message = message
        self.details = details


class InvalidRequest(BibliographError):
    """The values do not make sense, for example a name that is empty."""

    code = "invalid"


class NotLoggedIn(BibliographError):
    """The request has no valid session."""

    status_code = 401
    code = "not_logged_in"

    def __init__(self, message: str = "Please log in"):
        super().__init__(message)


class LoginFailed(BibliographError):
    """Wrong name or password."""

    status_code = 401
    code = "login_failed"

    def __init__(self) -> None:
        super().__init__("The user name or the password is wrong")


class Forbidden(BibliographError):
    """The user lacks a right."""

    status_code = 403
    code = "forbidden"


class WaitingForApproval(Forbidden):
    """The user has created an account that no administrator has approved yet."""

    code = "waiting_for_approval"

    def __init__(self) -> None:
        super().__init__("An administrator has to approve your account first")


class NotFound(BibliographError):
    """There is no such object, or the user may not know that it exists."""

    status_code = 404
    code = "not_found"


class Conflict(BibliographError):
    """The object exists already or was changed in the meantime."""

    status_code = 409
    code = "conflict"


class SecretRequired(BibliographError):
    """A service needs a secret that is not stored. The client asks the user for it and repeats the request."""

    status_code = 428
    code = "secret_required"


class TooManyAttempts(BibliographError):
    """Too many failed logins."""

    status_code = 429
    code = "too_many_attempts"


class LibraryUnavailable(BibliographError):
    """The file of the library cannot be opened or updated."""

    status_code = 503
    code = "library_unavailable"


class ServiceUnavailable(BibliographError):
    """Another service on the web cannot be reached, or does not answer as expected."""

    status_code = 502
    code = "service_unavailable"
