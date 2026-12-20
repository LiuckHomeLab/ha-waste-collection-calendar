"""Test transizione Serit -> Gespa: catalogo, matching, validazione.

Logica pura fuori da Home Assistant, come gli altri test. Il parsing
del PDF reale Gespa 2027 (Dolcè) viene eseguito solo se il file e'
presente in /tmp (non viene committato nel repository).
"""

import os
import pathlib
import sys

import pytest

sys.path.insert(
    0,
    str(
        pathlib.Path(__file__).resolve().parents[1]
        / "custom_components"
        / "serit_rifiuti"
    ),
)

from catalog import (  # noqa: E402
    find_candidates,
    merge_catalogs,
    normalize_label,
    parse_catalog,
)
from parser import (  # noqa: E402
    GIORNI,
    _parse_next_january_preview,
    parse_pdf,
    validate_parsed,
    year_from_url,
)

GESPA_HTML = """
<details name="calendari-rifiuti">
  <summary><span>Mozzecane Zona A e B</span></summary>
  <p>Zona A: Mozzecane e Quistello.</p>
  <a href="https://www.serit.info/wp-content/uploads/2026/12/Mozzecane-Zona-A-e-B-2027.pdf">Calendario Zona A e B</a>
</details>
<details name="calendari-rifiuti">
  <summary><span>Valeggio sul Mincio</span></summary>
  <a href="https://gespaspa.it/s3/1/allegati/valeggio-2027.pdf">Calendario</a>
</details>
"""

SERIT_HTML = """
<a class="elementor-accordion-title" href="#">Mozzecane Zona A e B</a>
<a href="https://www.serit.info/wp-content/uploads/2025/12/Mozzecane-Zona-A-e-B-2026.pdf">Calendario Zona A e B</a>
<a class="elementor-accordion-title" href="#">Dolcè</a>
<a href="https://www.serit.info/wp-content/uploads/2025/12/Dolce-2026.pdf">Calendario</a>
"""


def test_parse_catalog_gespa_details():
    catalog = parse_catalog(GESPA_HTML)
    labels = [c.label for c in catalog]
    assert "Mozzecane Zona A e B" in labels
    assert "Valeggio sul Mincio" in labels
    mozzecane = next(c for c in catalog if c.comune == "Mozzecane")
    assert mozzecane.url.endswith("Mozzecane-Zona-A-e-B-2027.pdf")


def test_parse_catalog_serit_elementor():
    catalog = parse_catalog(SERIT_HTML)
    assert len(catalog) == 2
    assert catalog[0].comune in {"Mozzecane", "Dolcè"}


def test_merge_prefers_first_source_and_keeps_years():
    merged = merge_catalogs(parse_catalog(GESPA_HTML), parse_catalog(SERIT_HTML))
    urls = [c.url for c in merged]
    assert any(u.endswith("-2027.pdf") for u in urls)
    assert any(u.endswith("-2026.pdf") for u in urls)
    assert len(urls) == len(set(urls))


def test_find_candidates_exact_and_normalized():
    catalog = parse_catalog(GESPA_HTML)
    assert find_candidates(catalog, "Mozzecane Zona A e B", "Mozzecane", "A")
    # Punteggiatura/wording cambiati sul nuovo sito.
    changed = parse_catalog(
        GESPA_HTML.replace("Mozzecane Zona A e B", "Mozzecane – Zone A/B")
    )
    found = find_candidates(changed, "Mozzecane Zona A e B", "Mozzecane", "A")
    assert found and "Mozzecane" in found[0].label


def test_find_candidates_never_guesses_other_zone():
    html = """
    <details><summary><span>Bussolengo – Zona B</span></summary>
    <a href="https://gespaspa.it/bussolengo-zona-b-2027.pdf">Calendario</a></details>
    """
    catalog = parse_catalog(html)
    assert find_candidates(catalog, "Bussolengo – Zona A", "Bussolengo", "A") == []


def test_normalize_label_accents():
    assert normalize_label("Dolcè – Zona A") == "dolce zona a"


def test_year_from_url():
    assert year_from_url("https://x/2025/12/Mozzecane-2026.pdf") == 2026
    assert year_from_url("https://x/calendario-2026-2027.pdf") == 2027
    assert year_from_url("https://x/calendario.pdf") is None


def test_validate_parsed_rejects_wrong_zone_and_empty():
    days = {f"2027-01-{d:02d}": {"B": ["UMIDO"]} for d in range(1, 32)}
    with pytest.raises(ValueError):
        validate_parsed(days, 2027, "A")


def _word(text, x0, top):
    return {"text": text, "x0": x0, "x1": x0 + max(5, len(text) * 4), "top": top}


def test_next_january_preview_standard_layout():
    import datetime

    words = [
        _word("ZONA", 410, 57),
        _word("A", 428, 57),
        _word("ZONA", 460, 57),
        _word("B", 478, 57),
    ]
    for day in range(1, 32):
        date = datetime.date(2027, 1, day)
        top = 59 + day * 14
        words.append(_word(GIORNI[date.weekday()], 350, top))
    # Raccolte Zona A a sinistra del confine, Zona B a destra; la
    # parola "carta" nelle note sotto il 31 non deve entrare.
    words += [
        _word("UMIDO", 408, 117),
        _word("CARTA", 428, 117),
        _word("SECCO", 447, 131),
        _word("UMIDO", 467, 131),
        _word("UMIDO", 408, 145),
        _word("UMIDO", 447, 159),
        _word("carta.", 494, 530),
    ]
    days = _parse_next_january_preview(
        [words], 2026, [("A", 220), ("B", 309)]
    )
    assert len(days) == 31
    assert days["2027-01-04"] == {"A": ["UMIDO", "CARTA"], "B": []}
    assert days["2027-01-05"] == {"A": [], "B": ["SECCO", "UMIDO"]}
    assert days["2027-01-31"] == {"A": [], "B": []}


def test_next_january_preview_rejects_wrong_zones():
    import datetime

    words = [_word("ZONA", 410, 57), _word("C", 428, 57)]
    for day in range(1, 32):
        date = datetime.date(2027, 1, day)
        words.append(_word(GIORNI[date.weekday()], 350, 59 + day * 14))
    with pytest.raises(ValueError):
        _parse_next_january_preview(
            [words], 2026, [("A", 220), ("B", 309)]
        )


@pytest.mark.skipif(
    not os.path.exists("/tmp/dolce2027.pdf"),
    reason="PDF reale Gespa 2027 non presente in /tmp",
)
def test_parse_real_gespa_2027_pdf():
    data = pathlib.Path("/tmp/dolce2027.pdf").read_bytes()
    days = parse_pdf(data, 2027)
    validate_parsed(days, 2027, "UNICA")
    assert len(days) == 365
    assert days["2027-01-01"]["UNICA"] == []
    assert days["2027-01-02"]["UNICA"] == ["UMIDO"]
    assert days["2027-01-08"]["UNICA"] == ["PLASTICA", "LATTINE", "UMIDO"]


@pytest.mark.skipif(
    not os.path.exists("/tmp/Mozzecane-Zona-A-e-B-2026.pdf"),
    reason="PDF reale Serit 2026 non presente in /tmp",
)
def test_parse_real_serit_2026_regression():
    data = pathlib.Path("/tmp/Mozzecane-Zona-A-e-B-2026.pdf").read_bytes()
    days = parse_pdf(data, 2026)
    validate_parsed(days, 2026, "A")
    # 2026 completo + gennaio 2027 dall'ultima pagina del PDF.
    assert len(days) == 396
    assert max(days) == "2027-01-31"
    assert days["2027-01-04"] == {"A": ["UMIDO", "CARTA"], "B": []}
    assert days["2027-01-05"] == {"A": [], "B": ["UMIDO", "CARTA"]}
    assert days["2027-01-31"] == {"A": [], "B": []}
