"""Test ecocentri: parser PDF reale, manuale e differenze."""

import pathlib
import sys

sys.path.insert(
    0,
    str(
        pathlib.Path(__file__).resolve().parents[1]
        / "custom_components"
        / "serit_rifiuti"
    ),
)

from ecocentri import (  # noqa: E402
    ecocentri_change_lines,
    manual_center,
    parse_ecocentri,
    parse_manual_schedule,
)


def test_manual_schedule():
    days = parse_manual_schedule(
        "Mar, Gio 14:00-17:00; Sab 09:00-12:00, 14:00-17:00"
    )
    assert days["martedi"] == [["14:00", "17:00"]]
    assert days["sabato"] == [["09:00", "12:00"], ["14:00", "17:00"]]
    assert days["lunedi"] == []
    for invalid in ("", "Mar 17:00-14:00", "14:00-17:00", "Mar, Mar 9-12"):
        try:
            parse_manual_schedule(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(invalid)


def test_manual_center_and_change_lines():
    old = [manual_center("Ecocentro", "", "Mar 14:00-17:00")]
    new = [manual_center("Ecocentro", "", "Mar 15:00-18:00")]
    lines = ecocentri_change_lines(old, new)
    assert len(lines) == 1 and "14:00" in lines[0] and "15:00" in lines[0]
    assert ecocentri_change_lines(old, old) == []


def test_parse_mozzecane_2026_if_available():
    pdf = (
        pathlib.Path.home()
        / "workspace"
        / "rifiuti"
        / "Mozzecane-Zona-A-e-B-2026.pdf"
    )
    if not pdf.is_file():
        return
    centers = parse_ecocentri(pdf.read_bytes(), "Mozzecane")
    assert len(centers) == 1
    center = centers[0]
    assert center["name"] == "Ecocentro Mozzecane"
    winter, summer = center["seasons"]
    assert winter["label"] == "Ottobre – Maggio"
    assert winter["months"] == [10, 11, 12, 1, 2, 3, 4, 5]
    assert winter["days"]["martedi"] == [["14:00", "17:00"]]
    assert winter["days"]["sabato"] == [
        ["09:00", "12:00"], ["14:00", "17:00"]
    ]
    assert summer["label"] == "Giugno – Settembre"
    assert summer["days"]["giovedi"] == [["15:30", "18:30"]]
    assert any("festività" in note for note in center["notes"])
    assert parse_ecocentri(b"not a pdf", "Mozzecane") == []
