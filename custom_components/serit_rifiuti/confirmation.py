"""Conferma bidone fuori/ritirato: logica pura, testabile fuori da HA.

Lo stato e' per raccolta (data del ritiro) e persistito dal coordinator
in uno Store dedicato. Stati:

- ``da_confermare``: il bidone va portato fuori (sera prima / mattina);
- ``fuori``: confermato fuori, va ritirato dopo il ritiro;
- ``rientrato``: ciclo concluso;
- ``nessuna_raccolta``: nessuna raccolta nella finestra attiva
  (oggi/domani, piu' i giorni di grazia per il ritiro).

Reset automatico: una raccolta passata mai confermata si azzera il
giorno dopo; un bidone confermato fuori ma mai ritirato resta da
ritirare per ``reset_days`` giorni dopo il ritiro, poi si azzera da
solo (cosi' un ritiro dimenticato non blocca i cicli successivi).
"""

from __future__ import annotations

import copy
import datetime
from collections.abc import Mapping
from typing import Any

try:  # dentro il package HA
    from .const import DEFAULT_BIN_OUT_TYPES, DEFAULT_BIN_RETURN_TYPES, TYPE_ICONS
except ImportError:  # caricamento standalone nei test
    from const import DEFAULT_BIN_OUT_TYPES, DEFAULT_BIN_RETURN_TYPES, TYPE_ICONS  # type: ignore[no-redef]

STATUS_DA_CONFERMARE = "da_confermare"
STATUS_FUORI = "fuori"
STATUS_RIENTRATO = "rientrato"
STATUS_NESSUNA = "nessuna_raccolta"

AZIONE_PORTA_FUORI = "porta_fuori"
AZIONE_RIPORTA_DENTRO = "riporta_dentro"
AZIONE_NESSUNA = "nessuna"

NOTIFICATION_ACTION_PREFIX = "SERIT_RIFIUTI_BIN"

DEFAULT_RESET_DAYS = 2
HISTORY_DAYS = 30

# Finestra di recupero la mattina del ritiro: se il promemoria serale
# non e' partito (HA spento), avvisa una volta in questa fascia.
MORNING_CATCHUP_START = datetime.time(5, 0)
MORNING_CATCHUP_END = datetime.time(13, 0)

_WEEKDAYS_IT = (
    "lunedì",
    "martedì",
    "mercoledì",
    "giovedì",
    "venerdì",
    "sabato",
    "domenica",
)

Records = dict[str, dict[str, Any]]
Collections = Mapping[datetime.date, list[str]]


def notification_tag(entry_id: str, date: datetime.date, direction: str) -> str:
    """Tag Companion stabile: stessa notifica su tutti i telefoni."""
    return f"serit_rifiuti_{entry_id}_{direction}_{date.isoformat()}"


def notification_action(entry_id: str, date: datetime.date, direction: str) -> str:
    """Azione Companion con entry, direzione e data raccolta."""
    return f"{NOTIFICATION_ACTION_PREFIX}|{entry_id}|{direction}|{date.isoformat()}"


def parse_notification_action(value: Any) -> tuple[str, str, datetime.date] | None:
    """Decodifica un'azione notifica; None se non è nostra/valida."""
    parts = str(value or "").split("|")
    if len(parts) != 4 or parts[0] != NOTIFICATION_ACTION_PREFIX:
        return None
    entry_id, direction, raw_date = parts[1], parts[2], parts[3]
    if not entry_id or direction not in ("fuori", "rientro", "pannolini"):
        return None
    try:
        date = datetime.date.fromisoformat(raw_date)
    except ValueError:
        return None
    return entry_id, direction, date


def normalize_bin_types(
    bin_types: Any, default: list[str] | None = None
) -> list[str]:
    """Tipi da configurazione; None = default della direzione.

    Una lista vuota salvata resta vuota (nessuna conferma richiesta);
    valori sconosciuti/duplicati vengono scartati.
    """
    if bin_types is None:
        return list(DEFAULT_BIN_RETURN_TYPES if default is None else default)
    result: list[str] = []
    for item in bin_types or []:
        value = str(item).strip().lower()
        if value and value not in result:
            result.append(value)
    return result


def bin_types_on(
    collections: Collections, date: datetime.date, bin_types: Any
) -> list[str]:
    """Sottoinsieme dei tipi raccolti quel giorno che richiede il bidone."""
    allowed = set(normalize_bin_types(bin_types))
    return [t for t in collections.get(date, []) if t in allowed]


def _has_bin(collections: Collections, date: datetime.date, bin_types: Any) -> bool:
    return bool(bin_types_on(collections, date, bin_types))


# -- pannolini (opzionali, spenti di default) -------------------------
# Il sacco pannolini si conferisce insieme a una raccolta ammessa
# scelta dall'utente (le regole cambiano da comune a comune: nessuna
# raccolta preselezionata nel codice). Conferma separata dai bidoni,
# nessun ritiro da confermare. Lo stato vive nello stesso record per
# data (chiavi pannolini_*) cosi' store e reset restano unici.

DIAPERS_DA_CONFERMARE = "da_confermare"
DIAPERS_FUORI = "fuori"
DIAPERS_NESSUNA = "nessuna_raccolta"


def normalize_diapers_types(types: Any) -> list[str]:
    """Raccolte ammesse per i pannolini; assente/vuota = nessuna."""
    if types is None:
        return []
    return normalize_bin_types(types, [])


def diapers_allowed_on(
    collections: Collections, date: datetime.date, diapers_types: Any
) -> bool:
    """True se quel giorno passa una raccolta ammessa per i pannolini."""
    allowed = set(normalize_diapers_types(diapers_types))
    return bool(allowed.intersection(collections.get(date, [])))


def diapers_status_of(records: Records, date: datetime.date) -> str:
    record = records.get(date.isoformat()) or {}
    if record.get("pannolini_stato") == DIAPERS_FUORI:
        return DIAPERS_FUORI
    return DIAPERS_DA_CONFERMARE


def diapers_state(
    records: Records,
    collections: Collections,
    today: datetime.date,
    *,
    enabled: bool = False,
    diapers_types: Any = None,
    confirm_enabled: bool = True,
    note: str = "",
) -> dict[str, Any]:
    """Stato pannolini per card/sensore: domani e' il giorno rilevante.

    La riga in card appare solo se domani passa una raccolta ammessa;
    oggi conta solo se gia' confermato (nessun promemoria di ritiro).
    """
    types = normalize_diapers_types(diapers_types)
    tomorrow = today + datetime.timedelta(days=1)
    tomorrow_allowed = bool(enabled) and diapers_allowed_on(
        collections, tomorrow, types
    )
    today_allowed = bool(enabled) and diapers_allowed_on(
        collections, today, types
    )
    date = tomorrow if tomorrow_allowed else (today if today_allowed else None)
    status = DIAPERS_NESSUNA
    if date is not None:
        status = diapers_status_of(records, date)
    record = records.get(date.isoformat(), {}) if date else {}
    return {
        "attivi": bool(enabled),
        "raccolte_ammesse": types,
        "nota": str(note or "").strip(),
        "conferma": bool(confirm_enabled),
        "domani": tomorrow_allowed,
        "oggi": today_allowed,
        "data": date,
        "stato": status,
        "fuori_il": record.get("pannolini_fuori_il"),
    }


def _diapers_target(
    records: Records,
    collections: Collections,
    today: datetime.date,
    diapers_types: Any,
) -> datetime.date | None:
    for date in (today + datetime.timedelta(days=1), today):
        if diapers_allowed_on(collections, date, diapers_types):
            return date
    return None


def apply_diapers_out(
    records: Records,
    collections: Collections,
    today: datetime.date,
    now_iso: str,
    diapers_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Segna fuori i pannolini per domani (o oggi); idempotente."""
    target = _diapers_target(records, collections, today, diapers_types)
    if target is None:
        return records, None
    new = copy.deepcopy(records)
    record = new.setdefault(target.isoformat(), {})
    record["pannolini_stato"] = DIAPERS_FUORI
    record.setdefault("pannolini_fuori_il", now_iso)
    return new, target


def apply_diapers_out_on_date(
    records: Records,
    collections: Collections,
    date: datetime.date,
    today: datetime.date,
    now_iso: str,
    diapers_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Conferma pannolini solo per la raccolta indicata dalla notifica."""
    if date not in (today, today + datetime.timedelta(days=1)):
        return records, None
    if not diapers_allowed_on(collections, date, diapers_types):
        return records, None
    new = copy.deepcopy(records)
    record = new.setdefault(date.isoformat(), {})
    record["pannolini_stato"] = DIAPERS_FUORI
    record.setdefault("pannolini_fuori_il", now_iso)
    return new, date


def apply_diapers_cancel(
    records: Records,
    collections: Collections,
    today: datetime.date,
    diapers_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Annulla la conferma pannolini (torna da confermare)."""
    target = _diapers_target(records, collections, today, diapers_types)
    if target is None:
        return records, None
    record = records.get(target.isoformat()) or {}
    if record.get("pannolini_stato") != DIAPERS_FUORI:
        return records, None
    new = copy.deepcopy(records)
    new_record = new.get(target.isoformat(), {})
    new_record.pop("pannolini_stato", None)
    new_record.pop("pannolini_fuori_il", None)
    if not new_record:
        new.pop(target.isoformat(), None)
    return new, target


def _resolve_types(
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[list[str], list[str]]:
    """Liste fuori/ritiro; ``bin_types`` legacy vale per entrambe."""
    if bin_types is not None:
        legacy = normalize_bin_types(bin_types)
        return (
            legacy if out_types is None else normalize_bin_types(out_types, DEFAULT_BIN_OUT_TYPES),
            legacy if return_types is None else normalize_bin_types(return_types, DEFAULT_BIN_RETURN_TYPES),
        )
    return (
        normalize_bin_types(out_types, DEFAULT_BIN_OUT_TYPES),
        normalize_bin_types(return_types, DEFAULT_BIN_RETURN_TYPES),
    )


def status_of(records: Records, date: datetime.date) -> str:
    record = records.get(date.isoformat()) or {}
    status = record.get("stato")
    if status in (STATUS_FUORI, STATUS_RIENTRATO):
        return status
    return STATUS_DA_CONFERMARE


def _next_collection(
    collections: Collections, from_date: datetime.date
) -> tuple[datetime.date, list[str]] | None:
    for date in sorted(collections):
        if date >= from_date and collections[date]:
            return date, list(collections[date])
    return None


def relevant_state(
    records: Records,
    collections: Collections,
    today: datetime.date,
    reset_days: int = DEFAULT_RESET_DAYS,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> dict[str, Any]:
    """Stato corrente e azione richiesta, con liste fuori/ritiro separate.

    Priorita': ritiro in ritardo, raccolta di oggi con ritiro non
    concluso, raccolta di domani da portare fuori, raccolta di oggi
    solo-fuori non confermata/conclusa. Un tipo solo-fuori (sacchetto)
    confermato non genera mai azione di ritiro.
    """
    out_list, return_list = _resolve_types(bin_types, out_types, return_types)
    tomorrow = today + datetime.timedelta(days=1)
    nxt = _next_collection(collections, tomorrow)
    result: dict[str, Any] = {
        "stato": STATUS_NESSUNA,
        "data": None,
        "rifiuti": [],
        "rifiuti_fuori": [],
        "rifiuti_rientro": [],
        "rifiuti_ritiro": [],
        "rifiuti_bidone": [],
        "tipi_fuori": out_list,
        "tipi_rientro": return_list,
        "tipi_ritiro": return_list,
        "tipi_bidone": return_list,
        "azione": AZIONE_NESSUNA,
        "prossima_data": nxt[0] if nxt else None,
        "prossima_rifiuti": nxt[1] if nxt else [],
        "prossima_rifiuti_fuori": (
            bin_types_on(collections, nxt[0], out_list) if nxt else []
        ),
        "prossima_rifiuti_rientro": (
            bin_types_on(collections, nxt[0], return_list) if nxt else []
        ),
        "prossima_rifiuti_bidone": (
            bin_types_on(collections, nxt[0], return_list) if nxt else []
        ),
    }
    # Alias con la terminologia corrente (ritiro): le chiavi
    # *_rientro restano per compatibilità con automazioni esistenti.
    result["prossima_rifiuti_ritiro"] = result["prossima_rifiuti_rientro"]

    def fill(date: datetime.date) -> dict[str, Any]:
        status = status_of(records, date)
        fuori = bin_types_on(collections, date, out_list)
        ritiro = bin_types_on(collections, date, return_list)
        if status == STATUS_FUORI and ritiro:
            azione = AZIONE_RIPORTA_DENTRO
            rilevanti = ritiro
        elif status == STATUS_DA_CONFERMARE and fuori:
            azione = AZIONE_PORTA_FUORI
            rilevanti = fuori
        else:
            azione = AZIONE_NESSUNA
            rilevanti = ritiro or fuori
        result.update(
            stato=status,
            data=date,
            rifiuti=list(collections.get(date, [])),
            rifiuti_fuori=fuori,
            rifiuti_rientro=ritiro,
            rifiuti_ritiro=ritiro,
            rifiuti_bidone=rilevanti,
            azione=azione,
        )
        return result

    # 1) Ritiro in ritardo: solo tipi con ritiro, entro grazia.
    for offset in range(reset_days, 0, -1):
        date = today - datetime.timedelta(days=offset)
        if _has_bin(collections, date, return_list) and status_of(records, date) == STATUS_FUORI:
            return fill(date)
    # 2) Oggi con ritiro non concluso (da portare fuori o da ritirare).
    if _has_bin(collections, today, return_list) and status_of(records, today) != STATUS_RIENTRATO:
        return fill(today)
    # 3) Domani da portare fuori.
    if _has_bin(collections, tomorrow, out_list):
        return fill(tomorrow)
    # 4) Oggi solo-fuori non confermato, oppure ciclo concluso/ritirato.
    if _has_bin(collections, today, out_list) or _has_bin(collections, today, return_list):
        return fill(today)
    return result


def apply_out(
    records: Records,
    collections: Collections,
    today: datetime.date,
    now_iso: str,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Segna fuori la prossima raccolta non conclusa (da oggi in poi)."""
    out_list, _return_list = _resolve_types(bin_types, out_types, return_types)
    # Prima la raccolta da confermare di oggi/domani (anche se quella
    # di oggi e' gia' fuori solo-fuori), poi idempotenza su oggi/domani
    # gia' fuori, infine la prossima futura da confermare.
    tomorrow = today + datetime.timedelta(days=1)
    candidates = [
        date
        for date in sorted(collections)
        if date >= today and _has_bin(collections, date, out_list)
    ]
    target = next(
        (
            date
            for date in candidates
            if date <= tomorrow
            and status_of(records, date) == STATUS_DA_CONFERMARE
        ),
        None,
    )
    if target is None:
        target = next(
            (
                date
                for date in candidates
                if date <= tomorrow
                and status_of(records, date) == STATUS_FUORI
            ),
            None,
        )
    if target is None:
        target = next(
            (
                date
                for date in candidates
                if status_of(records, date) == STATUS_DA_CONFERMARE
            ),
            None,
        )
    if target is None:
        return records, None
    new = copy.deepcopy(records)
    record = new.setdefault(target.isoformat(), {})
    record["stato"] = STATUS_FUORI
    record.setdefault("fuori_il", now_iso)
    record.pop("rientrato_il", None)
    record.pop("promemoria_rientro_inviato_il", None)
    return new, target


def apply_in(
    records: Records,
    collections: Collections,
    today: datetime.date,
    now_iso: str,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Segna ritirato: solo raccolte con tipi da ritirare."""
    _out_list, return_list = _resolve_types(bin_types, out_types, return_types)
    target = None
    for date in sorted(collections):
        if (
            date <= today
            and _has_bin(collections, date, return_list)
            and status_of(records, date) == STATUS_FUORI
        ):
            target = date
            break
    if target is None and _has_bin(collections, today, return_list):
        # Bidone fuori senza conferma: il ritiro chiude comunque il ciclo.
        if status_of(records, today) == STATUS_RIENTRATO:
            return records, None
        target = today
    if target is None:
        return records, None
    new = copy.deepcopy(records)
    record = new.setdefault(target.isoformat(), {})
    record["stato"] = STATUS_RIENTRATO
    record["rientrato_il"] = now_iso
    return new, target


def apply_out_on_date(
    records: Records,
    collections: Collections,
    date: datetime.date,
    today: datetime.date,
    now_iso: str,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Segna fuori solo la raccolta indicata dall'azione notifica.

    Una notifica vecchia non deve confermare la raccolta successiva:
    accetta oggi/domani, tipi configurati e stato non già ritirato.
    """
    out_list, _return_list = _resolve_types(bin_types, out_types, return_types)
    if date not in (today, today + datetime.timedelta(days=1)):
        return records, None
    if not _has_bin(collections, date, out_list):
        return records, None
    if status_of(records, date) == STATUS_RIENTRATO:
        return records, None
    new = copy.deepcopy(records)
    record = new.setdefault(date.isoformat(), {})
    record["stato"] = STATUS_FUORI
    record.setdefault("fuori_il", now_iso)
    record.pop("rientrato_il", None)
    record.pop("promemoria_rientro_inviato_il", None)
    return new, date


def apply_in_on_date(
    records: Records,
    collections: Collections,
    date: datetime.date,
    today: datetime.date,
    now_iso: str,
    reset_days: int = DEFAULT_RESET_DAYS,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Segna ritirato solo la raccolta indicata dall'azione notifica."""
    _out_list, return_list = _resolve_types(bin_types, out_types, return_types)
    if date > today or date < today - datetime.timedelta(days=reset_days):
        return records, None
    if not _has_bin(collections, date, return_list):
        return records, None
    if status_of(records, date) == STATUS_RIENTRATO:
        return records, date
    new = copy.deepcopy(records)
    record = new.setdefault(date.isoformat(), {})
    record["stato"] = STATUS_RIENTRATO
    record["rientrato_il"] = now_iso
    return new, date


def apply_cancel(
    records: Records,
    collections: Collections,
    today: datetime.date,
    reset_days: int = DEFAULT_RESET_DAYS,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
) -> tuple[Records, datetime.date | None]:
    """Annulla la conferma della raccolta corrente (torna da confermare)."""
    state = relevant_state(
        records, collections, today, reset_days, bin_types, out_types, return_types
    )
    date = state["data"]
    if date is None or date.isoformat() not in records:
        return records, None
    new = copy.deepcopy(records)
    del new[date.isoformat()]
    return new, date


def expire_records(
    records: Records,
    today: datetime.date,
    reset_days: int = DEFAULT_RESET_DAYS,
    history_days: int = HISTORY_DAYS,
    collections: Collections | None = None,
    return_types: Any = None,
) -> tuple[Records, bool]:
    """Reset automatico a raccolta conclusa e pulizia storico.

    Restituisce (nuovi record, cambiato).
    """
    new: Records = {}
    for key, record in records.items():
        try:
            date = datetime.date.fromisoformat(key)
        except (TypeError, ValueError):
            continue
        if not isinstance(record, dict):
            continue
        if date < today - datetime.timedelta(days=history_days):
            continue
        status = record.get("stato")
        if status not in (STATUS_FUORI, STATUS_RIENTRATO):
            # Solo promemoria inviati, mai confermato: conclusa la
            # raccolta, il ciclo si azzera.
            if date < today:
                continue
        elif status == STATUS_FUORI and date < today:
            # Solo-fuori (sacchetto): il giorno dopo non resta nulla
            # da ritirare, reset immediato. Con ritiro: grazia.
            if collections and not _has_bin(
                collections, date, _resolve_types(None, None, return_types)[1]
            ):
                continue
            if date < today - datetime.timedelta(days=reset_days):
                continue
        if date < today:
            # Pannolini: nessun ritiro, lo stato non sopravvive alla
            # raccolta anche se il record bidone resta in grazia.
            record = {
                k: v for k, v in record.items()
                if not k.startswith("pannolini_")
                and k != "promemoria_pannolini_inviato_il"
            }
            if not record:
                continue
        new[key] = record
    return new, new != records


def reminders_due(
    records: Records,
    collections: Collections,
    now: datetime.datetime,
    *,
    out_enabled: bool,
    out_time: datetime.time,
    in_enabled: bool,
    in_time: datetime.time,
    reset_days: int = DEFAULT_RESET_DAYS,
    bin_types: Any = None,
    out_types: Any = None,
    return_types: Any = None,
    diapers_enabled: bool = False,
    diapers_types: Any = None,
    diapers_confirm_enabled: bool = True,
) -> list[dict[str, Any]]:
    """Promemoria da inviare ora (fuori non confermato / da ritirare).

    Ogni promemoria parte una sola volta per raccolta (fuori) o una
    volta al giorno (ritiro, finche' resta fuori entro la grazia):
    i flag di invio stanno nei record e li segna mark_reminder_sent
    solo dopo un invio riuscito.
    """
    out_list, return_list = _resolve_types(bin_types, out_types, return_types)
    today = now.date()
    due: list[dict[str, Any]] = []

    if out_enabled:
        tomorrow = today + datetime.timedelta(days=1)
        for date in (today, tomorrow):
            types = bin_types_on(collections, date, out_list)
            bin_due = bool(types) and status_of(records, date) == STATUS_DA_CONFERMARE
            # Pannolini: promemoria anche se i bidoni sono gia' fuori,
            # solo con conferma separata attiva e non ancora confermati.
            diapers_due = bool(
                diapers_enabled
                and diapers_confirm_enabled
                and diapers_allowed_on(collections, date, diapers_types)
                and diapers_status_of(records, date) == DIAPERS_DA_CONFERMARE
            )
            if not bin_due and not diapers_due:
                continue
            record = records.get(date.isoformat()) or {}
            if bin_due and record.get("promemoria_fuori_inviato_il"):
                bin_due = False
            if diapers_due and record.get("promemoria_pannolini_inviato_il"):
                diapers_due = False
            if not bin_due and not diapers_due:
                continue
            in_window = (
                date == tomorrow and now.time() >= out_time
            ) or (
                date == today
                and MORNING_CATCHUP_START <= now.time() < MORNING_CATCHUP_END
            )
            if in_window:
                due.append({
                    "tipo": "fuori",
                    "data": date,
                    "rifiuti": list(types) if bin_due else [],
                    "pannolini": diapers_due,
                })

    if in_enabled and now.time() >= in_time:
        for offset in range(reset_days, -1, -1):
            date = today - datetime.timedelta(days=offset)
            types = bin_types_on(collections, date, return_list)
            if not types or status_of(records, date) != STATUS_FUORI:
                continue
            record = records.get(date.isoformat()) or {}
            if record.get("promemoria_rientro_inviato_il") == today.isoformat():
                continue
            # Un solo promemoria di ritiro alla volta: il piu' vecchio.
            due.append({"tipo": "rientro", "data": date, "rifiuti": list(types), "pannolini": False})
            break

    return due


def mark_reminder_sent(
    records: Records,
    tipo: str,
    date: datetime.date,
    today: datetime.date,
    *,
    rifiuti: Any = None,
    pannolini: bool = False,
) -> Records:
    new = copy.deepcopy(records)
    record = new.setdefault(date.isoformat(), {})
    record.setdefault("stato", STATUS_DA_CONFERMARE)
    if tipo == "fuori":
        # Segna solo le parti davvero incluse nel promemoria: un
        # promemoria solo-pannolini non brucia quello dei bidoni.
        if rifiuti is None or list(rifiuti):
            record["promemoria_fuori_inviato_il"] = today.isoformat()
        if pannolini:
            record["promemoria_pannolini_inviato_il"] = today.isoformat()
    else:
        record["promemoria_rientro_inviato_il"] = today.isoformat()
    return new


def _elenco(types: list[str]) -> str:
    return " ".join(
        f"{TYPE_ICONS.get(t, '🗑️')} {t.capitalize()}" for t in types
    )


def _quando(date: datetime.date, today: datetime.date) -> str:
    if date == today:
        return "oggi"
    if date == today + datetime.timedelta(days=1):
        return "domani"
    if date == today - datetime.timedelta(days=1):
        return "ieri"
    return f"{_WEEKDAYS_IT[date.weekday()]} {date.day}/{date.month}"


def build_bin_reminder(
    tipo: str,
    date: datetime.date,
    types: list[str],
    place: str,
    today: datetime.date,
    *,
    pannolini: bool = False,
    pannolini_nota: str = "",
) -> tuple[str, str]:
    """Titolo e messaggio del promemoria bidone non confermato."""
    elenco = _elenco(types)
    quando = _quando(date, today)
    if tipo == "fuori":
        title = "⚠️ Raccolta non confermata fuori"
        if types and date == today:
            message = (
                f"Raccolta oggi ({place}): non risulta confermato "
                f"fuori. Porta fuori: {elenco}"
            )
        elif types:
            message = (
                f"Raccolta {quando} ({place}): non risulta ancora "
                f"fuori. Porta fuori: {elenco}"
            )
        else:
            message = f"Raccolta {quando} ({place}): manca una conferma."
        if pannolini:
            message += "\n👶 Pannolini"
            note = str(pannolini_nota or "").strip()
            if note:
                message += f" — {note}"
    else:
        title = "⚠️ Bidone da ritirare"
        message = (
            f"Il bidone della raccolta di {quando} ({place}) risulta "
            f"ancora fuori: ritiralo. {elenco}"
        )
    return title, message
