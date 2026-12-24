"""Corrects what citeproc-py does differently from the specification of citation styles.

The library gives no other way than to replace some of its methods. This happens once, when the module is imported. Check
the tests when you update the library, and remove what it has learned to do by itself.
"""

import threading
from collections.abc import Callable
from operator import attrgetter
from typing import Any, Protocol

from citeproc import model
from lxml import etree

_CSL = "{http://purl.org/net/xbiblio/csl}"


class _Work(threading.local):
    """What the present thread is working on."""

    language = "en"
    # Tags and names of variables, for each `substitute` that is being formatted
    rendered: list[list[tuple[str, str]]]

    def __init__(self) -> None:
        self.rendered = []


_work = _Work()


def _original(name: str) -> Any:
    """A function of the library as it was before the first change.

    The plugin is imported again when it is switched on again, but the library is not. Without this, each import would wrap
    the functions of the one before.
    """
    originals: dict[str, Any] = vars(model).setdefault("bibliograph_originals", {})
    if name not in originals:
        originals[name] = attrgetter(name)(model)
    return originals[name]


def set_language(language: str) -> None:
    """Announce the language of the result, for this thread."""
    _work.language = language


class _Element(Protocol):
    """Part of a style, as an XML element with methods."""

    tag: str

    def get(self, name: str, default: str | None = None) -> str | None: ...

    def iterancestors(self) -> Any: ...


def _noting[**P, T](original: Callable[P, T]) -> Callable[P, T]:
    """Notes which variables were formatted, see `_substitute`."""

    def process(*args: P.args, **kwargs: P.kwargs) -> T:
        result = original(*args, **kwargs)
        element: Any = args[0]
        variable = element.get("variable")
        if variable and result and _work.rendered:
            for rendered in _work.rendered:
                rendered.append((element.tag, variable))
        return result

    return process


_original_substitute = _original("Substitute.render")


def _substitute(element: Any, item: Any, context: Any = None, **kwargs: Any) -> Any:
    """What takes the place of missing names must not appear again, for example the title.

    The library knows this only of variables that are directly in the element, and not in a macro.
    """
    rendered: list[tuple[str, str]] = []
    _work.rendered.append(rendered)
    try:
        text = _original_substitute(element, item, context=context, **kwargs)
    finally:
        _work.rendered.pop()
    if text and context is not None:
        repressed = context.get_layout().repressed
        for tag, variable in rendered:
            repressed.setdefault(tag, []).append(variable)
    return text


_original_initialize = _original("Name.initialize")


def _initialize(element: _Element, given: str, mark: str, context: Any) -> str:
    """With `initialize="false"`, given names are written out, and only their initials get the mark."""
    chain = [element, *element.iterancestors()]
    wanted = next((value for each in chain if (value := each.get("initialize")) is not None), "true")
    letters = given.replace(".", " ").split()
    if wanted == "false" and any(len(letter) > 1 for letter in letters):
        return given
    result: str = _original_initialize(element, given, mark, context)
    return result


_original_ordinal = _original("to_ordinal")


def _ordinal(number: int, context: Any) -> str:
    """The library writes English endings if the language has the same one for all numbers."""
    if _work.language == "de":
        return f"{number}."
    result: str = _original_ordinal(number, context)
    return result


def _remembered[T](root: Any, kind: str, name: str, find: Callable[[], T]) -> T:
    """Styles do not change, so what is found in them once needs no second search. Without this, large styles take minutes."""
    known: dict[tuple[str, str], T] = vars(root).setdefault("remembered", {})
    if (kind, name) not in known:
        known[(kind, name)] = find()
    return known[(kind, name)]


_original_macro = _original("CitationStylesElement.get_macro")
_original_calls = _original("Text.calls_variable")
_original_year_suffix = _original("Style.has_explicit_year_suffix_element")


def _macro(element: Any, name: str) -> Any:
    return _remembered(element.get_root(), "macro", name, lambda: _original_macro(element, name))


def _calls_variable(element: Any) -> bool:
    if "macro" not in element.attrib or "variable" in element.attrib:
        return bool(_original_calls(element))
    return _remembered(element.get_root(), "calls", element.get("macro"), lambda: bool(_original_calls(element)))


def _has_year_suffix(root: Any, layout: Any) -> bool:
    place = layout.getparent().tag
    return _remembered(root, "year-suffix", place, lambda: bool(_original_year_suffix(root, layout)))


model.CitationStylesElement.get_macro = _macro
model.Text.calls_variable = _calls_variable
model.Style.has_explicit_year_suffix_element = _has_year_suffix
model.Text._variable = _noting(_original("Text._variable"))
model.Substitute.render = _substitute
model.Name.initialize = _initialize
model.to_ordinal = _ordinal


def prepare(root: etree._Element) -> None:
    """Change a style so that the library formats it better."""
    bibliography = root.find(f"{_CSL}bibliography")
    if bibliography is not None and bibliography.get("second-field-align"):
        # The number would be in a column of its own. In plain text, a space separates it
        first = bibliography.find(f"{_CSL}layout/*")
        if first is not None:
            first.set("suffix", f"{first.get('suffix', '').rstrip()} ")


def quotes_contain_punctuation(root: etree._Element, locale: str) -> bool:
    """Whether commas and full stops come before the closing quotation mark, which the library ignores."""
    for options in root.iterfind(f"{_CSL}locale/{_CSL}style-options"):
        language = options.getparent().get("{http://www.w3.org/XML/1998/namespace}lang")
        if options.get("punctuation-in-quote") and (language is None or locale.startswith(language)):
            return bool(options.get("punctuation-in-quote") == "true")
    return locale == "en-US"
