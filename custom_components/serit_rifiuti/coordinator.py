"""Coordinator: scarica il PDF Gespa (ex Serit), lo parsa e tiene i dati."""

from __future__ import annotations

import datetime
import hashlib
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .calendar_change import (
    change_fingerprint,
    diff_calendar_days,
    merge_changes,
)
from .catalog import async_fetch_catalog, find_candidates
from .confirmation import (
    DEFAULT_RESET_DAYS,
    Records,
    apply_cancel,
    apply_diapers_cancel,
    apply_diapers_out,
    apply_diapers_out_on_date,
    apply_in,
    apply_in_on_date,
    apply_out,
    apply_out_on_date,
    diapers_allowed_on,
    diapers_state,
    diapers_status_of,
    DIAPERS_DA_CONFERMARE,
    expire_records,
    mark_reminder_sent,
    normalize_bin_types,
    relevant_state,
    reminders_due,
)
from .const import DEFAULT_BIN_OUT_TYPES, DEFAULT_BIN_RETURN_TYPES, DOMAIN, TYPE_MAP
from .ecocentri import ecocentri_change_lines, manual_center, parse_ecocentri
from .ics import build_ics, count_events, ics_filename
from .parser import (
    ZONA_UNICA,
    parse_pdf_with_year,
    validate_parsed,
    year_from_url,
)

_LOGGER = logging.getLogger(__name__)

UPDATE_INTERVAL = datetime.timedelta(hours=12)
STORAGE_VERSION = 1


class SeritRifiutiCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Scarica e parsa il calendario PDF, con cache su disco.

    I dati sono un dict {data_iso: {zona: [tipi]}} che accumula gli
    anni parsati: a cavallo d'anno, quando Gespa pubblica il nuovo
    PDF, i giorni residui dell'anno vecchio restano disponibili.
    Se il nuovo PDF non e' leggibile (layout cambiato) la cache
    precedente resta in uso e viene segnalata una issue in Repairs:
    il calendario non si perde mai per un cambio di template.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        calendario: str,
        comune: str,
        zona: str,
        pdf_url: str | None,
        store_key: str,
        bin_reset_days: int = DEFAULT_RESET_DAYS,
        bin_out_types: list[str] | None = None,
        bin_return_types: list[str] | None = None,
        calendar_change_alerts: bool = True,
        diapers_enabled: bool = False,
        diapers_types: list[str] | None = None,
        diapers_note: str = "",
        diapers_confirm_enabled: bool = True,
        ecocentro_mode: str = "auto",
        ecocentro_show: bool = True,
        ecocentro_primary: str = "",
        ecocentro_change_alerts: bool = True,
        ecocentro_manual_name: str = "",
        ecocentro_manual_address: str = "",
        ecocentro_manual_schedule: str = "",
        ecocentro_manual_note: str = "",
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.calendario = calendario
        self.comune = comune
        self.zona = zona
        self.pdf_url = pdf_url or None
        self.source_url: str | None = None
        self._store: Store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.cache.{store_key}"
        )
        self._cache: dict[str, Any] | None = None
        self.entry_id = store_key
        # Conferma bidone fuori/ritirato: Store separato dalla cache
        # calendario, cosi' un refresh del PDF non la azzera mai.
        self.bin_reset_days = max(0, int(bin_reset_days))
        # Liste separate fuori/ritiro; lista vuota salvata = nessuna
        # conferma in quella direzione, assente = default sensato.
        self.bin_out_types = normalize_bin_types(
            bin_out_types, DEFAULT_BIN_OUT_TYPES
        )
        self.bin_return_types = normalize_bin_types(
            bin_return_types, DEFAULT_BIN_RETURN_TYPES
        )
        # Pannolini: spenti di default, nessuna raccolta preselezionata.
        self.diapers_enabled = bool(diapers_enabled)
        self.diapers_types = normalize_bin_types(diapers_types, [])
        self.diapers_note = str(diapers_note or "").strip()
        self.diapers_confirm_enabled = bool(diapers_confirm_enabled)
        # Ecocentro: automatico dal PDF di default, manuale vince sempre.
        self.ecocentro_mode = (
            ecocentro_mode if ecocentro_mode in ("auto", "manual") else "auto"
        )
        self.ecocentro_show = bool(ecocentro_show)
        self.ecocentro_primary = str(ecocentro_primary or "").strip()
        self.ecocentro_change_alerts = bool(ecocentro_change_alerts)
        self.ecocentro_manual_name = str(ecocentro_manual_name or "").strip()
        self.ecocentro_manual_address = str(
            ecocentro_manual_address or ""
        ).strip()
        self.ecocentro_manual_schedule = str(
            ecocentro_manual_schedule or ""
        ).strip()
        self.ecocentro_manual_note = str(ecocentro_manual_note or "").strip()
        self._bin_store: Store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.bidone.{store_key}"
        )
        self.bin_records: Records = {}
        # Impostato da __init__: cancella le notifiche Companion con
        # tag dopo una conferma, da qualunque superficie arrivi.
        self.notification_clear_callback: (
            Callable[[str, datetime.date], Awaitable[None]] | None
        ) = None
        # Avviso cambiamenti PDF ufficiale: impostato da __init__
        # prima del primo refresh. Riceve il payload persistito
        # (differenze, url, id) e restituisce True se consegnato ad
        # almeno un canale; finche' non lo e', resta pendente in
        # cache e viene riprovato, senza duplicati a regime.
        self.calendar_change_alerts = bool(calendar_change_alerts)
        self.calendar_change_callback: (
            Callable[[dict[str, Any]], Awaitable[bool]] | None
        ) = None

    @property
    def device_name(self) -> str:
        if self.zona == ZONA_UNICA or f"Zona {self.zona}" in self.comune:
            return f"Raccolta rifiuti {self.comune}"
        return f"Raccolta rifiuti {self.comune} Zona {self.zona}"

    async def async_load_cache(self) -> None:
        """Carica la cache da disco (se presente) prima del primo refresh."""
        stored = await self._store.async_load()
        if stored and stored.get("days"):
            self._cache = stored
            self.source_url = stored.get("source_url")
            self.data = stored
        bin_stored = await self._bin_store.async_load()
        if isinstance(bin_stored, dict):
            records = bin_stored.get("records")
            if isinstance(records, dict):
                self.bin_records, changed = expire_records(
                    records, dt_util.now().date(), self.bin_reset_days,
                    collections=self._bin_collections(),
                    return_types=self.bin_return_types,
                )
                if changed:
                    await self._async_save_bin_records()

    def _calendar_identity(self) -> dict[str, Any]:
        """Identità del calendario configurato, salvata in cache.

        Se l'utente cambia comune/zona/calendario, la vecchia cache
        non è una base di confronto: niente avviso "cambiato" per un
        calendario semplicemente diverso.
        """
        return {
            "calendario": self.calendario,
            "comune": self.comune,
            "zona": self.zona,
            "pdf_url": self.pdf_url or "",
        }

    async def async_deliver_pending_calendar_change(self) -> bool:
        """Consegna l'avviso cambiamenti pendente, se presente.

        L'avviso resta in cache finché un canale (telefono o notifica
        persistente) non lo accetta: un riavvio o un invio fallito
        non lo perdono, e a consegna avvenuta non si ripete.
        """
        if not self._cache:
            return False
        pending = self._cache.get("pending_calendar_change")
        if not pending:
            return False
        if not self.calendar_change_alerts and not pending.get(
            "ecocentro_changes"
        ):
            self._cache.pop("pending_calendar_change", None)
            await self._store.async_save(self._cache)
            return False
        if self.calendar_change_callback is None:
            return False
        try:
            delivered = await self.calendar_change_callback(dict(pending))
        except Exception:  # noqa: BLE001 - resta pendente, si riprova
            _LOGGER.exception("Avviso cambiamenti calendario non consegnato")
            return False
        if not delivered:
            return False
        current = self._cache.get("pending_calendar_change") or {}
        if current.get("id") == pending.get("id"):
            self._cache.pop("pending_calendar_change", None)
            await self._store.async_save(self._cache)
        return True

    async def _async_discover_pdf_urls(self) -> list[str]:
        """PDF del calendario scelto (Gespa, fallback Serit), per anno.

        L'etichetta salvata in configurazione viene cercata in modo
        tollerante (punteggiatura/accenti/wording cambiati), ma senza
        mai indovinare tra comuni o zone diverse. Restituisce tutti
        gli anni trovati in ordine crescente: l'ultimo e' il
        calendario vigente, i precedenti servono solo a coprire i
        giorni restanti dell'anno in corso quando il nuovo calendario
        viene pubblicato a dicembre.
        """
        session = async_get_clientsession(self.hass)
        catalog = await async_fetch_catalog(session)
        candidates = find_candidates(
            catalog, self.calendario, self.comune, self.zona
        )
        if not candidates:
            raise UpdateFailed(
                f"Calendario '{self.calendario}' non trovato sui siti "
                "Gespa/Serit"
            )
        candidates.sort(key=lambda c: year_from_url(c.url) or 0)
        urls: list[str] = []
        for candidate in candidates:
            if candidate.url not in urls:
                urls.append(candidate.url)
        return urls

    async def _async_download_parse(
        self, url: str
    ) -> tuple[dict[str, Any], int, list[dict[str, Any]], bytes]:
        """Scarica e parsa un PDF; l'anno dei titoli vince sul nome."""
        session = async_get_clientsession(self.hass)
        async with session.get(url) as response:
            response.raise_for_status()
            pdf_bytes = await response.read()
        # Indicazione iniziale dal nome file/anno corrente; se i
        # titoli dei mesi dichiarano un altro anno (nuovo calendario
        # pubblicato a dicembre, es. "...-27.pdf") vince il contenuto
        # e la validazione usa quell'anno.
        year_hint = year_from_url(url) or dt_util.now().year
        (days, year), ecocentri = await self.hass.async_add_executor_job(
            lambda: (
                parse_pdf_with_year(pdf_bytes, year_hint),
                parse_ecocentri(pdf_bytes, self.comune),
            )
        )
        validate_parsed(days, year, self.zona)
        return days, year, ecocentri, pdf_bytes

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            urls = (
                [self.pdf_url]
                if self.pdf_url
                else await self._async_discover_pdf_urls()
            )
            url = urls[-1]
            # Valida prima di toccare la cache: anno completo, zona
            # giusta, raccolte plausibili in ogni colonna. Se il
            # template cambia ancora, qui scatta Repairs e resta la
            # cache; un PDF vecchio leggibile non maschera il guasto
            # del nuovo calendario.
            days, year, ecocentri, pdf_bytes = (
                await self._async_download_parse(url)
            )
            current_year = dt_util.now().year
            if year < current_year:
                raise ValueError(
                    f"Calendario {self.calendario} fermo al {year}: "
                    f"nuovo calendario {current_year} non pubblicato "
                    "o non trovato nel catalogo"
                )
            if year > current_year and len(urls) > 1:
                # Nuovo calendario pubblicato a dicembre: unisci il
                # precedente per i giorni restanti dell'anno in
                # corso (il nuovo vince sulle sovrapposizioni, es.
                # anteprima di gennaio). Un vecchio PDF illeggibile
                # non blocca il nuovo: resta la fusione con la cache.
                older_days: dict[str, Any] = {}
                for older_url in urls[:-1]:
                    try:
                        parsed, older_year, _eco, _bytes = (
                            await self._async_download_parse(older_url)
                        )
                    except Exception as err:  # noqa: BLE001
                        _LOGGER.warning(
                            "Calendario precedente %s non leggibile "
                            "(%s): uso solo il nuovo e la cache",
                            older_url,
                            err,
                        )
                        continue
                    if older_year < year:
                        older_days.update(parsed)
                older_days.update(days)
                days = older_days
        except Exception as err:  # noqa: BLE001 - fallback alla cache
            # Formato PDF cambiato o calendario sparito: segnala in
            # Repairs, cosi' non resta un guasto silenzioso.
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                "calendario_non_leggibile",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="calendario_non_leggibile",
                translation_placeholders={
                    "calendario": self.calendario,
                    "errore": str(err),
                },
            )
            if self._cache:
                _LOGGER.warning(
                    "Aggiornamento calendario rifiuti fallito (%s), uso la cache",
                    err,
                )
                await self.async_deliver_pending_calendar_change()
                return self._cache
            raise UpdateFailed(f"Impossibile leggere il calendario rifiuti: {err}") from err

        # Avviso cambiamenti: confronto con la cache precedente solo
        # se esiste già (primo download = nessuna base, nessun
        # avviso) e riguarda lo stesso calendario configurato. Le
        # cache create prima di questa versione non hanno identità:
        # sono l'ultimo calendario scaricato per questa entry, quindi
        # il confronto resta valido e coglie anche un cambio PDF
        # avvenuto mentre HA era spento o prima dell'aggiornamento.
        old_cache = self._cache or {}
        identity = self._calendar_identity()
        same_calendar = old_cache.get("identity") in (None, identity)
        pdf_sha256 = hashlib.sha256(pdf_bytes).hexdigest()
        changes = (
            diff_calendar_days(
                old_cache.get("days"), days, self.zona,
                dt_util.now().date(),
            )
            if self.calendar_change_alerts and same_calendar
            else []
        )
        if (
            old_cache.get("pdf_sha256")
            and old_cache["pdf_sha256"] != pdf_sha256
            and not changes
        ):
            _LOGGER.info(
                "PDF calendario rifiuti cambiato (%s) ma raccolte "
                "future invariate: nessun avviso",
                url,
            )
        old_ecocentri = old_cache.get("ecocentri") or []
        ecocentro_recognized = bool(ecocentri)
        if not ecocentri and same_calendar:
            # Formato cambiato: restano gli ultimi orari validi.
            ecocentri = old_ecocentri
        if self.ecocentro_mode == "auto" and self.ecocentro_show:
            if ecocentro_recognized:
                ir.async_delete_issue(
                    self.hass, DOMAIN, "ecocentro_non_riconosciuto"
                )
            else:
                ir.async_create_issue(
                    self.hass,
                    DOMAIN,
                    "ecocentro_non_riconosciuto",
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key="ecocentro_non_riconosciuto",
                    translation_placeholders={"calendario": self.calendario},
                )
        else:
            ir.async_delete_issue(
                self.hass, DOMAIN, "ecocentro_non_riconosciuto"
            )
        ecocentro_changes = (
            ecocentri_change_lines(old_ecocentri, ecocentri)
            if (
                self.ecocentro_change_alerts
                and self.ecocentro_mode == "auto"
                and same_calendar
                and old_ecocentri
                and ecocentro_recognized
            )
            else []
        )
        merged: dict[str, Any] = {}
        if self._cache:
            merged.update(self._cache.get("days", {}))
        merged.update(days)
        # Tieni solo l'anno corrente e il precedente.
        current_year = dt_util.now().year
        merged = {
            day: value
            for day, value in merged.items()
            if int(day[:4]) >= current_year - 1
        }
        ir.async_delete_issue(self.hass, DOMAIN, "calendario_non_leggibile")
        data: dict[str, Any] = {
            "days": merged,
            "source_url": url,
            "year": year,
            # Ultimo aggiornamento calendario riuscito (phone_api
            # widget): in fallback cache resta quello precedente.
            "updated_at": dt_util.now().isoformat(timespec="seconds"),
            "pdf_sha256": pdf_sha256,
            "identity": identity,
            "ecocentri": ecocentri,
            "ecocentri_recognized": ecocentro_recognized,
            "ecocentri_updated_at": (
                dt_util.now().isoformat(timespec="seconds")
                if ecocentro_recognized
                else old_cache.get("ecocentri_updated_at")
            ),
        }
        pending = (
            old_cache.get("pending_calendar_change")
            if same_calendar
            and (self.calendar_change_alerts or self.ecocentro_change_alerts)
            else None
        )
        if changes or ecocentro_changes:
            merged_changes = merge_changes(
                (pending or {}).get("changes", []),
                changes if self.calendar_change_alerts else [],
            )
            merged_ecocentro = list(dict.fromkeys([
                *(pending or {}).get("ecocentro_changes", []),
                *ecocentro_changes,
            ]))
            pending = (
                {
                    "id": change_fingerprint({
                        "changes": merged_changes,
                        "ecocentro_changes": merged_ecocentro,
                    }),
                    "changes": merged_changes,
                    "ecocentro_changes": merged_ecocentro,
                    "source_url": url,
                    "year": year,
                    "detected_at": dt_util.now().isoformat(
                        timespec="seconds"
                    ),
                }
                if merged_changes or merged_ecocentro
                else None
            )
        if pending:
            data["pending_calendar_change"] = pending
        self._cache = data
        self.source_url = url
        await self._store.async_save(data)
        if pending:
            _LOGGER.info(
                "Calendario rifiuti cambiato: %d date future "
                "modificate, %d cambiamenti ecocentro (%s)",
                len(pending.get("changes", [])),
                len(pending.get("ecocentro_changes", [])),
                url,
            )
            await self.async_deliver_pending_calendar_change()
        return data

    def collections_on(self, date: datetime.date) -> list[str]:
        """Tipi di rifiuto raccolti nella zona configurata in una data.

        Nomi minuscoli (secco, umido, carta, plastica, verde...);
        "plastica e lattine" e' esposto come sola "plastica".
        """
        if not self.data:
            return []
        entry = self.data.get("days", {}).get(date.isoformat(), {})
        raw = entry.get(self.zona)
        if raw is None:
            # Calendario diventato a zona unica (o PDF separato per
            # zona): usa l'unica zona presente invece di restare vuoti.
            raw = entry.get(ZONA_UNICA, [])
        types: list[str] = []
        for item in raw:
            mapped = TYPE_MAP.get(item, item.lower())
            if mapped == "lattine" and "plastica" in types:
                continue
            if mapped not in types:
                types.append(mapped)
        return types

    def next_collection(
        self, from_date: datetime.date
    ) -> tuple[datetime.date, list[str]] | None:
        """Prossima data con raccolta (da from_date inclusa) e i suoi tipi."""
        upcoming = self.upcoming_collections(from_date, limit=1)
        return upcoming[0] if upcoming else None

    def upcoming_collections(
        self, from_date: datetime.date, limit: int = 8
    ) -> list[tuple[datetime.date, list[str]]]:
        """Prossime raccolte da from_date inclusa, al massimo limit."""
        if not self.data or limit <= 0:
            return []
        result: list[tuple[datetime.date, list[str]]] = []
        for offset in range(0, 370):
            date = from_date + datetime.timedelta(days=offset)
            types = self.collections_on(date)
            if types:
                result.append((date, types))
                if len(result) >= limit:
                    break
        return result

    @property
    def calendar_until(self) -> datetime.date | None:
        """Ultima data presente nel calendario scaricato, se nota."""
        if not self.data:
            return None
        dates = []
        for value in self.data.get("days", {}):
            try:
                dates.append(datetime.date.fromisoformat(value))
            except (TypeError, ValueError):
                continue
        return max(dates) if dates else None


    # -- raccolte in finestra / export ICS -----------------------------

    def collections_between(
        self, start: datetime.date, end: datetime.date
    ) -> dict[datetime.date, list[str]]:
        """Raccolte (solo giorni con ritiro) tra start ed end inclusi."""
        result: dict[datetime.date, list[str]] = {}
        date = start
        while date <= end:
            types = self.collections_on(date)
            if types:
                result[date] = types
            date += datetime.timedelta(days=1)
        return result

    @property
    def ics_path(self) -> str:
        """Percorso dell'endpoint ICS autenticato per questa entry."""
        return f"/api/{DOMAIN}/{self.entry_id}/calendario.ics"

    def ics_export(
        self,
        timezone_name: str | None,
        past_days: int = 30,
        future_days: int = 400,
    ) -> tuple[str, str, int]:
        """(testo ICS, nome file, numero eventi) generato dai dati correnti.

        Generato al volo a ogni richiesta: nessun file in www (sarebbe
        pubblico) e nessun dato stantio; UID stabili, niente duplicati
        a ogni riesportazione/abbonamento.
        """
        today = dt_util.now().date()
        collections = self.collections_between(
            today - datetime.timedelta(days=past_days),
            today + datetime.timedelta(days=future_days),
        )
        text = build_ics(
            collections,
            calendar_name=self.device_name,
            place=self.device_name.removeprefix("Raccolta rifiuti "),
            timezone_name=timezone_name,
            dtstamp=dt_util.utcnow(),
            uid_scope=self.entry_id,
        )
        return text, ics_filename(self.device_name), count_events(text)

    def ecocentri_state(self) -> dict[str, Any]:
        """Orari ecocentro per card: manuale vince, poi PDF/cache."""
        if not self.ecocentro_show:
            return {"show": False, "centers": []}
        data = self.data or {}
        if self.ecocentro_mode == "manual":
            try:
                centers = [manual_center(
                    self.ecocentro_manual_name,
                    self.ecocentro_manual_address,
                    self.ecocentro_manual_schedule,
                    self.ecocentro_manual_note,
                )]
            except ValueError:
                centers = []
            return {
                "show": bool(centers),
                "mode": "manual",
                "recognized": bool(centers),
                "centers": centers,
                "primary": self.ecocentro_primary,
                "source_url": None,
                "year": None,
                "updated_at": None,
            }
        centers = list(data.get("ecocentri") or [])
        if self.ecocentro_primary:
            centers.sort(
                key=lambda c: c.get("name") != self.ecocentro_primary
            )
        return {
            "show": bool(centers),
            "mode": "auto",
            "recognized": bool(data.get("ecocentri_recognized")),
            "centers": centers,
            "primary": self.ecocentro_primary,
            "source_url": data.get("source_url") or self.source_url,
            "year": data.get("year"),
            "updated_at": data.get("ecocentri_updated_at"),
        }

    # -- conferma bidone fuori/ritirato -------------------------------

    def _bin_collections(self) -> dict[datetime.date, list[str]]:
        today = dt_util.now().date()
        return self.collections_between(
            today - datetime.timedelta(days=self.bin_reset_days + 2),
            today + datetime.timedelta(days=370),
        )

    def bin_state(self) -> dict[str, Any]:
        """Stato corrente del bidone (vedi confirmation.relevant_state)."""
        state = relevant_state(
            self.bin_records,
            self._bin_collections(),
            dt_util.now().date(),
            self.bin_reset_days,
            out_types=self.bin_out_types,
            return_types=self.bin_return_types,
        )
        state["pannolini"] = self.diapers_state()
        return state

    def diapers_state(self) -> dict[str, Any]:
        return diapers_state(
            self.bin_records,
            self._bin_collections(),
            dt_util.now().date(),
            enabled=self.diapers_enabled,
            diapers_types=self.diapers_types,
            confirm_enabled=self.diapers_confirm_enabled,
            note=self.diapers_note,
        )

    def diapers_allowed(self, date: datetime.date) -> bool:
        return self.diapers_enabled and diapers_allowed_on(
            self._bin_collections(), date, self.diapers_types
        )

    def diapers_pending(self, date: datetime.date) -> bool:
        return bool(
            self.diapers_confirm_enabled
            and self.diapers_allowed(date)
            and diapers_status_of(self.bin_records, date)
            == DIAPERS_DA_CONFERMARE
        )

    async def _async_save_bin_records(self) -> None:
        await self._bin_store.async_save({"records": self.bin_records})

    async def async_bin_action(self, action: str) -> datetime.date | None:
        """Applica segna fuori/ritirato/annulla e persiste subito."""
        today = dt_util.now().date()
        collections = self._bin_collections()
        now_iso = dt_util.now().isoformat(timespec="seconds")
        if action == "fuori":
            records, date = apply_out(
                self.bin_records, collections, today, now_iso,
                out_types=self.bin_out_types, return_types=self.bin_return_types
            )
        elif action == "rientrato":
            records, date = apply_in(
                self.bin_records, collections, today, now_iso,
                out_types=self.bin_out_types, return_types=self.bin_return_types
            )
        elif action == "annulla":
            records, date = apply_cancel(
                self.bin_records,
                collections,
                today,
                self.bin_reset_days,
                out_types=self.bin_out_types,
                return_types=self.bin_return_types,
            )
        elif action == "pannolini_fuori":
            if not (self.diapers_enabled and self.diapers_confirm_enabled):
                return None
            records, date = apply_diapers_out(
                self.bin_records, collections, today, now_iso,
                diapers_types=self.diapers_types,
            )
        elif action == "pannolini_annulla":
            if not (self.diapers_enabled and self.diapers_confirm_enabled):
                return None
            records, date = apply_diapers_cancel(
                self.bin_records, collections, today,
                diapers_types=self.diapers_types,
            )
        else:
            raise ValueError(f"Azione bidone sconosciuta: {action}")
        if date is not None:
            self.bin_records = records
            await self._async_save_bin_records()
            self.async_update_listeners()
            if action in ("fuori", "rientrato", "pannolini_fuori") and self.notification_clear_callback:
                direction = {
                    "fuori": "fuori",
                    "rientrato": "rientro",
                    "pannolini_fuori": "pannolini",
                }[action]
                await self.notification_clear_callback(direction, date)
        return date

    async def async_bin_action_on_date(
        self, direction: str, date: datetime.date
    ) -> datetime.date | None:
        """Conferma da pulsante notifica: solo la raccolta indicata."""
        today = dt_util.now().date()
        collections = self._bin_collections()
        now_iso = dt_util.now().isoformat(timespec="seconds")
        if direction == "fuori":
            records, confirmed = apply_out_on_date(
                self.bin_records, collections, date, today, now_iso,
                out_types=self.bin_out_types,
                return_types=self.bin_return_types,
            )
        elif direction == "rientro":
            records, confirmed = apply_in_on_date(
                self.bin_records, collections, date, today, now_iso,
                self.bin_reset_days,
                out_types=self.bin_out_types,
                return_types=self.bin_return_types,
            )
        elif direction == "pannolini":
            if not (self.diapers_enabled and self.diapers_confirm_enabled):
                return None
            records, confirmed = apply_diapers_out_on_date(
                self.bin_records, collections, date, today, now_iso,
                diapers_types=self.diapers_types,
            )
        else:
            return None
        if confirmed is None:
            return None
        self.bin_records = records
        await self._async_save_bin_records()
        self.async_update_listeners()
        if self.notification_clear_callback:
            await self.notification_clear_callback(direction, confirmed)
        return confirmed

    async def async_expire_bin_records(self) -> bool:
        """Reset automatico a raccolta conclusa; True se cambiato."""
        records, changed = expire_records(
            self.bin_records, dt_util.now().date(), self.bin_reset_days,
            collections=self._bin_collections(),
            return_types=self.bin_return_types,
        )
        if changed:
            self.bin_records = records
            await self._async_save_bin_records()
            self.async_update_listeners()
        return changed

    def bin_reminders_due(
        self,
        now: datetime.datetime,
        *,
        out_enabled: bool,
        out_time: datetime.time,
        in_enabled: bool,
        in_time: datetime.time,
    ) -> list[dict[str, Any]]:
        return reminders_due(
            self.bin_records,
            self._bin_collections(),
            now,
            out_enabled=out_enabled,
            out_time=out_time,
            in_enabled=in_enabled,
            in_time=in_time,
            reset_days=self.bin_reset_days,
            out_types=self.bin_out_types,
            return_types=self.bin_return_types,
            diapers_enabled=self.diapers_enabled,
            diapers_types=self.diapers_types,
            diapers_confirm_enabled=self.diapers_confirm_enabled,
        )

    async def async_mark_bin_reminder_sent(
        self,
        tipo: str,
        date: datetime.date,
        *,
        rifiuti: list[str] | None = None,
        pannolini: bool = False,
    ) -> None:
        self.bin_records = mark_reminder_sent(
            self.bin_records, tipo, date, dt_util.now().date(),
            rifiuti=rifiuti, pannolini=pannolini,
        )
        await self._async_save_bin_records()
