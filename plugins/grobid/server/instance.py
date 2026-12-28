"""Requests to a GROBID server, see https://grobid.readthedocs.io/en/latest/Grobid-service/."""

import time
from collections.abc import Callable
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

from bibliograph.plugin_api import Answer, NoTextLayer, ServiceUnavailable, Upload, WebService
from tei_references import NoTei, parse

OK, NO_CONTENT, BUSY = 200, 204, 503
REFUSED = (401, 403)
PAUSE = 5.0
"""Seconds between two attempts if all engines are busy, as the documentation recommends"""
STEP = 0.5
MAX_MESSAGE = 200
MAX_FLAVORS = 100


@dataclass(frozen=True)
class Flavor:
    """Models for a certain kind of document."""

    id: str
    """For example `article/light-ref`"""
    label: str
    """Name on the web page of the server"""


class Version(Answer):
    """The answer about the version."""

    version: str


class Instance:
    """A running GROBID."""

    def __init__(self, service: WebService, key: str | None):
        """
        Args:
            service: Leads to the address of the server
            key: For a server behind a login
        """
        self._service = service
        self._headers = {"Authorization": f"Bearer {key}"} if key else {}

    def version(self) -> str:
        """For example `0.8.2`."""
        return self._service.get(Version, "/api/version", headers=self._headers).version

    def flavors(self) -> list[Flavor]:
        """Those that the web page of the server offers. No request returns them.

        Older versions have none, and an administrator can have switched off the page.
        """
        page = _FlavorField()
        page.feed(self._service.get_bytes("/", headers=self._headers).decode(errors="replace"))
        found = {value: Flavor(value, " ".join(label.split()) or value) for value, label in page.options if value}
        return list(found.values())[:MAX_FLAVORS]

    def read(
        self, pdf: Path, flavor: str, consolidation: str, timeout: float, waiting: Callable[[], None]
    ) -> ElementTree.Element | None:
        """The TEI with the references of a PDF, or None if GROBID has found nothing.

        Args:
            pdf: The file
            flavor: Models to use. Empty: the standard ones
            consolidation: Whether GROBID looks up the references, see its parameter `consolidateCitations`
            timeout: Seconds, together with the time until an engine is free
            waiting: Called again and again. An error that it raises ends the request
        """
        form = {"consolidateCitations": consolidation, "includeRawCitations": "1"}
        path = "/api/processReferences"
        if flavor:
            # Only this request has flavors. The article itself need not be looked up
            path = "/api/processFulltextDocument"
            form |= {"flavor": flavor, "consolidateHeader": "0"}
        end = time.monotonic() + timeout
        while True:
            answer = self._service.send_file(
                path,
                form,
                Upload("input", pdf, "application/pdf"),
                headers={"Accept": "application/xml", **self._headers},
                timeout=max(1.0, end - time.monotonic()),
                waiting=waiting,
            )
            if answer.status != BUSY:
                break
            if time.monotonic() + PAUSE > end:
                raise ServiceUnavailable("GROBID is busy with other documents. Please try again later")
            _pause(waiting)
        if answer.status == NO_CONTENT:
            return None
        if answer.status != OK:
            raise _problem(answer.status, answer.content)
        try:
            return parse(answer.content)
        except NoTei as error:
            raise ServiceUnavailable("The answer of GROBID cannot be read") from error


def used_flavor(tei: ElementTree.Element) -> str | None:
    """The flavor that GROBID has used according to the header. `null`: the standard models. None: it does not say so."""
    for label in tei.iter():
        if isinstance(label.tag, str) and label.tag.endswith("label") and label.get("type") == "parameters":
            for parameter in "".join(label.itertext()).split(","):
                name, _, value = parameter.partition("=")
                if name.strip() == "flavor":
                    return value.strip(" ]})\n")
    return None


class _FlavorField(HTMLParser):
    """Finds the options of the selection field "Flavor"."""

    def __init__(self) -> None:
        super().__init__()
        self.options: list[tuple[str, str]] = []
        self._is_inside = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "select":
            self._is_inside = "flavor" in (values.get("id"), values.get("name"))
        elif tag == "option" and self._is_inside:
            self.options.append(((values.get("value") or "").strip(), ""))

    def handle_endtag(self, tag: str) -> None:
        if tag == "select":
            self._is_inside = False

    def handle_data(self, data: str) -> None:
        if self._is_inside and self.options:
            value, label = self.options[-1]
            self.options[-1] = (value, label + data)


def _pause(waiting: Callable[[], None]) -> None:
    for _ in range(round(PAUSE / STEP)):
        waiting()
        time.sleep(STEP)


def _problem(status: int, content: bytes) -> Exception:
    message = " ".join(content[:MAX_MESSAGE].decode(errors="replace").split())
    if "NO_BLOCKS" in message:
        return NoTextLayer("GROBID has found no text in the PDF. Please recognize the text first")
    if status in REFUSED:
        return ServiceUnavailable("GROBID refuses the request. The key may be missing or wrong")
    return ServiceUnavailable(f"GROBID could not read the PDF (error {status}): {message or 'no reason given'}")
