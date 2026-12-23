"""API interna Waste Collection Calendar per il widget Habix Home.

Nessun servizio HA né comando websocket nuovo: l'oggetto viene
registrato da ``async_setup_entry`` in ``hass.data[DOMAIN]["phone_api"]``
e usato solo da altre integrazioni Habix nello stesso processo
(Habix Shortcuts lo espone al telefono dopo l'autenticazione del
dispositivo abbinato). Waste resta proprietaria di dati e azioni:
stato, tipi fuori/ritiro, pannolini e conferme vengono dal
coordinator e dalla logica esistente (``confirmation.relevant_state``
e ``coordinator.async_bin_action_on_date``, gli stessi di card,
sensore bidone, pulsanti e azioni notifica). Nessun ecocentro nel
widget, nessun default personale.

Contratto (JSON-serializzabile)::

    {
      "available": bool,      # calendario scaricato/in cache
      "configured": bool,     # entry Waste configurata
      "next": {
        "date": "YYYY-MM-DD" | None,   # raccolta rilevante/prossima
        "label": str,                  # "Oggi"/"Domani"/"giovedì 24 dicembre"
        "types": [{"id", "name", "color", "icon"}],
        "diapers": bool,      # pannolini ammessi per quella raccolta
        "state": "da_mettere_fuori" | "fuori" | "ritirato" | "nessuna",
        "can_mark_out": bool,
        "can_mark_returned": bool,
      },
      "updated_at": str | None,  # ultimo aggiornamento calendario
    }

``next`` è la raccolta rilevante secondo la logica esistente
(ritiro in ritardo, oggi, domani da portare fuori); se nessuna è
attiva è la prossima raccolta futura, con ``can_mark_out`` falso
finché non è la vigilia o il giorno del ritiro. Azioni idempotenti:
ripetere "fuori" da fuori (o "ritirato" da ritirato) ritorna il
riassunto senza toccare gli orari registrati. Un'azione non
coerente (ritirato prima di fuori o prima del giorno di raccolta,
fuori troppo presto o dopo il ritiro, nessuna raccolta) solleva
``ValueError`` con messaggio italiano e non cambia lo stato.
``user_id`` è accettato per il chiamante ma lo stato bidone è di
casa, condiviso come in card e notifiche: non viene registrato.
Segnare fuori dal widget conferma solo i bidoni: la conferma
pannolini resta separata, come in card e notifiche.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
from collections.abc import Callable
from typing import Any

try:  # dentro il package HA
    from .confirmation import (
        STATUS_DA_CONFERMARE,
        STATUS_FUORI,
        STATUS_RIENTRATO,
        status_of,
    )
    from .const import TYPE_COLORS, TYPE_ICONS
except ImportError:  # caricamento standalone nei test
    from confirmation import (  # type: ignore[no-redef]
        STATUS_DA_CONFERMARE,
        STATUS_FUORI,
        STATUS_RIENTRATO,
        status_of,
    )
    from const import TYPE_COLORS, TYPE_ICONS  # type: ignore[no-redef]

_LOGGER = logging.getLogger(__name__)

STATE_DA_METTERE_FUORI = "da_mettere_fuori"
STATE_FUORI = "fuori"
STATE_RITIRATO = "ritirato"
STATE_NESSUNA = "nessuna"

_WEEKDAYS_IT = (
    "lunedì", "martedì", "mercoledì", "giovedì",
    "venerdì", "sabato", "domenica",
)
_MONTHS_IT = (
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)


def _default_now() -> datetime.datetime:
    try:
        from homeassistant.util import dt as dt_util

        return dt_util.now()
    except ImportError:  # test fuori da HA
        return datetime.datetime.now().astimezone()


def date_label(date: datetime.date | None, today: datetime.date) -> str:
    """Etichetta italiana della data raccolta per il widget."""
    if date is None:
        return "Nessuna raccolta"
    if date == today:
        return "Oggi"
    if date == today + datetime.timedelta(days=1):
        return "Domani"
    if date == today - datetime.timedelta(days=1):
        return "Ieri"
    return (
        f"{_WEEKDAYS_IT[date.weekday()]} {date.day} "
        f"{_MONTHS_IT[date.month - 1]}"
    )


def type_view(type_id: str) -> dict[str, str]:
    """Tipo rifiuto per il widget: id, nome, colore, icona esistente."""
    clean = str(type_id or "").strip().lower()
    return {
        "id": clean,
        "name": clean.capitalize(),
        "color": TYPE_COLORS.get(clean, "#9E9E9E"),
        "icon": TYPE_ICONS.get(clean, "🗑️"),
    }


class WastePhoneApi:
    """Riassunto raccolta e conferma fuori/ritirato per il widget."""

    def __init__(
        self,
        coordinator: Any,
        now_provider: Callable[[], datetime.datetime] | None = None,
    ) -> None:
        self._coordinator = coordinator
        self.entry_id = getattr(coordinator, "entry_id", None)
        self._now = now_provider or _default_now
        self._lock = asyncio.Lock()

    # -- riassunto ---------------------------------------------------

    def _summary(self) -> dict[str, Any]:
        coordinator = self._coordinator
        today = self._now().date()
        tomorrow = today + datetime.timedelta(days=1)
        data = getattr(coordinator, "data", None) or {}
        available = bool(isinstance(data, dict) and data.get("days"))
        updated_at = data.get("updated_at") if isinstance(data, dict) else None
        if not isinstance(updated_at, str) or not updated_at:
            updated_at = None

        state = coordinator.bin_state()
        date = state.get("data")
        if date is not None:
            type_ids = list(state.get("rifiuti") or [])
            out_types = list(state.get("rifiuti_fuori") or [])
            return_types = list(state.get("rifiuti_ritiro") or [])
            raw_status = state.get("stato")
        else:
            # Nessuna raccolta attiva: prossima futura, se nota.
            date = state.get("prossima_data")
            type_ids = list(state.get("prossima_rifiuti") or [])
            out_types = list(state.get("prossima_rifiuti_fuori") or [])
            return_types = list(state.get("prossima_rifiuti_rientro") or [])
            raw_status = (
                status_of(coordinator.bin_records, date)
                if date is not None
                else None
            )

        if date is None:
            status = STATE_NESSUNA
            type_ids = []
        elif raw_status == STATUS_FUORI:
            status = STATE_FUORI
        elif raw_status == STATUS_RIENTRATO:
            status = STATE_RITIRATO
        elif raw_status == STATUS_DA_CONFERMARE and out_types:
            # Senza tipi da confermare fuori (selezione svuotata)
            # non c'è nulla da mettere fuori: nessuna azione.
            status = STATE_DA_METTERE_FUORI
        else:
            status = STATE_NESSUNA

        reset_days = int(getattr(coordinator, "bin_reset_days", 0) or 0)
        can_mark_out = bool(
            available
            and status == STATE_DA_METTERE_FUORI
            and date in (today, tomorrow)
        )
        # Ritirato solo a raccolta avvenuta (mai la vigilia, anche se
        # il bidone è già fuori) ed entro i giorni di grazia esistenti.
        can_mark_returned = bool(
            available
            and status == STATE_FUORI
            and return_types
            and date is not None
            and today - datetime.timedelta(days=reset_days) <= date <= today
        )
        diapers = bool(
            date is not None
            and date >= today
            and coordinator.diapers_allowed(date)
        )
        return {
            "available": available,
            "configured": True,
            "next": {
                "date": date.isoformat() if date is not None else None,
                "label": date_label(date, today),
                "types": [type_view(t) for t in type_ids],
                "diapers": diapers,
                "state": status,
                "can_mark_out": can_mark_out,
                "can_mark_returned": can_mark_returned,
            },
            "updated_at": updated_at,
        }

    async def async_summary(
        self, user_id: str | None = None
    ) -> dict[str, Any]:
        """Riassunto per il widget (vedi contratto nel docstring)."""
        return self._summary()

    # -- azioni --------------------------------------------------------

    async def _async_action(
        self, direction: str
    ) -> dict[str, Any]:
        """Applica fuori/ritirato verificando coerenza ed esito."""
        async with self._lock:
            summary = self._summary()
            nxt = summary["next"]
            status = nxt["state"]
            date = (
                datetime.date.fromisoformat(nxt["date"])
                if nxt["date"]
                else None
            )
            if direction == "fuori":
                if status == STATE_FUORI:
                    return summary  # idempotente: già fuori
                if not nxt["can_mark_out"] or date is None:
                    if status == STATE_RITIRATO:
                        raise ValueError(
                            "Il bidone risulta già ritirato per questa "
                            "raccolta."
                        )
                    if status == STATE_DA_METTERE_FUORI:
                        raise ValueError(
                            "È troppo presto per segnare fuori: si può "
                            "dalla sera prima della raccolta."
                        )
                    raise ValueError(
                        "Nessuna raccolta da mettere fuori adesso."
                    )
                expected = STATUS_FUORI
            else:  # rientro
                if status == STATE_RITIRATO:
                    return summary  # idempotente: già ritirato
                if not nxt["can_mark_returned"] or date is None:
                    if (
                        status == STATE_FUORI
                        and date is not None
                        and date > self._now().date()
                    ):
                        raise ValueError(
                            "Il bidone è fuori per la raccolta di "
                            f"{nxt['label'].lower()}: segna ritirato "
                            "dopo il ritiro."
                        )
                    if status == STATE_FUORI:
                        raise ValueError(
                            "Per questa raccolta non è previsto un "
                            "ritiro da confermare."
                        )
                    raise ValueError(
                        "Il bidone non risulta fuori: niente da "
                        "segnare ritirato."
                    )
                expected = STATUS_RIENTRATO

            confirmed = await self._coordinator.async_bin_action_on_date(
                direction, date
            )
            # Verifica sull'esito reale persistito, non sulla fiducia:
            # la logica esistente può rifiutare una data non coerente.
            if confirmed != date or status_of(
                self._coordinator.bin_records, date
            ) != expected:
                _LOGGER.warning(
                    "Waste phone_api: azione %s per %s non applicata",
                    direction, date,
                )
                raise ValueError(
                    "Conferma non riuscita: riprova tra poco."
                )
            return self._summary()

    async def async_mark_out(
        self, user_id: str | None = None
    ) -> dict[str, Any]:
        """Segna fuori la raccolta rilevante; ritorna il riassunto."""
        return await self._async_action("fuori")

    async def async_mark_returned(
        self, user_id: str | None = None
    ) -> dict[str, Any]:
        """Segna ritirato dopo il ritiro; ritorna il riassunto."""
        return await self._async_action("rientro")
