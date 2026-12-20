"""Test avviso cambiamenti PDF ufficiale, fuori da Home Assistant.

Il PDF reale Mozzecane 2026 viene usato solo se presente in /tmp
(non committato), come negli altri test: contiene anche l'anteprima
di gennaio 2027, che è il caso critico a cavallo d'anno.
"""

import copy
import datetime as dt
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

from calendar_change import (  # noqa: E402
    build_calendar_change_notification,
    change_fingerprint,
    diff_calendar_days,
    merge_changes,
)

TODAY = dt.date(2026, 12, 20)

OLD = {
    "2026-12-19": {"A": ["SECCO"], "B": []},
    "2026-12-21": {"A": ["UMIDO", "CARTA"], "B": ["UMIDO"]},
    "2026-12-24": {"A": ["UMIDO"], "B": []},
    "2027-01-04": {"A": ["UMIDO", "CARTA"], "B": []},
}


def test_first_download_and_empty_cache_no_alert():
    assert diff_calendar_days(None, OLD, "A", TODAY) == []
    assert diff_calendar_days({}, OLD, "A", TODAY) == []
    assert diff_calendar_days(OLD, None, "A", TODAY) == []


def test_same_calendar_no_alert_order_and_lattine_wording():
    new = copy.deepcopy(OLD)
    # Ordine di stampa diverso e parola LATTINE aggiunta/tolta:
    # stessa raccolta, nessun falso positivo.
    new["2026-12-21"]["A"] = ["CARTA", "UMIDO"]
    new["2026-12-24"]["A"] = ["PLASTICA", "LATTINE", "UMIDO"]
    old = copy.deepcopy(OLD)
    old["2026-12-24"]["A"] = ["UMIDO", "PLASTICA"]
    assert diff_calendar_days(old, new, "A", TODAY) == []


def test_future_changes_only_configured_zone():
    new = copy.deepcopy(OLD)
    new["2026-12-19"]["A"] = ["VERDE"]  # passato: ignorato
    new["2026-12-21"]["B"] = ["SECCO"]  # altra zona: ignorata
    new["2026-12-24"]["A"] = []  # ritiro tolto
    new["2027-01-04"]["A"] = ["UMIDO", "CARTA", "VERDE"]
    changes = diff_calendar_days(OLD, new, "A", TODAY)
    assert changes == [
        {"data": "2026-12-24", "prima": ["umido"], "ora": []},
        {
            "data": "2027-01-04",
            "prima": ["umido", "carta"],
            "ora": ["umido", "carta", "verde"],
        },
    ]


def test_new_year_only_january_overlap_counts():
    # Cache dal PDF 2026 (con anteprima gennaio 2027); nuovo PDF 2027
    # completo: febbraio in poi sono date nuove, non cambiamenti.
    new = {
        "2027-01-04": {"A": ["UMIDO", "CARTA"], "B": []},
        "2027-02-01": {"A": ["UMIDO", "CARTA"], "B": []},
        "2027-12-31": {"A": ["SECCO"], "B": []},
    }
    assert diff_calendar_days(OLD, new, "A", TODAY) == []
    # Se gennaio differisce dall'anteprima, quello sì che si avvisa.
    new["2027-01-04"]["A"] = ["UMIDO"]
    changes = diff_calendar_days(OLD, new, "A", TODAY)
    assert [c["data"] for c in changes] == ["2027-01-04"]


def test_zone_unica_fallback_and_missing_zone():
    old = {"2026-12-21": {"UNICA": ["UMIDO"]}}
    new = {"2026-12-21": {"UNICA": ["SECCO"]}}
    assert diff_calendar_days(old, new, "A", TODAY)[0]["ora"] == ["secco"]
    # Zona assente in uno dei due: nessuna base affidabile.
    assert diff_calendar_days(old, {"2026-12-21": {"B": []}}, "A", TODAY) == []


def test_merge_pending_changes():
    pending = [{"data": "2026-12-24", "prima": ["umido"], "ora": []}]
    new = [
        {"data": "2026-12-24", "prima": [], "ora": ["umido"]},
        {"data": "2026-12-28", "prima": ["secco"], "ora": ["verde"]},
    ]
    # Il PDF è tornato com'era il 24: resta solo il 28.
    assert merge_changes(pending, new) == [new[1]]
    assert change_fingerprint(new) == change_fingerprint(copy.deepcopy(new))


def test_notification_text_with_differences_and_cap():
    changes = [
        {
            "data": f"2027-01-{day:02d}",
            "prima": ["umido"],
            "ora": ["umido", "carta"],
        }
        for day in range(4, 20)
    ]
    title, phone, full = build_calendar_change_notification(
        "Mozzecane Zona A", changes, "https://example.invalid/cal.pdf"
    )
    assert title.startswith("♻️")
    assert "16 date modificate" in phone
    assert "Umido →" in phone and "Carta" in phone
    assert "e altre 8 date modificate" in phone
    assert "e altre" not in full
    assert "https://example.invalid/cal.pdf" in full


@pytest.mark.skipif(
    not os.path.exists("/tmp/Mozzecane-Zona-A-e-B-2026.pdf"),
    reason="PDF reale Serit 2026 non presente in /tmp",
)
def test_real_pdf_january_preview_and_revision():
    from parser import parse_pdf, validate_parsed

    data = pathlib.Path("/tmp/Mozzecane-Zona-A-e-B-2026.pdf").read_bytes()
    days = parse_pdf(data, 2026)
    validate_parsed(days, 2026, "A")
    # Stesso PDF riscaricato: nessuna differenza.
    assert diff_calendar_days(days, copy.deepcopy(days), "A", TODAY) == []
    # PDF 2027 simulato dall'anteprima di gennaio + mesi nuovi:
    # nessuna differenza finché gennaio coincide.
    january = {d: v for d, v in days.items() if d.startswith("2027-01-")}
    assert len(january) == 31
    new_year = dict(january)
    new_year["2027-02-01"] = {"A": ["UMIDO", "CARTA"], "B": []}
    assert diff_calendar_days(days, new_year, "A", TODAY) == []
    # Revisione reale di una data di gennaio: una sola differenza,
    # con prima/ora coerenti col PDF vero (4/1 Zona A: Umido+Carta).
    revised = copy.deepcopy(new_year)
    revised["2027-01-04"] = {"A": ["UMIDO"], "B": []}
    changes = diff_calendar_days(days, revised, "A", TODAY)
    assert changes == [
        {"data": "2027-01-04", "prima": ["umido", "carta"], "ora": ["umido"]}
    ]
    # Cambio solo in Zona B o nel passato: nessun avviso per Zona A.
    other = copy.deepcopy(days)
    other["2027-01-04"]["B"] = ["SECCO"]
    other["2026-01-05"]["A"] = ["VERDE"]
    assert diff_calendar_days(days, other, "A", TODAY) == []
