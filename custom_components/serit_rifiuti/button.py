"""Pulsanti Waste Collection Calendar: prova notifica e conferma bidone."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_NOTIFY_TARGETS,
    CONF_NOTIFY_WHEN_EMPTY,
    DOMAIN,
)
from .coordinator import SeritRifiutiCoordinator
from .events import effective_option
from .notification import async_send_notification


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: SeritRifiutiCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities = [
            InviaNotificaButton(coordinator, entry),
            BidoneButton(
                coordinator, entry, "fuori",
                "Bidone segna fuori", "bidone_segna_fuori",
                "mdi:arrow-up-circle-outline",
            ),
            BidoneButton(
                coordinator, entry, "rientrato",
                "Bidone segna ritirato", "bidone_segna_rientrato",
                "mdi:arrow-down-circle-outline",
            ),
            BidoneButton(
                coordinator, entry, "annulla",
                "Bidone annulla conferma", "bidone_annulla_conferma",
                "mdi:undo-variant",
            ),
    ]
    # Pulsanti pannolini solo se l'opzione e' attiva con conferma:
    # chi non la usa non vede entita' in piu'.
    if coordinator.diapers_enabled and coordinator.diapers_confirm_enabled:
        entities += [
            BidoneButton(
                coordinator, entry, "pannolini_fuori",
                "Pannolini segna fuori", "pannolini_segna_fuori",
                "mdi:baby-face-outline",
            ),
            BidoneButton(
                coordinator, entry, "pannolini_annulla",
                "Pannolini annulla conferma", "pannolini_annulla_conferma",
                "mdi:undo-variant",
            ),
        ]
    async_add_entities(entities)


class InviaNotificaButton(
    CoordinatorEntity[SeritRifiutiCoordinator], ButtonEntity
):
    """Invia ora la notifica per la raccolta di domani."""

    _attr_has_entity_name = False
    _attr_name = "Invia notifica rifiuti"
    _attr_icon = "mdi:bell-ring-outline"
    _attr_suggested_object_id = "rifiuti_invia_notifica"

    def __init__(
        self, coordinator: SeritRifiutiCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_invia_notifica"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.device_name,
            manufacturer="Waste Collection Calendar",
            model="Calendario raccolta rifiuti",
        )

    async def async_press(self) -> None:
        targets = effective_option(
            self._entry.options, self._entry.data, CONF_NOTIFY_TARGETS, []
        )
        when_empty = effective_option(
            self._entry.options, self._entry.data, CONF_NOTIFY_WHEN_EMPTY, True
        )
        await async_send_notification(
            self.hass, self.coordinator, targets, when_empty, force=True
        )


class BidoneButton(
    CoordinatorEntity[SeritRifiutiCoordinator], ButtonEntity
):
    """Conferma bidone fuori/ritirato (o annulla la conferma)."""

    _attr_has_entity_name = False

    def __init__(
        self,
        coordinator: SeritRifiutiCoordinator,
        entry: ConfigEntry,
        action: str,
        name: str,
        object_id: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._action = action
        self._attr_name = name
        self._attr_icon = icon
        self._attr_suggested_object_id = object_id
        self._attr_unique_id = f"{entry.entry_id}_{object_id}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=coordinator.device_name,
            manufacturer="Waste Collection Calendar",
            model="Calendario raccolta rifiuti",
        )

    async def async_press(self) -> None:
        await self.coordinator.async_bin_action(self._action)
