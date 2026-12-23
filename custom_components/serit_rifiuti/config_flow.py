"""Config flow per Waste Collection Calendar."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .catalog import Calendario, async_fetch_catalog, normalize_label
from .const import (
    ALL_OPTION_KEYS,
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
    TYPE_ICONS,
    WASTE_TYPES,
)
from .ecocentri import manual_center
from .events import (
    effective_option,
    form_value,
    normalize_notify_time,
    preserved_options,
)
from .parser import ZONA_UNICA, parse_pdf_with_year, year_from_url, zones_in

_LOGGER = logging.getLogger(__name__)


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def _notify_schema(
    enabled: bool = True,
    time: str = DEFAULT_NOTIFY_TIME,
    targets: list[str] | None = None,
    when_empty: bool = True,
    calendar_change: bool = True,
) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NOTIFY_ENABLED, default=enabled): (
                selector.BooleanSelector()
            ),
            vol.Required(CONF_NOTIFY_TIME, default=time): selector.TimeSelector(),
            vol.Optional(CONF_NOTIFY_TARGETS, default=targets or []): (
                selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="notify", multiple=True)
                )
            ),
            vol.Required(CONF_NOTIFY_WHEN_EMPTY, default=when_empty): (
                selector.BooleanSelector()
            ),
            vol.Required(
                CONF_CALENDAR_CHANGE_NOTIFY_ENABLED, default=calendar_change
            ): selector.BooleanSelector(),
        }
    )


def _notify_error(user_input: dict[str, Any]) -> str | None:
    if user_input.get(CONF_NOTIFY_ENABLED) and not user_input.get(
        CONF_NOTIFY_TARGETS
    ):
        return "notify_targets_required"
    return None


def _option_defaults() -> dict[str, Any]:
    """Default di tutte le chiavi: nessun destinatario personale."""
    return {
        CONF_CALENDARIO: DEFAULT_CALENDARIO,
        CONF_COMUNE: DEFAULT_COMUNE,
        CONF_ZONA: DEFAULT_ZONA,
        CONF_PDF_URL: "",
        CONF_NOTIFY_ENABLED: False,
        CONF_NOTIFY_TIME: DEFAULT_NOTIFY_TIME,
        CONF_NOTIFY_TARGETS: [],
        CONF_NOTIFY_WHEN_EMPTY: True,
        CONF_CALENDAR_CHANGE_NOTIFY_ENABLED: True,
        CONF_BIN_REMINDER_ENABLED: False,
        CONF_BIN_REMINDER_TIME: DEFAULT_BIN_REMINDER_TIME,
        CONF_BIN_RETURN_REMINDER_ENABLED: False,
        CONF_BIN_RETURN_REMINDER_TIME: DEFAULT_BIN_RETURN_REMINDER_TIME,
        CONF_BIN_REMINDER_TARGETS: [],
        CONF_BIN_RESET_DAYS: DEFAULT_BIN_RESET_DAYS,
        CONF_BIN_OUT_TYPES: list(DEFAULT_BIN_OUT_TYPES),
        CONF_BIN_RETURN_TYPES: list(DEFAULT_BIN_RETURN_TYPES),
        CONF_DIAPERS_ENABLED: False,
        CONF_DIAPERS_TYPES: [],
        CONF_DIAPERS_NOTE: "",
        CONF_DIAPERS_CONFIRM_ENABLED: True,
        CONF_ECOCENTRO_MODE: "auto",
        CONF_ECOCENTRO_SHOW: True,
        CONF_ECOCENTRO_PRIMARY: "",
        CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED: True,
        CONF_ECOCENTRO_MANUAL_NAME: "",
        CONF_ECOCENTRO_MANUAL_ADDRESS: "",
        CONF_ECOCENTRO_MANUAL_SCHEDULE: "",
        CONF_ECOCENTRO_MANUAL_NOTE: "",
    }


def _types_selector() -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(
                    value=t,
                    label=f"{TYPE_ICONS.get(t, '🗑️')} {t.capitalize()}",
                )
                for t in WASTE_TYPES
            ],
            multiple=True,
            mode=selector.SelectSelectorMode.LIST,
        )
    )


def _bin_schema(
    out_enabled: bool = False,
    out_time: str = DEFAULT_BIN_REMINDER_TIME,
    in_enabled: bool = False,
    in_time: str = DEFAULT_BIN_RETURN_REMINDER_TIME,
    targets: list[str] | None = None,
    reset_days: int = DEFAULT_BIN_RESET_DAYS,
    out_types: list[str] | None = None,
    return_types: list[str] | None = None,
) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(
                CONF_BIN_OUT_TYPES,
                default=list(
                    DEFAULT_BIN_OUT_TYPES if out_types is None else out_types
                ),
            ): _types_selector(),
            vol.Optional(
                CONF_BIN_RETURN_TYPES,
                default=list(
                    DEFAULT_BIN_RETURN_TYPES
                    if return_types is None
                    else return_types
                ),
            ): _types_selector(),
            vol.Required(CONF_BIN_REMINDER_ENABLED, default=out_enabled): (
                selector.BooleanSelector()
            ),
            vol.Required(CONF_BIN_REMINDER_TIME, default=out_time): (
                selector.TimeSelector()
            ),
            vol.Required(
                CONF_BIN_RETURN_REMINDER_ENABLED, default=in_enabled
            ): selector.BooleanSelector(),
            vol.Required(CONF_BIN_RETURN_REMINDER_TIME, default=in_time): (
                selector.TimeSelector()
            ),
            vol.Optional(CONF_BIN_REMINDER_TARGETS, default=targets or []): (
                selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="notify", multiple=True)
                )
            ),
            vol.Required(CONF_BIN_RESET_DAYS, default=reset_days): (
                selector.NumberSelector(
                    selector.NumberSelectorConfig(
                        min=0,
                        max=7,
                        step=1,
                        mode=selector.NumberSelectorMode.BOX,
                        unit_of_measurement="giorni",
                    )
                )
            ),
        }
    )


def _bin_error(user_input: dict[str, Any]) -> str | None:
    if (
        user_input.get(CONF_BIN_REMINDER_ENABLED)
        or user_input.get(CONF_BIN_RETURN_REMINDER_ENABLED)
    ) and not user_input.get(CONF_BIN_REMINDER_TARGETS):
        return "bin_targets_required"
    return None


def _diapers_schema(
    enabled: bool = False,
    types: list[str] | None = None,
    note: str = "",
    confirm_enabled: bool = True,
) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_DIAPERS_ENABLED, default=enabled): (
                selector.BooleanSelector()
            ),
            vol.Optional(
                CONF_DIAPERS_TYPES, default=list(types or [])
            ): _types_selector(),
            vol.Optional(CONF_DIAPERS_NOTE, default=note or ""): (
                selector.TextSelector()
            ),
            vol.Required(
                CONF_DIAPERS_CONFIRM_ENABLED, default=confirm_enabled
            ): selector.BooleanSelector(),
        }
    )


def _diapers_error(user_input: dict[str, Any]) -> str | None:
    if user_input.get(CONF_DIAPERS_ENABLED) and not user_input.get(
        CONF_DIAPERS_TYPES
    ):
        return "diapers_types_required"
    return None


def _ecocentro_schema(values: dict[str, Any]) -> vol.Schema:
    return vol.Schema({
        vol.Required(
            CONF_ECOCENTRO_MODE,
            default=values.get(CONF_ECOCENTRO_MODE, "auto"),
        ): selector.SelectSelector(selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value="auto", label="Automatico dal PDF"),
                selector.SelectOptionDict(value="manual", label="Manuale"),
            ],
            mode=selector.SelectSelectorMode.LIST,
        )),
        vol.Required(
            CONF_ECOCENTRO_SHOW,
            default=bool(values.get(CONF_ECOCENTRO_SHOW, True)),
        ): selector.BooleanSelector(),
        vol.Optional(
            CONF_ECOCENTRO_PRIMARY,
            default=values.get(CONF_ECOCENTRO_PRIMARY, ""),
        ): selector.TextSelector(),
        vol.Required(
            CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED,
            default=bool(values.get(
                CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED, True)),
        ): selector.BooleanSelector(),
        vol.Optional(
            CONF_ECOCENTRO_MANUAL_NAME,
            default=values.get(CONF_ECOCENTRO_MANUAL_NAME, ""),
        ): selector.TextSelector(),
        vol.Optional(
            CONF_ECOCENTRO_MANUAL_ADDRESS,
            default=values.get(CONF_ECOCENTRO_MANUAL_ADDRESS, ""),
        ): selector.TextSelector(),
        vol.Optional(
            CONF_ECOCENTRO_MANUAL_SCHEDULE,
            default=values.get(CONF_ECOCENTRO_MANUAL_SCHEDULE, ""),
        ): selector.TextSelector(),
        vol.Optional(
            CONF_ECOCENTRO_MANUAL_NOTE,
            default=values.get(CONF_ECOCENTRO_MANUAL_NOTE, ""),
        ): selector.TextSelector(),
    })


def _ecocentro_data(user_input: dict[str, Any]) -> dict[str, Any]:
    return {
        CONF_ECOCENTRO_MODE: user_input.get(CONF_ECOCENTRO_MODE, "auto"),
        CONF_ECOCENTRO_SHOW: bool(user_input.get(CONF_ECOCENTRO_SHOW, True)),
        CONF_ECOCENTRO_PRIMARY: str(
            user_input.get(CONF_ECOCENTRO_PRIMARY) or "").strip(),
        CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED: bool(user_input.get(
            CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED, True)),
        CONF_ECOCENTRO_MANUAL_NAME: str(
            user_input.get(CONF_ECOCENTRO_MANUAL_NAME) or "").strip(),
        CONF_ECOCENTRO_MANUAL_ADDRESS: str(
            user_input.get(CONF_ECOCENTRO_MANUAL_ADDRESS) or "").strip(),
        CONF_ECOCENTRO_MANUAL_SCHEDULE: str(
            user_input.get(CONF_ECOCENTRO_MANUAL_SCHEDULE) or "").strip(),
        CONF_ECOCENTRO_MANUAL_NOTE: str(
            user_input.get(CONF_ECOCENTRO_MANUAL_NOTE) or "").strip(),
    }


def _ecocentro_error(data: dict[str, Any]) -> str | None:
    if data[CONF_ECOCENTRO_MODE] != "manual":
        return None
    try:
        manual_center(
            data[CONF_ECOCENTRO_MANUAL_NAME],
            data[CONF_ECOCENTRO_MANUAL_ADDRESS],
            data[CONF_ECOCENTRO_MANUAL_SCHEDULE],
            data[CONF_ECOCENTRO_MANUAL_NOTE],
        )
    except ValueError:
        return "ecocentro_manual_invalid"
    return None


async def _async_fetch_catalog(hass: HomeAssistant) -> list[Calendario]:
    """Catalogo Gespa con fallback Serit, un'etichetta per calendario.

    Se lo stesso calendario compare in piu' anni (2026 e 2027) nel
    selettore resta solo il PDF piu' recente.
    """
    session = async_get_clientsession(hass)
    catalog = await async_fetch_catalog(session)
    best: dict[str, Calendario] = {}
    for item in catalog:
        key = normalize_label(item.label)
        current = best.get(key)
        if current is None or (year_from_url(item.url) or 0) > (
            year_from_url(current.url) or 0
        ):
            best[key] = item
    return sorted(best.values(), key=lambda c: c.label.lower())


async def _async_download_zones(
    hass: HomeAssistant, url: str
) -> tuple[list[str] | None, str | None]:
    """Scarica e parsa il PDF; restituisce (zone, chiave_errore)."""
    try:
        session = async_get_clientsession(hass)
        async with session.get(url) as response:
            response.raise_for_status()
            pdf_bytes = await response.read()
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Download del PDF Gespa fallito")
        return None, "cannot_connect"
    try:
        year_hint = year_from_url(url) or dt_util.now().year
        days, _year = await hass.async_add_executor_job(
            parse_pdf_with_year, pdf_bytes, year_hint
        )
    except Exception:  # noqa: BLE001
        _LOGGER.exception("Parsing del PDF Gespa fallito")
        return None, "invalid_pdf"
    return zones_in(days), None


class _SeritFlowMixin:
    """Passi condivisi tra config flow e options flow."""

    hass: HomeAssistant
    _data: dict[str, Any]
    _catalog: list[Calendario] | None = None
    _zones: list[str] = []
    _defaults: dict[str, Any] = {}

    async def _async_catalog(self) -> list[Calendario]:
        if self._catalog is None:
            self._catalog = await _async_fetch_catalog(self.hass)
        return self._catalog

    async def _step_calendario(
        self, user_input: dict[str, Any] | None, step_id: str
    ) -> FlowResult | None:
        """Passo scelta calendario. None = vai al passo successivo."""
        errors: dict[str, str] = {}
        try:
            catalog = await self._async_catalog()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Lettura catalogo calendari Gespa fallita")
            catalog = []
            errors["base"] = "cannot_connect"
        if user_input is not None and catalog:
            label = user_input[CONF_CALENDARIO]
            pdf_url = (user_input.get(CONF_PDF_URL) or "").strip()
            chosen = next((c for c in catalog if c.label == label), None)
            url = pdf_url or (chosen.url if chosen else "")
            zones, error = await _async_download_zones(self.hass, url)
            if error is None and zones:
                self._zones = zones
                self._data = {
                    CONF_CALENDARIO: label,
                    CONF_COMUNE: chosen.comune if chosen else label,
                    CONF_PDF_URL: pdf_url,
                }
                return None
            errors["base"] = error or "invalid_pdf"
        options = [
            selector.SelectOptionDict(value=c.label, label=c.label)
            for c in catalog
        ]
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CALENDARIO,
                    default=self._defaults.get(CONF_CALENDARIO, DEFAULT_CALENDARIO),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options, sort=False)
                ),
                vol.Optional(
                    CONF_PDF_URL, default=self._defaults.get(CONF_PDF_URL, "")
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
            }
        )
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id=step_id, data_schema=schema, errors=errors
        )

    def _step_zona(
        self, user_input: dict[str, Any] | None, step_id: str
    ) -> FlowResult | None:
        """Passo scelta zona (solo calendari combinati). None = avanti."""
        if len(self._zones) <= 1:
            self._data[CONF_ZONA] = self._zones[0] if self._zones else ZONA_UNICA
            return None
        if user_input is not None:
            self._data[CONF_ZONA] = user_input[CONF_ZONA]
            return None
        options = [
            selector.SelectOptionDict(value=z, label=f"Zona {z}")
            for z in self._zones
        ]
        default = self._defaults.get(CONF_ZONA, self._zones[0])
        if default not in self._zones:
            default = self._zones[0]
        schema = vol.Schema(
            {
                vol.Required(CONF_ZONA, default=default): selector.SelectSelector(
                    selector.SelectSelectorConfig(options=options)
                )
            }
        )
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id=step_id, data_schema=schema, errors={}
        )

    def _notify_data(self, user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_NOTIFY_ENABLED: user_input[CONF_NOTIFY_ENABLED],
            CONF_NOTIFY_TIME: normalize_notify_time(
                user_input[CONF_NOTIFY_TIME], DEFAULT_NOTIFY_TIME
            ),
            CONF_NOTIFY_TARGETS: user_input.get(CONF_NOTIFY_TARGETS, []),
            CONF_NOTIFY_WHEN_EMPTY: user_input[CONF_NOTIFY_WHEN_EMPTY],
            CONF_CALENDAR_CHANGE_NOTIFY_ENABLED: user_input.get(
                CONF_CALENDAR_CHANGE_NOTIFY_ENABLED, True
            ),
        }

    def _bin_data(self, user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_BIN_REMINDER_ENABLED: user_input[CONF_BIN_REMINDER_ENABLED],
            CONF_BIN_REMINDER_TIME: normalize_notify_time(
                user_input[CONF_BIN_REMINDER_TIME], DEFAULT_BIN_REMINDER_TIME
            ),
            CONF_BIN_RETURN_REMINDER_ENABLED: user_input[
                CONF_BIN_RETURN_REMINDER_ENABLED
            ],
            CONF_BIN_RETURN_REMINDER_TIME: normalize_notify_time(
                user_input[CONF_BIN_RETURN_REMINDER_TIME],
                DEFAULT_BIN_RETURN_REMINDER_TIME,
            ),
            CONF_BIN_REMINDER_TARGETS: user_input.get(
                CONF_BIN_REMINDER_TARGETS, []
            ),
            CONF_BIN_RESET_DAYS: int(
                user_input.get(CONF_BIN_RESET_DAYS, DEFAULT_BIN_RESET_DAYS)
            ),
            # Selezioni vuote restano vuote: nessuna conferma in
            # quella direzione.
            CONF_BIN_OUT_TYPES: [
                t
                for t in user_input.get(CONF_BIN_OUT_TYPES, [])
                if t in WASTE_TYPES
            ],
            CONF_BIN_RETURN_TYPES: [
                t
                for t in user_input.get(CONF_BIN_RETURN_TYPES, [])
                if t in WASTE_TYPES
            ],
        }

    def _diapers_data(self, user_input: dict[str, Any]) -> dict[str, Any]:
        return {
            CONF_DIAPERS_ENABLED: bool(user_input[CONF_DIAPERS_ENABLED]),
            CONF_DIAPERS_TYPES: [
                t
                for t in user_input.get(CONF_DIAPERS_TYPES, [])
                if t in WASTE_TYPES
            ],
            CONF_DIAPERS_NOTE: str(
                user_input.get(CONF_DIAPERS_NOTE) or ""
            ).strip(),
            CONF_DIAPERS_CONFIRM_ENABLED: bool(
                user_input[CONF_DIAPERS_CONFIRM_ENABLED]
            ),
        }

    def _title(self) -> str:
        zona = self._data.get(CONF_ZONA, ZONA_UNICA)
        if zona == ZONA_UNICA:
            return f"Raccolta rifiuti {self._data[CONF_CALENDARIO]}"
        return f"Raccolta rifiuti {self._data[CONF_COMUNE]} Zona {zona}"


class SeritRifiutiConfigFlow(
    _SeritFlowMixin, config_entries.ConfigFlow, domain=DOMAIN
):
    """Config flow: calendario, zona (se combinato), notifica serale."""

    VERSION = 1

    def __init__(self) -> None:
        self._data = {}
        self._catalog = None
        self._zones = []
        self._defaults = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        result = await self._step_calendario(user_input, "user")
        if result is not None:
            return result
        return await self.async_step_zona()

    async def async_step_zona(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        result = self._step_zona(user_input, "zona")
        if result is not None:
            return result
        await self.async_set_unique_id(
            _slug(f"{self._data[CONF_CALENDARIO]}_{self._data[CONF_ZONA]}")
        )
        self._abort_if_unique_id_configured()
        return await self.async_step_notify()

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = _notify_error(user_input)
            if error is None:
                self._data.update(self._notify_data(user_input))
                return self.async_create_entry(title=self._title(), data=self._data)
            errors["base"] = error
        return self.async_show_form(
            step_id="notify",
            data_schema=_notify_schema(
                form_value(user_input, CONF_NOTIFY_ENABLED, True),
                form_value(user_input, CONF_NOTIFY_TIME, DEFAULT_NOTIFY_TIME),
                form_value(user_input, CONF_NOTIFY_TARGETS, []),
                form_value(user_input, CONF_NOTIFY_WHEN_EMPTY, True),
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return SeritRifiutiOptionsFlow(config_entry)


class SeritRifiutiOptionsFlow(_SeritFlowMixin, config_entries.OptionsFlow):
    """Options flow: calendario, zona e notifica serale."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._entry = config_entry
        self._data = {}
        self._catalog = None
        self._zones = []
        self._defaults = {
            CONF_CALENDARIO: self._current(CONF_CALENDARIO, DEFAULT_CALENDARIO),
            CONF_PDF_URL: self._current(CONF_PDF_URL, ""),
            CONF_ZONA: self._current(CONF_ZONA, DEFAULT_ZONA),
        }

    def _current(self, key: str, default: Any) -> Any:
        return effective_option(self._entry.options, self._entry.data, key, default)

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        # Menu: l'orario promemoria si cambia da solo, senza riscaricare
        # il PDF; calendario/zona restano un percorso separato.
        return self.async_show_menu(
            step_id="init", menu_options=["notify", "bidone", "pannolini", "ecocentro", "calendario"]
        )

    def _merged(self, section: dict[str, Any]) -> dict[str, Any]:
        """Salva una sezione conservando tutte le altre, anche svuotate."""
        current = {**self._entry.data, **self._entry.options}
        merged = preserved_options(current, _option_defaults(), ALL_OPTION_KEYS)
        merged.update(self._data)  # calendario/zona se appena scelti
        merged.update(section)
        return merged

    async def async_step_calendario(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        result = await self._step_calendario(user_input, "calendario")
        if result is not None:
            return result
        return await self.async_step_zona()

    async def async_step_zona(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        result = self._step_zona(user_input, "zona")
        if result is not None:
            return result
        return await self.async_step_notify()

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = _notify_error(user_input)
            if error is None:
                # Conserva calendario/zona e conferma bidone correnti
                # (anche se svuotati): cambia solo la notifica serale.
                return self.async_create_entry(
                    title="", data=self._merged(self._notify_data(user_input))
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="notify",
            data_schema=_notify_schema(
                form_value(
                    user_input,
                    CONF_NOTIFY_ENABLED,
                    self._current(CONF_NOTIFY_ENABLED, False),
                ),
                form_value(
                    user_input,
                    CONF_NOTIFY_TIME,
                    self._current(CONF_NOTIFY_TIME, DEFAULT_NOTIFY_TIME),
                ),
                form_value(
                    user_input,
                    CONF_NOTIFY_TARGETS,
                    self._current(CONF_NOTIFY_TARGETS, []),
                ),
                form_value(
                    user_input,
                    CONF_NOTIFY_WHEN_EMPTY,
                    self._current(CONF_NOTIFY_WHEN_EMPTY, True),
                ),
                form_value(
                    user_input,
                    CONF_CALENDAR_CHANGE_NOTIFY_ENABLED,
                    self._current(CONF_CALENDAR_CHANGE_NOTIFY_ENABLED, True),
                ),
            ),
            errors=errors,
        )


    async def async_step_bidone(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = _bin_error(user_input)
            if error is None:
                return self.async_create_entry(
                    title="", data=self._merged(self._bin_data(user_input))
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="bidone",
            data_schema=_bin_schema(
                form_value(
                    user_input,
                    CONF_BIN_REMINDER_ENABLED,
                    self._current(CONF_BIN_REMINDER_ENABLED, False),
                ),
                form_value(
                    user_input,
                    CONF_BIN_REMINDER_TIME,
                    self._current(
                        CONF_BIN_REMINDER_TIME, DEFAULT_BIN_REMINDER_TIME
                    ),
                ),
                form_value(
                    user_input,
                    CONF_BIN_RETURN_REMINDER_ENABLED,
                    self._current(CONF_BIN_RETURN_REMINDER_ENABLED, False),
                ),
                form_value(
                    user_input,
                    CONF_BIN_RETURN_REMINDER_TIME,
                    self._current(
                        CONF_BIN_RETURN_REMINDER_TIME,
                        DEFAULT_BIN_RETURN_REMINDER_TIME,
                    ),
                ),
                form_value(
                    user_input,
                    CONF_BIN_REMINDER_TARGETS,
                    self._current(CONF_BIN_REMINDER_TARGETS, []),
                ),
                form_value(
                    user_input,
                    CONF_BIN_RESET_DAYS,
                    self._current(CONF_BIN_RESET_DAYS, DEFAULT_BIN_RESET_DAYS),
                ),
                form_value(
                    user_input,
                    CONF_BIN_OUT_TYPES,
                    self._current(
                        CONF_BIN_OUT_TYPES,
                        self._current(
                            CONF_BIN_TYPES, list(DEFAULT_BIN_OUT_TYPES)
                        ),
                    ),
                ),
                form_value(
                    user_input,
                    CONF_BIN_RETURN_TYPES,
                    self._current(
                        CONF_BIN_RETURN_TYPES,
                        self._current(
                            CONF_BIN_TYPES, list(DEFAULT_BIN_RETURN_TYPES)
                        ),
                    ),
                ),
            ),
            errors=errors,
        )


    async def async_step_pannolini(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            error = _diapers_error(user_input)
            if error is None:
                return self.async_create_entry(
                    title="", data=self._merged(self._diapers_data(user_input))
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="pannolini",
            data_schema=_diapers_schema(
                form_value(
                    user_input,
                    CONF_DIAPERS_ENABLED,
                    self._current(CONF_DIAPERS_ENABLED, False),
                ),
                form_value(
                    user_input,
                    CONF_DIAPERS_TYPES,
                    self._current(CONF_DIAPERS_TYPES, []),
                ),
                form_value(
                    user_input,
                    CONF_DIAPERS_NOTE,
                    self._current(CONF_DIAPERS_NOTE, ""),
                ),
                form_value(
                    user_input,
                    CONF_DIAPERS_CONFIRM_ENABLED,
                    self._current(CONF_DIAPERS_CONFIRM_ENABLED, True),
                ),
            ),
            errors=errors,
        )


    async def async_step_ecocentro(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        errors: dict[str, str] = {}
        values = {
            key: self._current(key, default)
            for key, default in _option_defaults().items()
            if key.startswith("ecocentro_")
        }
        if user_input is not None:
            data = _ecocentro_data(user_input)
            error = _ecocentro_error(data)
            if error is None:
                return self.async_create_entry(
                    title="", data=self._merged(data)
                )
            errors["base"] = error
            values.update(data)
        return self.async_show_form(
            step_id="ecocentro",
            data_schema=_ecocentro_schema(values),
            errors=errors,
        )
