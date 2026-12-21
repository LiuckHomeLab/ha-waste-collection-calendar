"""Notifiche integrate: promemoria serale e promemoria bidone.

Le entità ``notify.*`` scelte nelle opzioni vengono inviate tramite il
servizio Companion ``notify.mobile_app_*`` dello stesso telefono quando
è riconoscibile: ``notify.send_message`` trasporta solo titolo e
messaggio, mentre azioni, tag e cancellazione richiedono il servizio
legacy. Se il servizio non è riconoscibile resta il fallback
``notify.send_message`` senza pulsante.
"""

from __future__ import annotations

import datetime
import logging
import re
import unicodedata
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .calendar_change import build_calendar_change_notification
from .confirmation import (
    STATUS_DA_CONFERMARE,
    bin_types_on,
    build_bin_reminder,
    notification_action,
    notification_tag,
    status_of,
)
from .const import build_notification

if TYPE_CHECKING:
    from .coordinator import SeritRifiutiCoordinator

_LOGGER = logging.getLogger(__name__)


def _slug(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _legacy_notify_service(hass: HomeAssistant, target: str) -> str | None:
    """Servizio notify con data Companion per un'entità notify scelta.

    Prima il servizio omonimo (gruppi e servizi già configurati), poi
    il telefono collegato all'entità nel registro: il nome registrato
    dall'app precede il nome scelto dall'utente, perché il servizio
    ``mobile_app_*`` non segue le rinomine dell'entità.
    """
    object_id = str(target or "").removeprefix("notify.").strip()
    if not object_id or object_id == "send_message":
        return None
    if hass.services.has_service("notify", object_id):
        return object_id
    try:
        from homeassistant.helpers import device_registry as dr
        from homeassistant.helpers import entity_registry as er

        entity = er.async_get(hass).async_get(target)
        if entity is None or not entity.device_id:
            return None
        device = dr.async_get(hass).async_get(entity.device_id)
        if device is None:
            return None
        for candidate in (device.name, device.name_by_user):
            service = f"mobile_app_{_slug(candidate)}"
            if _slug(candidate) and hass.services.has_service("notify", service):
                return service
    except Exception:  # noqa: BLE001 - fallback send_message
        _LOGGER.debug("Servizio Companion non risolto per %s", target, exc_info=True)
    return None


def _resolve_targets(
    hass: HomeAssistant, targets: list[str]
) -> tuple[list[str], list[str]]:
    """(servizi Companion, entità fallback), senza duplicati."""
    services: list[str] = []
    entities: list[str] = []
    for target in targets or []:
        service = _legacy_notify_service(hass, target)
        if service:
            if service not in services:
                services.append(service)
        elif target not in entities:
            entities.append(target)
    return services, entities


async def _async_send(
    hass: HomeAssistant,
    targets: list[str],
    title: str,
    message: str,
    data: dict[str, Any] | None = None,
) -> bool:
    if not targets:
        _LOGGER.debug("Notifica rifiuti: nessun destinatario configurato")
        return False
    services, entities = _resolve_targets(hass, targets)
    sent = False
    for service in services:
        payload: dict[str, Any] = {"title": title, "message": message}
        if data:
            payload["data"] = data
        try:
            await hass.services.async_call(
                "notify", service, payload, blocking=True
            )
        except Exception:  # noqa: BLE001 - gli altri telefoni devono ricevere
            _LOGGER.exception("Notifica rifiuti a notify.%s fallita", service)
        else:
            sent = True
    if entities:
        try:
            await hass.services.async_call(
                "notify",
                "send_message",
                {"title": title, "message": message},
                target={"entity_id": entities},
                blocking=True,
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Notifica rifiuti a %s fallita", entities)
        else:
            sent = True
    if sent:
        _LOGGER.debug("Notifica rifiuti inviata a %s: %s", targets, message)
    return sent


async def async_clear_notification(
    hass: HomeAssistant, targets: list[str], tag: str
) -> None:
    """Cancella la notifica con questo tag da tutti i telefoni scelti."""
    services, _entities = _resolve_targets(hass, targets)
    for service in services:
        try:
            await hass.services.async_call(
                "notify",
                service,
                {"message": "clear_notification", "data": {"tag": tag}},
                blocking=True,
            )
        except Exception:  # noqa: BLE001 - pulizia best effort
            _LOGGER.debug(
                "Cancellazione notifica rifiuti su notify.%s fallita",
                service,
                exc_info=True,
            )


def _action_data(
    coordinator: SeritRifiutiCoordinator,
    date: datetime.date,
    direction: str,
    title: str,
    *,
    pannolini: bool = False,
) -> dict[str, Any]:
    actions = []
    if title:
        actions.append({
            "action": notification_action(
                coordinator.entry_id, date, direction
            ),
            "title": title,
        })
    if pannolini:
        actions.append({
            "action": notification_action(
                coordinator.entry_id, date, "pannolini"
            ),
            "title": "👶 Pannolini fuori",
        })
    # Tag stabile della direzione principale; solo-pannolini usa il
    # suo tag, cosi' la conferma cancella la notifica giusta.
    tag_direction = direction if title else "pannolini"
    return {
        "tag": notification_tag(coordinator.entry_id, date, tag_direction),
        "actions": actions,
    }


async def async_send_notification(
    hass: HomeAssistant,
    coordinator: SeritRifiutiCoordinator,
    targets: list[str],
    when_empty: bool,
    force: bool = False,
) -> bool:
    """Invia la notifica per la raccolta di domani ai destinatari scelti.

    Se la raccolta richiede conferma fuori e non è già confermata, la
    notifica porta il pulsante «Segna fuori» e un tag stabile, così la
    conferma da un telefono la cancella anche dagli altri.
    """
    if not targets:
        _LOGGER.debug("Notifica rifiuti: nessun destinatario configurato")
        return False
    tomorrow = dt_util.now().date() + datetime.timedelta(days=1)
    types = coordinator.collections_on(tomorrow)
    if not types and not when_empty and not force:
        _LOGGER.debug("Notifica rifiuti: domani nessun ritiro, salto")
        return False
    diapers = coordinator.diapers_allowed(tomorrow) and (
        not coordinator.diapers_confirm_enabled
        or coordinator.diapers_pending(tomorrow)
    )
    title, message = build_notification(
        types, diapers=diapers, diapers_note=coordinator.diapers_note
    )
    bin_pending = bool(
        types
        and bin_types_on({tomorrow: types}, tomorrow, coordinator.bin_out_types)
        and status_of(coordinator.bin_records, tomorrow) == STATUS_DA_CONFERMARE
    )
    diapers_action = bool(diapers and coordinator.diapers_confirm_enabled)
    data = None
    if bin_pending or diapers_action:
        data = _action_data(
            coordinator, tomorrow, "fuori",
            "Segna fuori" if bin_pending else "",
            pannolini=diapers_action,
        )
    return await _async_send(hass, targets, title, message, data)


async def async_send_bin_reminder(
    hass: HomeAssistant,
    coordinator: SeritRifiutiCoordinator,
    targets: list[str],
    reminder: dict[str, Any],
) -> bool:
    """Invia il promemoria bidone non confermato (fuori/ritiro).

    True solo se inviato: il chiamante segna il flag di invio solo in
    quel caso, cosi' senza destinatari il promemoria resta pendente.
    Il pulsante conferma la stessa raccolta e riusa il tag della
    notifica serale, sostituendola invece di accumularne una seconda.
    """
    place = coordinator.device_name.removeprefix("Raccolta rifiuti ")
    pannolini = bool(reminder.get("pannolini"))
    title, message = build_bin_reminder(
        reminder["tipo"],
        reminder["data"],
        reminder["rifiuti"],
        place,
        dt_util.now().date(),
        pannolini=pannolini,
        pannolini_nota=coordinator.diapers_note,
    )
    if reminder["tipo"] == "fuori":
        data = _action_data(
            coordinator, reminder["data"], "fuori",
            "Segna fuori" if reminder["rifiuti"] else "",
            pannolini=pannolini,
        )
    else:
        data = _action_data(
            coordinator, reminder["data"], "rientro", "Segna ritirato"
        )
    return await _async_send(hass, targets, title, message, data)


async def async_send_diapers_only(
    hass: HomeAssistant,
    coordinator: SeritRifiutiCoordinator,
    targets: list[str],
    date: datetime.date,
) -> bool:
    """Notifica residua solo-pannolini dopo la conferma dei bidoni."""
    if not targets or not coordinator.diapers_pending(date):
        return False
    return await async_send_bin_reminder(
        hass, coordinator, targets,
        {"tipo": "fuori", "data": date, "rifiuti": [], "pannolini": True},
    )


async def async_send_calendar_change(
    hass: HomeAssistant,
    coordinator: SeritRifiutiCoordinator,
    targets: list[str],
    pending: dict[str, Any],
) -> bool:
    """Avvisa che il PDF ufficiale è cambiato, con le differenze.

    Telefono: riepilogo con le prime date modificate, ai destinatari
    già configurati (notifica serale e/o promemoria bidone), con tag
    stabile così un eventuale reinvio sostituisce la notifica invece
    di duplicarla. Home Assistant: notifica persistente con l'elenco
    completo e il link al PDF, che resta finché l'utente la chiude.
    True se almeno un canale ha accettato l'avviso.
    """
    changes = pending.get("changes") or []
    if not changes and not pending.get("ecocentro_changes"):
        return True
    place = coordinator.device_name.removeprefix("Raccolta rifiuti ")
    title, message, full_message = build_calendar_change_notification(
        place, changes, pending.get("source_url"),
        pending.get("ecocentro_changes"),
    )
    delivered = False
    if targets:
        tag = (
            f"serit_rifiuti_calendar_change_{coordinator.entry_id}_"
            f"{pending.get('id') or 'change'}"
        )
        delivered = await _async_send(
            hass, targets, title, message, {"tag": tag}
        )
    try:
        from homeassistant.components import persistent_notification

        persistent_notification.async_create(
            hass,
            full_message,
            title=title,
            notification_id=(
                f"serit_rifiuti_calendar_change_{coordinator.entry_id}_"
                f"{pending.get('id') or 'change'}"
            ),
        )
        delivered = True
    except Exception:  # noqa: BLE001 - il telefono può bastare
        _LOGGER.exception(
            "Notifica persistente cambiamenti calendario fallita"
        )
    return delivered
