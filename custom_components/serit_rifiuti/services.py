"""Servizi Waste Collection Calendar: export ICS e conferma bidone.

- serit_rifiuti.esporta_calendario_ics (risposta con il testo ICS)
- serit_rifiuti.segna_bidone_fuori / segna_bidone_ritirato
  (alias legacy segna_bidone_rientrato) /
  annulla_conferma_bidone

Con una sola configurazione entry_id si puo' omettere; con piu'
configurazioni va indicato (l'endpoint ICS esatto e' nell'attributo
url_export_ics di ogni calendario).
"""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

_ENTRY_SCHEMA = {vol.Optional("entry_id"): cv.string}
_EXPORT_SCHEMA = vol.Schema(
    {
        **_ENTRY_SCHEMA,
        vol.Optional("giorni_passati", default=30): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=365)
        ),
        vol.Optional("giorni_futuri", default=400): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=730)
        ),
    }
)
_BIN_SCHEMA = vol.Schema(_ENTRY_SCHEMA)


def _coordinator(hass: HomeAssistant, entry_id: str | None):
    coordinators: dict[str, Any] = hass.data.get(DOMAIN, {})
    if entry_id:
        coordinator = coordinators.get(entry_id)
        if coordinator is None:
            raise ServiceValidationError(
                f"Configurazione Waste Collection Calendar non trovata: {entry_id}"
            )
        return coordinator
    if not coordinators:
        raise ServiceValidationError("Waste Collection Calendar non è configurato")
    if len(coordinators) > 1:
        raise ServiceValidationError(
            "Più configurazioni Waste Collection Calendar: indica entry_id"
        )
    return next(iter(coordinators.values()))


def async_register_services(hass: HomeAssistant) -> None:
    """Registra i servizi una sola volta."""
    if hass.services.has_service(DOMAIN, "esporta_calendario_ics"):
        return

    async def esporta_calendario_ics(call: ServiceCall) -> ServiceResponse:
        coordinator = _coordinator(hass, call.data.get("entry_id"))
        text, filename, events = coordinator.ics_export(
            hass.config.time_zone,
            past_days=call.data["giorni_passati"],
            future_days=call.data["giorni_futuri"],
        )
        return {
            "filename": filename,
            "eventi": events,
            "url": coordinator.ics_path,
            "ics": text,
        }

    def _bin_service(action: str, error_message: str):
        async def handler(call: ServiceCall) -> ServiceResponse:
            coordinator = _coordinator(hass, call.data.get("entry_id"))
            date = await coordinator.async_bin_action(action)
            if date is None:
                raise ServiceValidationError(error_message)
            state = coordinator.bin_state()
            pannolini = state.get("pannolini") or {}
            return {
                "data_raccolta": date.isoformat(),
                "stato_bidone": state["stato"],
                "azione_richiesta": state["azione"],
                "stato_pannolini": pannolini.get("stato"),
            }

        return handler

    hass.services.async_register(
        DOMAIN,
        "esporta_calendario_ics",
        esporta_calendario_ics,
        schema=_EXPORT_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        "segna_bidone_fuori",
        _bin_service(
            "fuori", "Nessuna raccolta futura da segnare come fuori"
        ),
        schema=_BIN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    # Nome corrente + alias legacy: le automazioni esistenti che
    # chiamano segna_bidone_rientrato continuano a funzionare.
    for service_name in ("segna_bidone_ritirato", "segna_bidone_rientrato"):
        hass.services.async_register(
            DOMAIN,
            service_name,
            _bin_service(
                "rientrato",
                "Nessun bidone fuori da segnare come ritirato",
            ),
            schema=_BIN_SCHEMA,
            supports_response=SupportsResponse.OPTIONAL,
        )
    hass.services.async_register(
        DOMAIN,
        "segna_pannolini_fuori",
        _bin_service(
            "pannolini_fuori",
            "Pannolini non attivi o nessuna raccolta ammessa oggi/domani",
        ),
        schema=_BIN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        "annulla_conferma_pannolini",
        _bin_service(
            "pannolini_annulla",
            "Nessuna conferma pannolini da annullare",
        ),
        schema=_BIN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        "annulla_conferma_bidone",
        _bin_service(
            "annulla", "Nessuna conferma da annullare per la raccolta corrente"
        ),
        schema=_BIN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
