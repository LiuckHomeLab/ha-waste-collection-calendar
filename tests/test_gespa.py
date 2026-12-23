"""Test transizione Serit -> Gespa: catalogo, matching, validazione.

Logica pura fuori da Home Assistant, come gli altri test. Il parsing
dei PDF reali Gespa 2027 (Dolcè zona unica, Mozzecane Zona A/B)
viene eseguito solo se i file sono presenti in /tmp (non vengono
committati nel repository); il layout a due zone e' coperto anche
da una fixture sintetica con le stesse coordinate/corpi carattere.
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
    MESI,
    _detect_year_from_pages,
    _parse_gespa_2027,
    _parse_next_january_preview,
    parse_pdf,
    parse_pdf_with_year,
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


def test_catalog_representative_comuni_and_zones():
    # Forme presenti nel catalogo ufficiale Gespa 2027: zona unica,
    # zone in PDF separati, due zone nello stesso PDF con nomi
    # colore, utenze domestiche/commerciali separate.
    html = """
    <details><summary><span>Dolcè</span></summary>
    <a href="https://gespaspa.it/dolce-27.pdf">Calendario</a></details>
    <details><summary><span>Bussolengo</span></summary>
    <a href="https://gespaspa.it/bussolengo-a-27.pdf">Calendario zona A</a>
    <a href="https://gespaspa.it/bussolengo-b-27.pdf">Calendario zona B</a></details>
    <details><summary><span>San Bonifacio Zona Rossa e Blu</span></summary>
    <a href="https://gespaspa.it/san-bonifacio-27.pdf">Calendario</a></details>
    <details><summary><span>Costermano sul Garda - Privati -</span></summary>
    <a href="https://gespaspa.it/costermano-privati-27.pdf">Calendario utenze domestiche</a></details>
    <details><summary><span>Costermano sul Garda - Utenze commerciali -</span></summary>
    <a href="https://gespaspa.it/costermano-commerciali-27.pdf">Calendario utenze commerciali</a></details>
    <details><summary><span>Pescantina</span></summary>
    <a href="https://gespaspa.it/pescantina-a1-27.pdf">Calendario zona A1</a>
    <a href="https://gespaspa.it/pescantina-a2-27.pdf">Calendario zona A2</a></details>
    """
    catalog = parse_catalog(html)
    labels = {c.label for c in catalog}
    assert "Dolcè" in labels
    assert "Bussolengo – Zona A" in labels
    assert "Bussolengo – Zona B" in labels
    assert "Pescantina – Zona A1" in labels
    # Ogni configurazione ritrova solo il proprio PDF/zona.
    assert find_candidates(catalog, "Bussolengo – Zona A", "Bussolengo", "A")[
        0
    ].url.endswith("bussolengo-a-27.pdf")
    assert find_candidates(
        catalog, "San Bonifacio Zona Rossa e Blu", "San Bonifacio", "ROSSA"
    )[0].url.endswith("san-bonifacio-27.pdf")
    privati = [
        c for c in catalog if c.url.endswith("costermano-privati-27.pdf")
    ][0]
    assert find_candidates(catalog, privati.label, privati.comune, "UNICA")[
        0
    ].url.endswith("costermano-privati-27.pdf")


def test_normalize_label_accents():
    assert normalize_label("Dolcè – Zona A") == "dolce zona a"


def test_year_from_url():
    assert year_from_url("https://x/2025/12/Mozzecane-2026.pdf") == 2026
    assert year_from_url("https://x/calendario-2026-2027.pdf") == 2027
    assert year_from_url("https://x/calendario.pdf") is None
    # Nome file reale Gespa 2027: anno breve finale. Deve vincere sul
    # vecchio PDF Serit 2026 dello stesso comune/etichetta.
    gespa = "https://cloud-ita.municipiumapp.it/s3/89350/allegati/mozzecane-a-b-27.pdf"
    serit = "https://www.serit.info/uploads/Mozzecane-Zona-A-e-B-2026.pdf"
    assert year_from_url(gespa) == 2027
    assert year_from_url(gespa) > year_from_url(serit)


def test_validate_parsed_rejects_wrong_zone_and_empty():
    days = {f"2027-01-{d:02d}": {"B": ["UMIDO"]} for d in range(1, 32)}
    with pytest.raises(ValueError):
        validate_parsed(days, 2027, "A")


def test_validate_parsed_rejects_empty_other_zone():
    # Confine tra colonne letto male: la zona configurata ha raccolte
    # ma l'altra e' vuota. Non accettare: potrebbero essere quelle
    # della zona sbagliata, meglio cache + Repairs.
    import datetime

    days = {}
    date = datetime.date(2027, 1, 1)
    while date.year == 2027:
        days[date.isoformat()] = {
            "A": ["UMIDO"] if date.weekday() in (0, 4) else [],
            "B": [],
        }
        date += datetime.timedelta(days=1)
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


def _gespa_word(text, x0, top, size):
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + max(5, len(text) * size * 0.55),
        "top": top,
        "size": size,
    }


class _FakePage:
    def __init__(self, words):
        self._words = words

    def extract_words(self, extra_attrs=None):
        return list(self._words)


class _FakePdf:
    def __init__(self, pages_words):
        self.pages = [_FakePage(words) for words in pages_words]


def _gespa_two_zone_pages(year=2027):
    """Fixture con coordinate/corpi del PDF Mozzecane Zona A/B 2027.

    Titolo mese 27 pt, intestazioni ZONA A/B a top 97,6, righe
    giorno 13,5 pt, raccolte 6,5 pt nelle due colonne strette,
    legenda 8,15 pt in basso sulla seconda pagina di ogni mese.
    """
    import datetime

    pages = []
    for month in range(1, 13):
        ndays = (
            datetime.date(year + (month == 12), month % 12 + 1, 1)
            - datetime.date(year, month, 1)
        ).days
        for page_idx, day_range in enumerate(
            (range(1, 16), range(16, ndays + 1))
        ):
            words = []
            if page_idx == 0:
                words += [
                    _gespa_word(MESI[month - 1], 36.9, 54.9, 27),
                    _gespa_word(str(year), 181.8, 54.8, 27),
                    _gespa_word("ZONA", 195.4, 97.6, 10),
                    _gespa_word("A", 220.2, 97.6, 10),
                    _gespa_word("ZONA", 362.3, 97.6, 10),
                    _gespa_word("B", 387.1, 97.6, 10),
                ]
            for row, day in enumerate(day_range):
                date = datetime.date(year, month, day)
                top = (103.8 if page_idx == 0 else 33.5) + row * 31.1
                words.append(_gespa_word(str(day), 36, top, 13.5))
                words.append(
                    _gespa_word(GIORNI[date.weekday()], 61.6, top, 13.5)
                )
                if day in (2, 9, 16, 23):
                    words += [
                        _gespa_word("SECCO", 197.0, top + 3, 6.5),
                        _gespa_word("UMIDO", 247.4, top + 3, 6.5),
                    ]
                if day in (3, 10, 17, 24):
                    words += [
                        _gespa_word("CARTA", 321.8, top + 3, 6.25),
                        _gespa_word("UMIDO", 372.4, top + 3, 6.5),
                    ]
            if page_idx == 1:
                # Legenda: non deve diventare una raccolta dell'ultimo
                # giorno ne' alterare il corpo dominante.
                for x, text in (
                    (99, "CARTA"),
                    (178, "VETRO"),
                    (251, "PLASTICA"),
                    (336, "SECCO"),
                    (414, "UMIDO"),
                    (493, "VERDE"),
                ):
                    words.append(_gespa_word(text, x, 530.9, 8.15))
            pages.append(words)
    return pages


def test_gespa_two_zone_layout_synthetic():
    days = _parse_gespa_2027(_FakePdf(_gespa_two_zone_pages()), 2027)
    validate_parsed(days, 2027, "A")
    validate_parsed(days, 2027, "B")
    assert len(days) == 365
    assert days["2027-01-02"] == {"A": ["SECCO", "UMIDO"], "B": []}
    assert days["2027-01-03"] == {"A": [], "B": ["CARTA", "UMIDO"]}
    assert days["2027-01-31"] == {"A": [], "B": []}
    assert days["2027-12-31"] == {"A": [], "B": []}


def test_detect_year_from_month_headings():
    pages = _gespa_two_zone_pages()
    # Anteprima gennaio anno successivo: un solo mese, non vince.
    pages.append(
        [
            _gespa_word("GENNAIO", 36.9, 54.9, 27),
            _gespa_word("2028", 181.8, 54.8, 27),
        ]
    )
    assert _detect_year_from_pages(pages) == 2027
    # Due anni con altrettanti mesi: ambiguo, nessuna scelta.
    ambiguous = _gespa_two_zone_pages(2027) + _gespa_two_zone_pages(2028)
    assert _detect_year_from_pages(ambiguous) is None
    assert _detect_year_from_pages([[]]) is None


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
    not os.path.exists("/tmp/mozzecane-a-b-27.pdf"),
    reason="PDF reale Gespa Mozzecane 2027 non presente in /tmp",
)
def test_parse_real_gespa_mozzecane_2027_two_zones():
    data = pathlib.Path("/tmp/mozzecane-a-b-27.pdf").read_bytes()
    # Indicazione sbagliata (anno corrente 2026 a dicembre): vince
    # l'anno stampato nei titoli dei mesi.
    days, year = parse_pdf_with_year(data, 2026)
    assert year == 2027
    validate_parsed(days, 2027, "A")
    validate_parsed(days, 2027, "B")
    assert len(days) == 365
    assert min(days) == "2027-01-01"
    assert max(days) == "2027-12-31"
    assert days["2027-01-01"] == {"A": [], "B": []}
    assert days["2027-01-02"] == {"A": [], "B": ["SECCO", "UMIDO"]}
    assert days["2027-01-04"] == {"A": ["CARTA", "UMIDO"], "B": []}
    assert days["2027-01-05"] == {"A": [], "B": ["CARTA", "UMIDO"]}
    assert days["2027-01-11"] == {
        "A": ["PLASTICA", "LATTINE", "UMIDO"],
        "B": [],
    }
    assert days["2027-01-12"] == {
        "A": [],
        "B": ["PLASTICA", "LATTINE", "UMIDO"],
    }
    assert days["2027-01-20"] == {"A": ["VERDE"], "B": []}
    assert days["2027-01-21"] == {"A": [], "B": ["VERDE"]}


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
