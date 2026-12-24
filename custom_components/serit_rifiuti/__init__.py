"""Integrazione Waste Collection Calendar: calendario raccolta rifiuti da PDF ufficiali Gespa/Serit."""

from __future__ import annotations

import datetime
import logging
import os

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import (
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BIN_REMINDER_ENABLED,
    CONF_BIN_REMINDER_TARGETS,
    CONF_BIN_REMINDER_TIME,
    CONF_BIN_RESET_DAYS,
    CONF_BIN_OUT_TYPES,
    CONF_BIN_RETURN_TYPES,
    CONF_BIN_TYPES,
    CONF_CALENDAR_CHANGE_NOTIFY_ENABLED,
    CONF_BIN_RETURN_REMINDER_ENABLED,
    CONF_BIN_RETURN_REMINDER_TIME,
    CONF_CALENDARIO,
    CONF_COMUNE,
    CONF_DIAPERS_CONFIRM_ENABLED,
    CONF_DIAPERS_ENABLED,
    CONF_DIAPERS_NOTE,
    CONF_DIAPERS_TYPES,
    CONF_ECOCENTRO_SHOW,
    CONF_ECOCENTRO_PRIMARY,
    CONF_ECOCENTRO_MODE,
    CONF_ECOCENTRO_MANUAL_SCHEDULE,
    CONF_ECOCENTRO_MANUAL_NOTE,
    CONF_ECOCENTRO_MANUAL_NAME,
    CONF_ECOCENTRO_MANUAL_ADDRESS,
    CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_TARGETS,
    CONF_NOTIFY_TIME,
    CONF_NOTIFY_WHEN_EMPTY,
    CONF_PDF_URL,
    CONF_ZONA,
    DEFAULT_BIN_REMINDER_TIME,
    DEFAULT_BIN_RESET_DAYS,
    DEFAULT_BIN_OUT_TYPES,
    DEFAULT_BIN_RETURN_TYPES,
    DEFAULT_BIN_RETURN_REMINDER_TIME,
    DEFAULT_CALENDARIO,
    DEFAULT_COMUNE,
    DEFAULT_NOTIFY_TIME,
    DEFAULT_ZONA,
    DOMAIN,
)
from .coordinator import SeritRifiutiCoordinator
from .events import effective_option, parse_notify_time
from .confirmation import (
    STATUS_DA_CONFERMARE,
    bin_types_on,
    notification_tag,
    parse_notification_action,
    status_of,
)
from .notification import (
    async_clear_notification,
    async_send_bin_reminder,
    async_send_calendar_change,
    async_send_diapers_only,
    async_send_notification,
)
from .phone_api import WastePhoneApi
from .services import async_register_services
from .views import async_register_views

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.BUTTON,
]

CARD_URL = "/serit_rifiuti/serit-rifiuti-card.js"
CARD_VERSION = "1.8.6"

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Registra la card Lovelace inclusa nell'integrazione."""
    async_register_services(hass)
    if "http" in hass.config.components:
        try:
            async_register_views(hass)
        except Exception:  # noqa: BLE001 - export ICS opzionale
            _LOGGER.exception("Registrazione endpoint ICS Waste Collection Calendar fallita")
    if "frontend" in hass.config.components and "http" in hass.config.components:
        try:
            from homeassistant.components.frontend import add_extra_js_url
            from homeassistant.components.http import StaticPathConfig

            frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
            await hass.http.async_register_static_paths(
                [StaticPathConfig("/serit_rifiuti", frontend_dir, False)]
            )
            add_extra_js_url(hass, f"{CARD_URL}?v={CARD_VERSION}")
        except Exception:  # noqa: BLE001 - la card e' opzionale
            _LOGGER.exception("Registrazione card Waste Collection Calendar fallita")
    return True


def _entry_option(entry: ConfigEntry, key: str, default):
    # Un campo svuotato in options (''/[]/False) resta svuotato.
    return effective_option(entry.options, entry.data, key, default)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Configura l'integrazione da una config entry."""
    calendario = _entry_option(entry, CONF_CALENDARIO, DEFAULT_CALENDARIO)
    comune = _entry_option(entry, CONF_COMUNE, DEFAULT_COMUNE)
    zona = _entry_option(entry, CONF_ZONA, DEFAULT_ZONA)
    pdf_url = _entry_option(entry, CONF_PDF_URL, None)
    try:
        bin_reset_days = int(
            _entry_option(entry, CONF_BIN_RESET_DAYS, DEFAULT_BIN_RESET_DAYS)
        )
    except (TypeError, ValueError):
        bin_reset_days = DEFAULT_BIN_RESET_DAYS
    # Destinatari già configurati (serale + promemoria bidone): sono
    # anche quelli dell'avviso cambiamenti PDF, nessun default nuovo.
    notify_targets = _entry_option(entry, CONF_NOTIFY_TARGETS, []) or []
    bin_targets = _entry_option(entry, CONF_BIN_REMINDER_TARGETS, []) or []
    notification_targets = list(
        dict.fromkeys([*notify_targets, *bin_targets])
    )
    # Configurazioni esistenti senza la chiave: avviso attivo.
    calendar_change_alerts = bool(
        _entry_option(entry, CONF_CALENDAR_CHANGE_NOTIFY_ENABLED, True)
    )
    coordinator = SeritRifiutiCoordinator(
        hass,
        calendario,
        comune,
        zona,
        pdf_url,
        entry.entry_id,
        bin_reset_days=bin_reset_days,
        # Migrazione: la vecchia lista unica vale per entrambe le
        # direzioni finche' le nuove opzioni non vengono salvate.
        bin_out_types=_entry_option(
            entry,
            CONF_BIN_OUT_TYPES,
            _entry_option(entry, CONF_BIN_TYPES, DEFAULT_BIN_OUT_TYPES),
        ),
        bin_return_types=_entry_option(
            entry,
            CONF_BIN_RETURN_TYPES,
            _entry_option(entry, CONF_BIN_TYPES, DEFAULT_BIN_RETURN_TYPES),
        ),
        calendar_change_alerts=calendar_change_alerts,
        diapers_enabled=bool(
            _entry_option(entry, CONF_DIAPERS_ENABLED, False)
        ),
        diapers_types=_entry_option(entry, CONF_DIAPERS_TYPES, []),
        diapers_note=_entry_option(entry, CONF_DIAPERS_NOTE, "") or "",
        diapers_confirm_enabled=bool(
            _entry_option(entry, CONF_DIAPERS_CONFIRM_ENABLED, True)
        ),
        ecocentro_mode=_entry_option(entry, CONF_ECOCENTRO_MODE, "auto"),
        ecocentro_show=bool(_entry_option(entry, CONF_ECOCENTRO_SHOW, True)),
        ecocentro_primary=_entry_option(entry, CONF_ECOCENTRO_PRIMARY, "") or "",
        ecocentro_change_alerts=bool(_entry_option(
            entry, CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED, True
        )),
        ecocentro_manual_name=_entry_option(
            entry, CONF_ECOCENTRO_MANUAL_NAME, ""
        ) or "",
        ecocentro_manual_address=_entry_option(
            entry, CONF_ECOCENTRO_MANUAL_ADDRESS, ""
        ) or "",
        ecocentro_manual_schedule=_entry_option(
            entry, CONF_ECOCENTRO_MANUAL_SCHEDULE, ""
        ) or "",
        ecocentro_manual_note=_entry_option(
            entry, CONF_ECOCENTRO_MANUAL_NOTE, ""
        ) or "",
    )

    async def _async_clear_bin_notification(
        direction: str, date: datetime.date
    ) -> None:
        await async_clear_notification(
            hass,
            notification_targets,
            notification_tag(entry.entry_id, date, direction),
        )
        # Notifica unica bidoni+pannolini: confermata una parte, se
        # l'altra e' ancora pendente la rimandiamo aggiornata con la
        # sola azione residua (stesso tag, sostituisce la precedente).
        today = dt_util.now().date()
        if date not in (today, today + datetime.timedelta(days=1)):
            return
        if direction == "fuori" and coordinator.diapers_pending(date):
            await async_send_diapers_only(
                hass, coordinator, notification_targets, date
            )
        elif direction == "pannolini":
            types = bin_types_on(
                {date: coordinator.collections_on(date)},
                date,
                coordinator.bin_out_types,
            )
            if types and status_of(
                coordinator.bin_records, date
            ) == STATUS_DA_CONFERMARE:
                await async_send_bin_reminder(
                    hass, coordinator, notification_targets,
                    {"tipo": "fuori", "data": date,
                     "rifiuti": types, "pannolini": False},
                )

    coordinator.notification_clear_callback = _async_clear_bin_notification

    async def _async_calendar_change(pending: dict) -> bool:
        return await async_send_calendar_change(
            hass, coordinator, notification_targets, pending
        )

    coordinator.calendar_change_callback = _async_calendar_change
    await coordinator.async_load_cache()
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    # API interna per il widget Habix Home: solo in processo,
    # nessun servizio/websocket nuovo. Con più entry vale
    # l'ultima configurata (come Smart Basket).
    hass.data[DOMAIN]["phone_api"] = WastePhoneApi(coordinator)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    # Notifica serale integrata (orario e destinatari configurabili).
    if _entry_option(entry, CONF_NOTIFY_ENABLED, False):
        targets = notify_targets
        when_empty = _entry_option(entry, CONF_NOTIFY_WHEN_EMPTY, True)
        time_str = _entry_option(entry, CONF_NOTIFY_TIME, DEFAULT_NOTIFY_TIME)
        notify_time = parse_notify_time(time_str, DEFAULT_NOTIFY_TIME)
        try:
            datetime.time.fromisoformat(str(time_str))
        except ValueError:
            _LOGGER.warning(
                "Orario notifica non valido %r, uso %s", time_str, notify_time
            )

        @callback
        def _scheduled_notification(_now: datetime.datetime) -> None:
            hass.async_create_task(
                async_send_notification(hass, coordinator, targets, when_empty)
            )

        entry.async_on_unload(
            async_track_time_change(
                hass,
                _scheduled_notification,
                hour=notify_time.hour,
                minute=notify_time.minute,
                second=notify_time.second,
            )
        )

    # Conferma bidone: reset automatico a raccolta conclusa e
    # promemoria opzionali se non confermato entro l'orario scelto.
    # Controllo ogni 5 minuti (e subito all'avvio): copre anche il
    # riavvio di HA dopo l'orario, senza duplicati grazie ai flag
    # di invio persistiti. Destinatari vuoti di default.
    bin_out_enabled = bool(
        _entry_option(entry, CONF_BIN_REMINDER_ENABLED, False)
    )
    bin_in_enabled = bool(
        _entry_option(entry, CONF_BIN_RETURN_REMINDER_ENABLED, False)
    )
    bin_out_time = parse_notify_time(
        _entry_option(
            entry, CONF_BIN_REMINDER_TIME, DEFAULT_BIN_REMINDER_TIME
        ),
        DEFAULT_BIN_REMINDER_TIME,
    )
    bin_in_time = parse_notify_time(
        _entry_option(
            entry,
            CONF_BIN_RETURN_REMINDER_TIME,
            DEFAULT_BIN_RETURN_REMINDER_TIME,
        ),
        DEFAULT_BIN_RETURN_REMINDER_TIME,
    )

    @callback
    def _notification_action(event: Event) -> None:
        parsed = parse_notification_action(event.data.get("action"))
        if parsed is None:
            return
        action_entry_id, direction, date = parsed
        if action_entry_id != entry.entry_id:
            return
        hass.async_create_task(
            coordinator.async_bin_action_on_date(direction, date)
        )

    entry.async_on_unload(
        hass.bus.async_listen(
            "mobile_app_notification_action", _notification_action
        )
    )

    async def _async_bin_check(_now: datetime.datetime | None = None) -> None:
        await coordinator.async_expire_bin_records()
        if not (bin_out_enabled or bin_in_enabled) or not bin_targets:
            return
        for reminder in coordinator.bin_reminders_due(
            dt_util.now(),
            out_enabled=bin_out_enabled,
            out_time=bin_out_time,
            in_enabled=bin_in_enabled,
            in_time=bin_in_time,
        ):
            if await async_send_bin_reminder(
                hass, coordinator, bin_targets, reminder
            ):
                await coordinator.async_mark_bin_reminder_sent(
                    reminder["tipo"], reminder["data"],
                    rifiuti=reminder.get("rifiuti"),
                    pannolini=bool(reminder.get("pannolini")),
                )

    entry.async_on_unload(
        async_track_time_interval(
            hass, _async_bin_check, datetime.timedelta(minutes=5)
        )
    )
    hass.async_create_task(_async_bin_check())
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Ricarica l'integrazione quando cambiano le opzioni."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Scarica l'integrazione."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        data = hass.data.get(DOMAIN, {})
        data.pop(entry.entry_id, None)
        # phone_api via solo con l'ultima entry: se era di questa
        # entry ma ne restano altre, ripunta all'ultima rimasta
        # invece di lasciare un coordinator scaricato.
        phone_api = data.get("phone_api")
        if phone_api is not None and phone_api.entry_id == entry.entry_id:
            remaining = [
                value for key, value in data.items() if key != "phone_api"
            ]
            if remaining:
                data["phone_api"] = WastePhoneApi(remaining[-1])
            else:
                data.pop("phone_api", None)
    return unload_ok
