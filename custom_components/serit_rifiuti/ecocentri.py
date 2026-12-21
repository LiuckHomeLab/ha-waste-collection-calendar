"""Orari ecocentro dal PDF calendario e fallback manuale.

Il parser automatico riconosce solo tabelle complete lunedi-domenica
con una colonna orari oppure due colonne stagionali intestate da
intervalli di mesi (template standard Gespa/Serit, verificato su
Mozzecane 2026). Se la struttura e' ambigua restituisce []: nessun
orario viene dedotto. Il manuale vince sempre sull'automatico.
"""

from __future__ import annotations

import io
import re
import unicodedata
from typing import Any

import pdfplumber

WEEKDAYS = (
    "lunedi", "martedi", "mercoledi", "giovedi",
    "venerdi", "sabato", "domenica",
)
WEEKDAY_LABELS = (
    "Lunedì", "Martedì", "Mercoledì", "Giovedì",
    "Venerdì", "Sabato", "Domenica",
)
MONTHS = (
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)
_TIME_RANGE = re.compile(
    r"^(\d{1,2})[.:](\d{2})\s*[-–—]\s*(\d{1,2})[.:](\d{2})$"
)


def _plain(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return text.lower().strip(" .,;:()")


def _slot(token: str) -> list[str] | None:
    match = _TIME_RANGE.match(str(token).strip())
    if not match:
        return None
    h1, m1, h2, m2 = (int(x) for x in match.groups())
    if h1 > 23 or h2 > 24 or m1 > 59 or m2 > 59:
        return None
    if (h2, m2) <= (h1, m1):
        return None
    return [f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}"]


def _months_between(start: int, end: int) -> list[int]:
    months = []
    month = start
    while True:
        months.append(month)
        if month == end:
            return months
        month = month % 12 + 1


def _season(label: str, months: list[int], days: dict[str, list]) -> dict:
    return {"label": label, "months": months, "days": days}


def _valid_center(center: dict[str, Any]) -> bool:
    seasons = center.get("seasons") or []
    if not seasons:
        return False
    seen_months: list[int] = []
    any_open = False
    for season in seasons:
        months = season.get("months") or []
        if not months or any(m < 1 or m > 12 for m in months):
            return False
        seen_months.extend(months)
        days = season.get("days") or {}
        if set(days) != set(WEEKDAYS):
            return False
        for slots in days.values():
            if not isinstance(slots, list):
                return False
            for slot in slots:
                if _slot(f"{slot[0]}-{slot[1]}") is None:
                    return False
                any_open = True
    return any_open and len(seen_months) == len(set(seen_months))


def _lines(words: list[dict], max_x: float) -> list[tuple[float, str]]:
    grouped: dict[int, list[dict]] = {}
    for word in words:
        if word["x0"] < max_x:
            grouped.setdefault(round(word["top"]), []).append(word)
    lines = []
    for top, items in sorted(grouped.items()):
        items.sort(key=lambda w: w["x0"])
        lines.append((float(top), " ".join(w["text"] for w in items)))
    return lines


def _table_center(
    words: list[dict], rows: list[dict], page_width: float, comune: str
) -> dict[str, Any] | None:
    """Centro da una sequenza completa lunedi-domenica, se inequivoca."""
    max_x = page_width * 0.62
    row_tokens: list[list[dict]] = []
    for idx, row in enumerate(rows):
        y_top = row["top"] - 2
        y_bottom = (
            rows[idx + 1]["top"] - 2
            if idx + 1 < len(rows)
            else row["top"] + 8
        )
        tokens = []
        for word in words:
            if not (y_top <= word["top"] < y_bottom):
                continue
            if word["x0"] <= row["x1"] + 10 or word["x1"] > max_x:
                continue
            if _plain(word["text"]) == "chiuso" or _slot(word["text"]):
                tokens.append(word)
        if not tokens:
            return None
        row_tokens.append(tokens)

    centers: list[float] = []
    for tokens in row_tokens:
        for token in tokens:
            center = (token["x0"] + token["x1"]) / 2
            if not any(abs(center - known) <= 35 for known in centers):
                centers.append(center)
    centers.sort()
    if len(centers) not in (1, 2):
        return None

    columns: list[dict[str, list]] = [
        {day: [] for day in WEEKDAYS} for _ in centers
    ]
    for day, tokens in zip(WEEKDAYS, row_tokens):
        by_column: dict[int, list[dict]] = {}
        for token in tokens:
            center = (token["x0"] + token["x1"]) / 2
            column = min(
                range(len(centers)), key=lambda i: abs(centers[i] - center)
            )
            by_column.setdefault(column, []).append(token)
        if set(by_column) != set(range(len(centers))):
            return None
        for column, items in by_column.items():
            closed = [_plain(w["text"]) == "chiuso" for w in items]
            if any(closed):
                if not all(closed) or len(items) != 1:
                    return None
                continue
            slots = [_slot(w["text"]) for w in sorted(
                items, key=lambda w: w["top"])]
            if any(slot is None for slot in slots):
                return None
            if slots != sorted(slots):
                return None
            columns[column][day] = slots

    # Intestazioni stagionali sopra la tabella.
    header_words = [
        w for w in words
        if rows[0]["top"] - 60 <= w["top"] < rows[0]["top"] - 4
        and w["x0"] > rows[0]["x1"]
        and w["x1"] <= max_x
    ]
    month_words = [
        w for w in sorted(header_words, key=lambda w: (w["x0"], w["top"]))
        if _plain(w["text"]) in MONTHS
    ]
    seasons = []
    if len(centers) == 2:
        if len(month_words) < 4:
            return None
        # Ordina per colonna: i due mesi di ciascuna intestazione.
        pairs = []
        for center in centers:
            near = [
                w for w in month_words
                if abs((w["x0"] + w["x1"]) / 2 - center) <= 70
            ]
            near.sort(key=lambda w: w["top"])
            if len(near) != 2:
                return None
            pairs.append(near)
        for near, days in zip(pairs, columns):
            start = MONTHS.index(_plain(near[0]["text"])) + 1
            end = MONTHS.index(_plain(near[1]["text"])) + 1
            label = (
                f"{MONTHS[start - 1].capitalize()} – "
                f"{MONTHS[end - 1].capitalize()}"
            )
            seasons.append(_season(label, _months_between(start, end), days))
        if sorted(m for s in seasons for m in s["months"]) != list(range(1, 13)):
            return None
    else:
        if len(month_words) >= 2:
            start = MONTHS.index(_plain(month_words[0]["text"])) + 1
            end = MONTHS.index(_plain(month_words[1]["text"])) + 1
            label = (
                f"{MONTHS[start - 1].capitalize()} – "
                f"{MONTHS[end - 1].capitalize()}"
            )
            months = _months_between(start, end)
        else:
            label, months = "Orari", list(range(1, 13))
        seasons.append(_season(label, months, columns[0]))

    # Note sotto la tabella e parentesi sotto il sabato.
    notes: list[str] = []
    saturday_note = " ".join(
        w["text"] for w in sorted(words, key=lambda w: (w["top"], w["x0"]))
        if rows[5]["top"] + 5 < w["top"] < rows[6]["top"] - 2
        and w["x1"] < rows[5]["x1"] + 30
    ).strip()
    if saturday_note:
        notes.append(saturday_note)
    for top, line in _lines(words, max_x):
        if not (rows[6]["top"] + 5 < top < rows[6]["top"] + 60):
            continue
        plain = _plain(line)
        if any(key in plain for key in (
            "centro di raccolta", "festivita", "documento di identita",
            "non domestiche", "utenze domestiche",
        )):
            notes.append(line.strip())
    notes = list(dict.fromkeys(notes))

    name = f"Ecocentro {comune}".strip() if comune else "Ecocentro"
    center = {
        "name": name,
        "address": "",
        "notes": notes,
        "seasons": seasons,
        "source": "pdf",
    }
    return center if _valid_center(center) else None


def parse_ecocentri(data: bytes, comune: str = "") -> list[dict[str, Any]]:
    """Centri riconosciuti con certezza nel PDF; [] se ambiguo/assente."""
    centers: list[dict[str, Any]] = []
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                words = page.extract_words()
                weekdays = [
                    w for w in words
                    if _plain(w["text"]) in WEEKDAYS
                    and w["text"][:1].isupper()
                    and w["x0"] < page.width * 0.35
                ]
                for start in weekdays:
                    if _plain(start["text"]) != WEEKDAYS[0]:
                        continue
                    rows = [start]
                    for day in WEEKDAYS[1:]:
                        candidates = [
                            w for w in weekdays
                            if _plain(w["text"]) == day
                            and abs(w["x0"] - start["x0"]) <= 6
                            and 8 <= w["top"] - rows[-1]["top"] <= 36
                        ]
                        if len(candidates) != 1:
                            rows = []
                            break
                        rows.append(candidates[0])
                    if len(rows) != 7:
                        continue
                    center = _table_center(
                        words, rows, page.width, comune.strip()
                    )
                    if center and center not in centers:
                        centers.append(center)
    except Exception:  # noqa: BLE001 - ecocentro opzionale, mai bloccare
        return []
    return centers


_DAY_ALIASES = {
    "lun": "lunedi", "lunedi": "lunedi",
    "mar": "martedi", "martedi": "martedi",
    "mer": "mercoledi", "mercoledi": "mercoledi",
    "gio": "giovedi", "giovedi": "giovedi",
    "ven": "venerdi", "venerdi": "venerdi",
    "sab": "sabato", "sabato": "sabato",
    "dom": "domenica", "domenica": "domenica",
}


def parse_manual_schedule(text: str) -> dict[str, list]:
    """Orari manuali: 'Mar, Gio 14:00-17:00; Sab 09:00-12:00, 14:00-17:00'."""
    days: dict[str, list] = {day: [] for day in WEEKDAYS}
    groups = [g.strip() for g in str(text or "").split(";") if g.strip()]
    if not groups:
        raise ValueError(
            "Inserisci gli orari, ad esempio: Mar, Gio 14:00-17:00; "
            "Sab 09:00-12:00, 14:00-17:00."
        )
    for group in groups:
        ranges = re.findall(
            r"\d{1,2}[.:]\d{2}\s*[-–—]\s*\d{1,2}[.:]\d{2}", group
        )
        if not ranges:
            raise ValueError(f"Orari non validi in: {group}")
        slots = [_slot(item.replace(" ", "")) for item in ranges]
        if any(slot is None for slot in slots) or slots != sorted(slots):
            raise ValueError(f"Fasce orarie non valide in: {group}")
        day_part = group[:group.index(ranges[0])]
        chosen = []
        for token in re.split(r"[\s,]+", day_part):
            day = _DAY_ALIASES.get(_plain(token))
            if day and day not in chosen:
                chosen.append(day)
        if not chosen:
            raise ValueError(f"Giorni mancanti in: {group}")
        for day in chosen:
            if days[day]:
                raise ValueError(
                    f"{WEEKDAY_LABELS[WEEKDAYS.index(day)]} ripetuto."
                )
            days[day] = slots
    if not any(days.values()):
        raise ValueError("Inserisci almeno una fascia di apertura.")
    return days


def manual_center(
    name: str, address: str, schedule: str, note: str = ""
) -> dict[str, Any]:
    """Centro manuale validato; solleva ValueError con messaggio italiano."""
    center = {
        "name": str(name or "").strip() or "Ecocentro",
        "address": str(address or "").strip(),
        "notes": [str(note).strip()] if str(note or "").strip() else [],
        "seasons": [_season(
            "Orari", list(range(1, 13)), parse_manual_schedule(schedule)
        )],
        "source": "manual",
    }
    if not _valid_center(center):
        raise ValueError("Orari ecocentro manuali non validi.")
    return center


def _center_summary(center: dict[str, Any]) -> str:
    parts = []
    for season in center.get("seasons") or []:
        days = []
        for day, label in zip(WEEKDAYS, WEEKDAY_LABELS):
            slots = (season.get("days") or {}).get(day) or []
            if slots:
                days.append(
                    f"{label[:3]} "
                    + ", ".join(f"{a}–{b}" for a, b in slots)
                )
        parts.append(f"{season.get('label', 'Orari')}: " + "; ".join(days))
    return " · ".join(parts)


def ecocentri_change_lines(
    old: list[dict[str, Any]], new: list[dict[str, Any]]
) -> list[str]:
    """Differenze leggibili vecchio -> nuovo, per l'avviso cambiamenti."""
    if old == new:
        return []
    lines = []
    old_by_name = {c.get("name"): c for c in old or []}
    new_by_name = {c.get("name"): c for c in new or []}
    for name in sorted(set(old_by_name) | set(new_by_name)):
        before, after = old_by_name.get(name), new_by_name.get(name)
        if before == after:
            continue
        if before and after:
            lines.append(
                f"🏭 {name}: {_center_summary(before)} → "
                f"{_center_summary(after)}"
            )
        elif after:
            lines.append(f"🏭 {name}: {_center_summary(after)}")
        else:
            lines.append(f"🏭 {name}: orari non più presenti nel PDF")
    return lines
