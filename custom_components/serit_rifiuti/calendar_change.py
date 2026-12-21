"""Rilevamento cambiamenti del PDF ufficiale, logica pura fuori da HA.

Il confronto avviene solo sulle date presenti in entrambi i calendari
(vecchia cache e nuovo PDF) e non ancora trascorse, per la sola zona
configurata:

- primo download (nessuna cache): nessun confronto, nessun avviso;
- nuovo anno: i mesi oltre l'anteprima di gennaio già in cache sono
  date nuove, non "cambiamenti"; conta solo se gennaio differisce
  dall'anteprima pubblicata nel PDF dell'anno precedente;
- PDF rigenerato con logo/contatti/metadati diversi ma stesse
  raccolte: nessuna differenza, nessun avviso (niente falsi positivi);
- revisioni nel passato: ignorate, non cambiano cosa portare fuori.
"""

from __future__ import annotations

import datetime
import hashlib
import json
from typing import Any

try:  # dentro il package HA
    from .const import TYPE_ICONS, TYPE_MAP, WASTE_TYPES
except ImportError:  # caricamento standalone nei test
    from const import TYPE_ICONS, TYPE_MAP, WASTE_TYPES  # type: ignore[no-redef]

# Etichetta dei calendari a zona singola (vedi parser.ZONA_UNICA);
# duplicata qui per non importare pdfplumber nella logica pura.
ZONA_UNICA = "UNICA"

# Righe mostrate nella notifica sul telefono; l'elenco completo (con
# tetto di sicurezza) va nella notifica persistente in Home Assistant.
PHONE_MAX_LINES = 8
FULL_MAX_LINES = 60

_GIORNI = ("lun", "mar", "mer", "gio", "ven", "sab", "dom")
_MESI = (
    "gen", "feb", "mar", "apr", "mag", "giu",
    "lug", "ago", "set", "ott", "nov", "dic",
)


def normalized_types(raw: Any) -> list[str]:
    """Tipi esposti all'utente, come in coordinator.collections_on.

    "PLASTICA E LATTINE" resta una sola raccolta ("plastica"): se il
    nuovo PDF aggiunge o toglie solo la parola LATTINE non è un
    cambiamento di raccolta. Ordine stabile di presentazione, così
    un diverso ordine di stampa non genera differenze.
    """
    types: list[str] = []
    for item in raw or []:
        mapped = TYPE_MAP.get(str(item).upper(), str(item).lower())
        if mapped == "lattine" and "plastica" in types:
            continue
        if mapped not in types:
            types.append(mapped)
    order = {name: index for index, name in enumerate(WASTE_TYPES)}
    return sorted(types, key=lambda name: (order.get(name, len(order)), name))


def _zone_types(entry: Any, zona: str) -> list[str] | None:
    """Tipi della zona in un giorno parsato; None se zona assente."""
    if not isinstance(entry, dict):
        return None
    if zona in entry:
        return normalized_types(entry.get(zona))
    if ZONA_UNICA in entry:
        return normalized_types(entry.get(ZONA_UNICA))
    return None


def diff_calendar_days(
    old_days: dict[str, Any] | None,
    new_days: dict[str, Any] | None,
    zona: str,
    today: datetime.date,
) -> list[dict[str, Any]]:
    """Differenze future tra cache e nuovo PDF, per la zona scelta.

    Restituisce [{"data": "2027-01-04", "prima": [...], "ora": [...]}]
    in ordine di data. Vuoto se non c'è una base di confronto (primo
    download/cache assente) o se le raccolte future coincidono.
    """
    if not old_days or not new_days:
        return []
    changes: list[dict[str, Any]] = []
    for iso in sorted(set(old_days) & set(new_days)):
        try:
            date = datetime.date.fromisoformat(iso)
        except ValueError:
            continue
        if date < today:
            continue
        before = _zone_types(old_days.get(iso), zona)
        after = _zone_types(new_days.get(iso), zona)
        if before is None or after is None:
            # Zona non presente in uno dei due calendari: non è una
            # base affidabile per dichiarare un cambiamento.
            continue
        if before != after:
            changes.append({"data": iso, "prima": before, "ora": after})
    return changes


def merge_changes(
    pending: list[dict[str, Any]], new: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Unisce differenze non ancora notificate con quelle nuove.

    Per ogni data resta il "prima" più vecchio e l'"ora" più recente;
    se il PDF torna com'era, la data sparisce dall'avviso.
    """
    by_date: dict[str, dict[str, Any]] = {}
    for change in [*pending, *new]:
        date = change["data"]
        if date in by_date:
            by_date[date]["ora"] = list(change["ora"])
        else:
            by_date[date] = {
                "data": date,
                "prima": list(change["prima"]),
                "ora": list(change["ora"]),
            }
    return [
        by_date[date]
        for date in sorted(by_date)
        if by_date[date]["prima"] != by_date[date]["ora"]
    ]


def change_fingerprint(changes: list[dict[str, Any]]) -> str:
    """Identificativo stabile dell'insieme di differenze (tag/id)."""
    payload = json.dumps(changes, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:12]


def _format_types(types: list[str]) -> str:
    if not types:
        return "nessun ritiro"
    return " + ".join(
        f"{TYPE_ICONS.get(t, '🗑️')} {t.capitalize()}" for t in types
    )


def _format_date(iso: str) -> str:
    date = datetime.date.fromisoformat(iso)
    return (
        f"{_GIORNI[date.weekday()]} {date.day} "
        f"{_MESI[date.month - 1]} {date.year}"
    )


def _change_lines(changes: list[dict[str, Any]], limit: int) -> list[str]:
    lines = [
        f"• {_format_date(change['data'])}: "
        f"{_format_types(change['prima'])} → {_format_types(change['ora'])}"
        for change in changes[:limit]
    ]
    extra = len(changes) - limit
    if extra > 0:
        lines.append(f"• …e altre {extra} date modificate")
    return lines


def build_calendar_change_notification(
    place: str,
    changes: list[dict[str, Any]],
    source_url: str | None = None,
    ecocentro_changes: list[str] | None = None,
) -> tuple[str, str, str]:
    """(titolo, messaggio telefono, messaggio completo per HA)."""
    title = "♻️ Calendario rifiuti aggiornato"
    count = len(changes)
    noun = "data modificata" if count == 1 else "date modificate"
    intro = (
        f"Il PDF ufficiale di {place} è cambiato: "
        f"{count} {noun} da oggi in poi."
        if changes else
        f"Gli orari ecocentro nel PDF ufficiale di {place} sono cambiati."
    )
    eco = list(ecocentro_changes or [])
    phone = "\n".join([
        intro, *_change_lines(changes, PHONE_MAX_LINES), *eco[:3],
    ])
    full_lines = [
        intro, "", *_change_lines(changes, FULL_MAX_LINES), *eco,
    ]
    if source_url:
        full_lines += ["", f"PDF ufficiale: {source_url}"]
    return title, phone, "\n".join(full_lines)
