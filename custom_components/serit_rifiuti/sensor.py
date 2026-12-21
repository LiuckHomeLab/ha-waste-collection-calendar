"""Sensori Waste Collection Calendar: rifiuti oggi, domani e prossima raccolta."""

from __future__ import annotations

import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .confirmation import (
    STATUS_DA_CONFERMARE,
    STATUS_FUORI,
    STATUS_NESSUNA,
    STATUS_RIENTRATO,
)
from .const import DOMAIN
from .coordinator import SeritRifiutiCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SeritRifiutiCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            RifiutiGiornoSensor(coordinator, entry, offset=0),
            RifiutiGiornoSensor(coordinator, entry, offset=1),
            ProssimaRaccoltaSensor(coordinator, entry),
            BidoneSensor(coordinator, entry),
        ]
    )


class SeritRifiutiSensorBase(CoordinatorEntity[SeritRifiutiCoordinator], SensorEntity):
    """Base comune: device info e aggiornamento a mezzanotte."""

    _attr_has_entity_name = False
    _attr_icon = "mdi:trash-can-outline"
    # Entity id pulito (sensor.rifiuti_domani) senza prefisso device,
    # per compatibilita' con automazioni esistenti: impostato nelle
    # sottoclassi come _attr_suggested_object_id.

    def __init__(
        self, coordinator: SeritRifiutiCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.device_name,
            manufacturer="Waste Collection Calendar",
            model="Calendario raccolta rifiuti",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def _midnight_update(_now: datetime.datetime) -> None:
            self.async_write_ha_state()

        # A mezzanotte "oggi" e "domani" cambiano anche senza refresh dati.
        self.async_on_remove(
            async_track_time_change(
                self.hass, _midnight_update, hour=0, minute=0, second=5
            )
        )


class RifiutiGiornoSensor(SeritRifiutiSensorBase):
    """Numero di tipi di rifiuto raccolti oggi (offset 0) o domani (offset 1).

    L'attributo "rifiuti" contiene la lista dei tipi (minuscoli), es.
    ["secco", "umido"]: compatibile con le automazioni di notifica che
    leggono state_attr('sensor.rifiuti_domani', 'rifiuti').
    """

    def __init__(
        self,
        coordinator: SeritRifiutiCoordinator,
        entry: ConfigEntry,
        offset: int,
    ) -> None:
        super().__init__(coordinator, entry)
        self._offset = offset
        label = "oggi" if offset == 0 else "domani"
        self._attr_name = f"Rifiuti {label}"
        self._attr_suggested_object_id = f"rifiuti_{label}"
        self._attr_unique_id = f"{entry.entry_id}_rifiuti_{label}"
        self._attr_native_unit_of_measurement = "tipi"

    @property
    def _date(self) -> datetime.date:
        return dt_util.now().date() + datetime.timedelta(days=self._offset)

    @property
    def native_value(self) -> int:
        return len(self.coordinator.collections_on(self._date))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "rifiuti": self.coordinator.collections_on(self._date),
            "data": self._date.isoformat(),
            "zona": self.coordinator.zona,
        }


class ProssimaRaccoltaSensor(SeritRifiutiSensorBase):
    """Data della prossima raccolta, con tipi e giorni mancanti."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_icon = "mdi:calendar-clock"

    def __init__(
        self, coordinator: SeritRifiutiCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_name = "Prossima raccolta rifiuti"
        self._attr_suggested_object_id = "prossima_raccolta_rifiuti"
        self._attr_unique_id = f"{entry.entry_id}_prossima_raccolta"

    @property
    def _next(self) -> tuple[datetime.date, list[str]] | None:
        # Da domani in poi: la raccolta di oggi avviene al mattino,
        # quindi "prossima" e' sempre la successiva a quella odierna.
        tomorrow = dt_util.now().date() + datetime.timedelta(days=1)
        return self.coordinator.next_collection(tomorrow)

    @property
    def native_value(self) -> datetime.date | None:
        nxt = self._next
        return nxt[0] if nxt else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tomorrow = dt_util.now().date() + datetime.timedelta(days=1)
        upcoming = self.coordinator.upcoming_collections(tomorrow, limit=8)
        calendar_until = self.coordinator.calendar_until
        common = {
            "comune": self.coordinator.comune,
            "zona": self.coordinator.zona,
            "prossime_raccolte": [
                {
                    "data": date.isoformat(),
                    "rifiuti": types,
                    "pannolini": self.coordinator.diapers_allowed(date),
                }
                for date, types in upcoming
            ],
            "calendario_fino_a": (
                calendar_until.isoformat() if calendar_until else None
            ),
            "ecocentri": self.coordinator.ecocentri_state(),
        }
        if not upcoming:
            return {"rifiuti": [], **common}
        date, types = upcoming[0]
        return {
            "rifiuti": types,
            "giorni": (date - dt_util.now().date()).days,
            **common,
        }


class BidoneSensor(SeritRifiutiSensorBase):
    """Stato conferma bidone: da_confermare/fuori/ritirato/nessuna_raccolta.

    Attributi con data e tipi della raccolta corrente, azione richiesta
    (porta_fuori/riporta_dentro/nessuna), orari di conferma e prossima
    raccolta. Si aggiorna a mezzanotte e a ogni conferma/reset.
    """

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [
        STATUS_DA_CONFERMARE,
        STATUS_FUORI,
        STATUS_RIENTRATO,
        STATUS_NESSUNA,
    ]
    _attr_native_unit_of_measurement = None
    # Lo stato interno resta "rientrato" (automazioni esistenti);
    # in interfaccia si legge "Ritirato" via traduzione.
    _attr_translation_key = "bidone_raccolta"

    def __init__(
        self, coordinator: SeritRifiutiCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator, entry)
        self._attr_name = "Bidone raccolta"
        self._attr_suggested_object_id = "bidone_raccolta"
        self._attr_unique_id = f"{entry.entry_id}_bidone"

    @property
    def native_value(self) -> str:
        return self.coordinator.bin_state()["stato"]

    @property
    def icon(self) -> str:
        return (
            "mdi:trash-can"
            if self.native_value == STATUS_FUORI
            else "mdi:trash-can-outline"
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.bin_state()
        date = state["data"]
        record = (
            self.coordinator.bin_records.get(date.isoformat(), {})
            if date
            else {}
        )
        prossima = state["prossima_data"]
        pannolini = state.get("pannolini") or {}
        pannolini_data = pannolini.get("data")
        return {
            "data_raccolta": date.isoformat() if date else None,
            "rifiuti": state["rifiuti"],
            "rifiuti_fuori": state.get("rifiuti_fuori", []),
            "rifiuti_rientro": state.get("rifiuti_rientro", []),
            "rifiuti_ritiro": state.get("rifiuti_ritiro", []),
            "rifiuti_bidone": state.get("rifiuti_bidone", []),
            "tipi_fuori": state.get("tipi_fuori", []),
            "tipi_rientro": state.get("tipi_rientro", []),
            "tipi_ritiro": state.get("tipi_ritiro", []),
            "tipi_bidone": state.get("tipi_bidone", []),
            "azione_richiesta": state["azione"],
            "fuori_il": record.get("fuori_il"),
            "rientrato_il": record.get("rientrato_il"),
            "ritirato_il": record.get("rientrato_il"),
            "prossima_raccolta": (
                prossima.isoformat() if prossima else None
            ),
            "prossima_rifiuti": state["prossima_rifiuti"],
            "prossima_rifiuti_fuori": state.get(
                "prossima_rifiuti_fuori", []
            ),
            "prossima_rifiuti_rientro": state.get(
                "prossima_rifiuti_rientro", []
            ),
            "prossima_rifiuti_ritiro": state.get(
                "prossima_rifiuti_ritiro", []
            ),
            "prossima_rifiuti_bidone": state.get(
                "prossima_rifiuti_bidone", []
            ),
            "comune": self.coordinator.comune,
            "zona": self.coordinator.zona,
            "pannolini_attivi": bool(pannolini.get("attivi")),
            "pannolini_raccolte": pannolini.get("raccolte_ammesse", []),
            "pannolini_nota": pannolini.get("nota", ""),
            "pannolini_conferma": bool(pannolini.get("conferma", True)),
            "pannolini_domani": bool(pannolini.get("domani")),
            "pannolini_stato": pannolini.get("stato"),
            "pannolini_data": (
                pannolini_data.isoformat() if pannolini_data else None
            ),
            "pannolini_fuori_il": pannolini.get("fuori_il"),
        }
