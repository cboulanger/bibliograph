import pytest
from bibliograph.identifiers import (
    doi_of,
    geonames_pid,
    gnd_pid,
    isbn_of,
    issn_pid,
    orcid_pid,
    ror_pid,
    split_name,
    wikidata_pid,
)


def test_identifiers_are_recognized_and_written_in_one_way() -> None:
    for text in ("10.1000/a(b)", "doi:10.1000/a(b)", " https://doi.org/10.1000/a(b)", "http://dx.doi.org/10.1000/a(b)"):
        assert doi_of(text) == "10.1000/a(b)"
    assert isbn_of("ISBN: 978-3-16-148410-0") == "9783161484100"
    assert isbn_of("3-16-148410-x") == "316148410X"
    assert issn_pid("ISSN 0378-5955") == issn_pid("03785955") == issn_pid("urn:issn:0378-5955") == "urn:issn:0378-5955"
    assert issn_pid("2434-561x") == "urn:issn:2434-561X"
    assert orcid_pid("http://orcid.org/0000-0002-1825-0097") == "https://orcid.org/0000-0002-1825-0097"
    assert orcid_pid("0000-0002-1694-233x") == "https://orcid.org/0000-0002-1694-233X"
    assert (
        gnd_pid("(DE-588)118540238") == gnd_pid("http://d-nb.info/gnd/118540238") == "https://d-nb.info/gnd/118540238"
    )
    assert ror_pid("http://ror.org/05GQ02987/") == "https://ror.org/05gq02987"
    assert geonames_pid("https://www.geonames.org/2867714/munich.html") == "https://sws.geonames.org/2867714/"
    for text in (
        " q42 ",
        "https://www.wikidata.org/wiki/Q42",
        "https://m.wikidata.org/entity/Q42/",
        "wikidata.org/wiki/Q42",
    ):
        assert wikidata_pid(text) == "http://www.wikidata.org/entity/Q42"


def test_other_texts_are_no_identifiers() -> None:
    for text in ("", "goethe", "10.1000", "10.1000/", "10.x/a", "10.1000/a b", "11.1000/a"):
        assert doi_of(text) is None
    for text in ("", "1234", "978316148410", "9993161484100", "316148410Y"):
        assert isbn_of(text) is None
    for text in ("", "0378-5956", "1234", "abcd-efgh"):
        assert issn_pid(text) is None
    for text in ("", "0000-0002-1825-0098", "0000000218250097", "Smith"):
        assert orcid_pid(text) is None
    for text in ("", "Goethe", "1"):
        assert gnd_pid(text) is None
    for text in ("", "05gq02987", "https://ror.org/05gq", "https://example.org/05gq02987"):
        assert ror_pid(text) is None
    for text in ("", "2867714", "https://www.geonames.org/", "https://www.geonames.org/export/"):
        assert geonames_pid(text) is None
    for text in (
        "",
        "42",
        "Q",
        "Q0",
        "Q4x",
        "Quine",
        "https://example.org/wiki/Q42",
        "https://www.wikidata.org/wiki/P31",
    ):
        assert wikidata_pid(text) is None


@pytest.mark.parametrize(
    ("name", "parts"),
    [
        ("Jane Smith", ("Smith", "Jane")),
        ("Smith, Jane", ("Smith", "Jane")),
        ("Ludwig van Beethoven", ("van Beethoven", "Ludwig")),
        ("Oscar de la Renta", ("de la Renta", "Oscar")),
        ("de Gaulle", ("Gaulle", "de")),
        ("Plato", ("Plato", None)),
    ],
)
def test_names(name: str, parts: tuple[str, str | None]) -> None:
    assert split_name(name) == parts
