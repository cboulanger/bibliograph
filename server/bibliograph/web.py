"""Requests to other services on the web, with the same limits and errors for all plugins."""

import json
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future, wait
from dataclasses import dataclass
from pathlib import Path

import httpx2
from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError, model_validator

from bibliograph.errors import NotFound, ServiceUnavailable

TIMEOUT = 20.0
"""Seconds"""
MAX_SIZE = 20_000_000
"""Bytes of an answer"""
MAX_WAIT = 5.0
"""Seconds. If a service asks to wait longer, the request fails"""
ATTEMPTS = 3
INTERVAL = 0.5
"""Seconds between two calls of `waiting`"""
BUSY = (429, 502, 503, 504)

USER_AGENT = "Bibliograph/4 (https://github.com/cboulanger/bibliograph)"

Parameters = Mapping[str, str | int]


@dataclass(frozen=True)
class Upload:
    """A file to send."""

    field: str
    """Name in the form"""
    path: Path
    media_type: str


@dataclass(frozen=True)
class RawAnswer:
    """What a service has answered, whether it was successful or not."""

    status: int
    content: bytes


class Answer(BaseModel):
    """What a service answers, or a part of it. Describe only what you use.

    Services are careless: null counts as missing, and numbers can take the place of texts.
    """

    model_config = ConfigDict(coerce_numbers_to_str=True, extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _without_null(cls, data: object) -> object:
        return {name: value for name, value in data.items() if value is not None} if isinstance(data, dict) else data


class WebClient:
    """Sends requests. There is one for the application, so that connections are used again."""

    def __init__(self, transport: httpx2.BaseTransport | None = None):
        """
        Args:
            transport: Answers the requests, for tests. None: the real services
        """
        self._transport = transport
        self._client = self._create()

    def answer_with(self, handler: Callable[[httpx2.Request], httpx2.Response]) -> None:
        """For tests: call a function instead of sending requests."""
        self._client.close()
        self._transport = httpx2.MockTransport(handler)
        self._client = self._create()

    def close(self) -> None:
        """Close all connections."""
        self._client.close()

    def request(
        self,
        service: str,
        method: str,
        url: str,
        parameters: Parameters,
        headers: Mapping[str, str],
        form: Mapping[str, str] | None,
    ) -> bytes:
        """Send a request and return the content of the answer, see `WebService`."""
        for attempt in range(1, ATTEMPTS + 1):
            try:
                with self._client.stream(method, url, params=parameters, headers=headers, data=form) as response:
                    if response.status_code == 404:
                        raise NotFound(f"{service} does not know this")
                    wait = _wait(response, attempt)
                    if response.status_code in BUSY and attempt < ATTEMPTS and wait <= MAX_WAIT:
                        time.sleep(wait)
                        continue
                    if not response.is_success:
                        raise _refused(service, response.status_code)
                    return _content(service, response)
            except httpx2.TimeoutException as error:
                raise ServiceUnavailable(f"{service} does not answer") from error
            except httpx2.HTTPError as error:
                # Its message could contain the address with a key, so it is neither shown nor logged
                raise ServiceUnavailable(f"{service} cannot be reached") from error
        raise AssertionError("The last attempt returns or raises")

    def send_file(
        self,
        service: str,
        url: str,
        headers: Mapping[str, str],
        form: Mapping[str, str],
        upload: Upload,
        timeout: float,
        waiting: Callable[[], None],
    ) -> RawAnswer:
        """Send a file and wait for the answer, see `WebService.send_file`."""
        answer: Future[RawAnswer] = Future()

        def send() -> None:
            try:
                with (
                    self._create(timeout) as client,
                    upload.path.open("rb") as file,
                    client.stream(
                        "POST",
                        url,
                        headers=headers,
                        data=form,
                        files={upload.field: (upload.path.name, file, upload.media_type)},
                    ) as response,
                ):
                    answer.set_result(RawAnswer(response.status_code, _content(service, response)))
            except BaseException as error:  # noqa: BLE001 - it is raised again below
                answer.set_exception(error)

        # Nothing can interrupt a thread that waits for a connection. So if `waiting` raises an error, this thread is left
        # behind until the service answers or the time is over. It does not keep the application from stopping
        threading.Thread(target=send, daemon=True, name="send-file").start()
        while not wait([answer], timeout=INTERVAL).done:
            waiting()
        try:
            return answer.result()
        except httpx2.TimeoutException as error:
            raise ServiceUnavailable(f"{service} has not answered in time") from error
        except httpx2.HTTPError as error:
            raise ServiceUnavailable(f"{service} cannot be reached") from error

    def _create(self, timeout: float = TIMEOUT) -> httpx2.Client:
        return httpx2.Client(
            transport=self._transport,
            timeout=timeout,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        )


class WebService:
    """A service that a plugin asks for something. The methods block, so call them in a thread."""

    def __init__(self, client: WebClient, label: str, address: str):
        """
        Args:
            client: The client of the application
            label: Name of the service, for messages
            address: Beginning of all addresses, without a slash at the end
        """
        self._client = client
        self.label = label
        self._address = address

    def get_json(
        self, path: str = "", parameters: Parameters | None = None, headers: Mapping[str, str] | None = None
    ) -> JsonValue:
        """Ask for JSON.

        Args:
            path: Rest of the address. Encode what comes from users with `urllib.parse.quote(…, safe="")`
            parameters: Parameters of the query. They are encoded
            headers: Further headers

        Raises:
            NotFound: If the service answers that there is no such thing
            ServiceUnavailable: If it cannot be reached or refuses to answer, with a message for the user
        """
        content = self._client.request(
            self.label,
            "GET",
            self._address + path,
            parameters or {},
            {"Accept": "application/json", **(headers or {})},
            None,
        )
        return self._json(content)

    def get[A: Answer](
        self,
        model: type[A],
        path: str = "",
        parameters: Parameters | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> A:
        """Ask for JSON with the structure of a model, see `get_json`. Another structure is a `ServiceUnavailable`."""
        return self._read(model, self.get_json(path, parameters, headers))

    def get_bytes(
        self, path: str = "", parameters: Parameters | None = None, headers: Mapping[str, str] | None = None
    ) -> bytes:
        """Ask for something else, such as XML. The errors are those of `get_json`."""
        return self._client.request(self.label, "GET", self._address + path, parameters or {}, headers or {}, None)

    def post_form(self, path: str, form: Mapping[str, str]) -> JsonValue:
        """Send a form, for example to get a token, and return the JSON of the answer."""
        content = self._client.request(
            self.label, "POST", self._address + path, {}, {"Accept": "application/json"}, form
        )
        return self._json(content)

    def post[A: Answer](self, model: type[A], path: str, form: Mapping[str, str]) -> A:
        """Send a form, for example a long query, and read the JSON of the answer into a model, see `get`."""
        return self._read(model, self.post_form(path, form))

    def send_file(
        self,
        path: str,
        form: Mapping[str, str],
        upload: Upload,
        *,
        headers: Mapping[str, str] | None = None,
        timeout: float,
        waiting: Callable[[], None],
    ) -> RawAnswer:
        """Send a file with a form to a service that may need minutes, and return its answer, even if it is an error.

        Args:
            path: Rest of the address
            form: The other fields of the form
            upload: The file
            headers: Further headers
            timeout: Seconds to wait for the answer
            waiting: Called about twice in a second. If it raises an error, nobody waits for the answer any more, and the error
                passes

        Raises:
            ServiceUnavailable: If there is no answer
        """
        return self._client.send_file(self.label, self._address + path, headers or {}, form, upload, timeout, waiting)

    def _read[A: Answer](self, model: type[A], answer: JsonValue) -> A:
        try:
            return model.model_validate(answer)
        except ValidationError as error:
            raise ServiceUnavailable(f"The answer of {self.label} cannot be read") from error

    def _json(self, content: bytes) -> JsonValue:
        try:
            value: JsonValue = json.loads(content)
        except ValueError as error:
            raise ServiceUnavailable(f"The answer of {self.label} cannot be read") from error
        return value


def _wait(response: httpx2.Response, attempt: int) -> float:
    """Seconds until the next attempt."""
    asked = response.headers.get("Retry-After", "")
    return float(asked) if asked.isdecimal() else 0.5 * attempt


def _refused(service: str, status: int) -> ServiceUnavailable:
    if status == 429:
        return ServiceUnavailable(f"{service} has received too many requests. Please try again later")
    if status in (401, 403):
        return ServiceUnavailable(f"{service} refuses the request. The key may be missing or wrong")
    return ServiceUnavailable(f"{service} has answered with the error {status}")


def _content(service: str, response: httpx2.Response) -> bytes:
    content = bytearray()
    for part in response.iter_bytes():
        content += part
        if len(content) > MAX_SIZE:
            raise ServiceUnavailable(f"The answer of {service} is too long")
    return bytes(content)
