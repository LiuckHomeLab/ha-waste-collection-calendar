"""Test API interna phone_api (widget Habix Home), fuori da HA.

Il coordinator finto riusa la logica reale di confirmation.py
(relevant_state, apply_out_on_date, apply_in_on_date,
diapers_allowed_on): i test verificano il contratto phone_api,
non una copia delle regole.
"""

import datetime as dt
import json
import pathlib
import sys
import unittest

sys.path.insert(
    0,
    str(
        pathlib.Path(__file__).resolve().parents[1]
        / "custom_components"
        / "serit_rifiuti"
    ),
)

from confirmation import (  # noqa: E402
    apply_in_on_date,
    apply_out_on_date,
    diapers_allowed_on,
    relevant_state,
)
from phone_api import WastePhoneApi, date_label, type_view  # noqa: E402

# Raccolte: lunedì 21 (umido+carta), giovedì 24 (secco), lunedì 28.
COLLECTIONS = {
    dt.date(2026, 12, 21): ["umido", "carta"],
    dt.date(2026, 12, 24): ["secco"],
    dt.date(2026, 12, 28): ["plastica"],
}
UPDATED = "2026-12-20T08:00:00+01:00"


class FakeCoordinator:
    """Stessa interfaccia usata da phone_api, logica reale."""

    def __init__(
        self,
        today,
        records=None,
        collections=None,
        out_types=None,
        return_types=None,
        diapers_enabled=False,
        diapers_types=None,
        data="default",
    ):
        self.entry_id = "entry-1"
        self.today = today
        self.bin_records = records or {}
        self.collections = COLLECTIONS if collections is None else collections
        self.bin_out_types = out_types
        self.bin_return_types = return_types
        self.bin_reset_days = 2
        self.diapers_enabled = diapers_enabled
        self.diapers_types = diapers_types or []
        self.data = (
            {"days": {"2026-12-21": {}}, "updated_at": UPDATED}
            if data == "default"
            else data
        )
        self.actions = []

    def bin_state(self):
        return relevant_state(
            self.bin_records,
            self.collections,
            self.today,
            self.bin_reset_days,
            out_types=self.bin_out_types,
            return_types=self.bin_return_types,
        )

    def diapers_allowed(self, date):
        return self.diapers_enabled and diapers_allowed_on(
            self.collections, date, self.diapers_types
        )

    async def async_bin_action_on_date(self, direction, date):
        self.actions.append((direction, date))
        now_iso = f"{self.today.isoformat()}T20:00:00+01:00"
        if direction == "fuori":
            records, confirmed = apply_out_on_date(
                self.bin_records, self.collections, date, self.today,
                now_iso, out_types=self.bin_out_types,
                return_types=self.bin_return_types,
            )
        else:
            records, confirmed = apply_in_on_date(
                self.bin_records, self.collections, date, self.today,
                now_iso, self.bin_reset_days,
                out_types=self.bin_out_types,
                return_types=self.bin_return_types,
            )
        if confirmed is not None:
            self.bin_records = records
        return confirmed


def make_api(coordinator):
    return WastePhoneApi(
        coordinator,
        now_provider=lambda: dt.datetime.combine(
            coordinator.today, dt.time(20, 0),
            tzinfo=dt.timezone(dt.timedelta(hours=1)),
        ),
    )


class SummaryTest(unittest.IsolatedAsyncioTestCase):
    async def test_eve_da_mettere_fuori(self):
        # Domenica sera: domani umido+carta, pannolini con umido.
        coord = FakeCoordinator(
            dt.date(2026, 12, 20),
            diapers_enabled=True, diapers_types=["umido"],
        )
        summary = await make_api(coord).async_summary("user-1")
        json.dumps(summary)  # contratto JSON-serializzabile
        self.assertTrue(summary["available"])
        self.assertTrue(summary["configured"])
        self.assertEqual(summary["updated_at"], UPDATED)
        nxt = summary["next"]
        self.assertEqual(nxt["date"], "2026-12-21")
        self.assertEqual(nxt["label"], "Domani")
        self.assertEqual(
            nxt["types"],
            [
                {"id": "umido", "name": "Umido",
                 "color": "#8D6E63", "icon": "🍌"},
                {"id": "carta", "name": "Carta",
                 "color": "#3B82F6", "icon": "📄"},
            ],
        )
        self.assertTrue(nxt["diapers"])
        self.assertEqual(nxt["state"], "da_mettere_fuori")
        self.assertTrue(nxt["can_mark_out"])
        self.assertFalse(nxt["can_mark_returned"])
        self.assertNotIn("ecocentri", json.dumps(summary))

    async def test_future_collection_not_yet_actionable(self):
        # Martedì: prossima giovedì, troppo presto per segnare fuori.
        coord = FakeCoordinator(dt.date(2026, 12, 22))
        summary = await make_api(coord).async_summary("user-1")
        nxt = summary["next"]
        self.assertEqual(nxt["date"], "2026-12-24")
        self.assertEqual(nxt["label"], "giovedì 24 dicembre")
        self.assertEqual(nxt["state"], "da_mettere_fuori")
        self.assertFalse(nxt["can_mark_out"])
        self.assertFalse(nxt["can_mark_returned"])
        self.assertFalse(nxt["diapers"])

    async def test_no_collection_and_no_data(self):
        coord = FakeCoordinator(dt.date(2026, 12, 20), collections={})
        nxt = (await make_api(coord).async_summary())["next"]
        self.assertEqual(nxt["date"], None)
        self.assertEqual(nxt["label"], "Nessuna raccolta")
        self.assertEqual(nxt["types"], [])
        self.assertEqual(nxt["state"], "nessuna")
        self.assertFalse(nxt["can_mark_out"])
        # Calendario mai scaricato: dichiarato, non inventato.
        coord = FakeCoordinator(
            dt.date(2026, 12, 20), collections={}, data=None
        )
        summary = await make_api(coord).async_summary()
        self.assertFalse(summary["available"])
        self.assertTrue(summary["configured"])
        self.assertIsNone(summary["updated_at"])

    async def test_out_types_emptied_means_nessuna(self):
        # Selezione fuori svuotata dall'utente: nessuna conferma.
        coord = FakeCoordinator(dt.date(2026, 12, 20), out_types=[])
        nxt = (await make_api(coord).async_summary())["next"]
        self.assertEqual(nxt["date"], "2026-12-21")
        self.assertEqual(nxt["state"], "nessuna")
        self.assertFalse(nxt["can_mark_out"])

    async def test_labels_and_type_view(self):
        today = dt.date(2026, 12, 23)
        self.assertEqual(date_label(today, today), "Oggi")
        self.assertEqual(
            date_label(dt.date(2026, 12, 22), today), "Ieri")
        self.assertEqual(
            date_label(dt.date(2026, 12, 28), today),
            "lunedì 28 dicembre",
        )
        self.assertEqual(type_view("plastica")["color"], "#F5B301")
        self.assertEqual(type_view("sconosciuto")["icon"], "🗑️")


class ActionsTest(unittest.IsolatedAsyncioTestCase):
    async def test_mark_out_idempotent_then_returned_after_collection(self):
        coord = FakeCoordinator(dt.date(2026, 12, 20))
        api = make_api(coord)
        summary = await api.async_mark_out("user-1")
        self.assertEqual(summary["next"]["state"], "fuori")
        self.assertFalse(summary["next"]["can_mark_out"])
        # Vigilia: ritirato non ancora coerente.
        self.assertFalse(summary["next"]["can_mark_returned"])
        with self.assertRaises(ValueError):
            await api.async_mark_returned("user-1")
        # Idempotente: nessuna seconda azione, orario invariato.
        fuori_il = coord.bin_records["2026-12-21"]["fuori_il"]
        summary = await api.async_mark_out("user-2")
        self.assertEqual(summary["next"]["state"], "fuori")
        self.assertEqual(coord.actions, [("fuori", dt.date(2026, 12, 21))])
        self.assertEqual(
            coord.bin_records["2026-12-21"]["fuori_il"], fuori_il)
        # Giorno di raccolta: ritirabile, poi idempotente.
        coord.today = dt.date(2026, 12, 21)
        summary = await api.async_summary()
        self.assertTrue(summary["next"]["can_mark_returned"])
        summary = await api.async_mark_returned("user-1")
        # Ciclo di oggi chiuso: il widget mostra "ritirato" oggi
        # (come la chip in card), da domani guarda alla prossima.
        self.assertEqual(summary["next"]["date"], "2026-12-21")
        self.assertEqual(summary["next"]["state"], "ritirato")
        self.assertEqual(
            coord.bin_records["2026-12-21"]["stato"], "rientrato")
        # Ritirato ripetuto: idempotente, nessuna nuova azione.
        actions = list(coord.actions)
        summary = await api.async_mark_returned("user-1")
        self.assertEqual(summary["next"]["state"], "ritirato")
        self.assertEqual(coord.actions, actions)

    async def test_returned_idempotent_when_cycle_closed(self):
        # Raccolta di oggi ritirata e nessuna domani: stato ritirato,
        # ripetere è un no-op con riassunto.
        coord = FakeCoordinator(
            dt.date(2026, 12, 21),
            records={"2026-12-21": {"stato": "rientrato"}},
            collections={dt.date(2026, 12, 21): ["umido"]},
        )
        api = make_api(coord)
        summary = await api.async_summary()
        self.assertEqual(summary["next"]["state"], "ritirato")
        self.assertFalse(summary["next"]["can_mark_out"])
        self.assertFalse(summary["next"]["can_mark_returned"])
        summary = await api.async_mark_returned("user-1")
        self.assertEqual(summary["next"]["state"], "ritirato")
        self.assertEqual(coord.actions, [])
        # Fuori dopo ritirato: non coerente.
        with self.assertRaises(ValueError):
            await api.async_mark_out("user-1")

    async def test_returned_before_out_rejected(self):
        coord = FakeCoordinator(dt.date(2026, 12, 21))
        api = make_api(coord)
        summary = await api.async_summary()
        self.assertEqual(summary["next"]["state"], "da_mettere_fuori")
        self.assertTrue(summary["next"]["can_mark_out"])
        with self.assertRaises(ValueError) as ctx:
            await api.async_mark_returned("user-1")
        self.assertIn("non risulta fuori", str(ctx.exception))
        self.assertEqual(coord.bin_records, {})
        self.assertEqual(coord.actions, [])

    async def test_mark_out_too_early_rejected(self):
        coord = FakeCoordinator(dt.date(2026, 12, 22))
        api = make_api(coord)
        with self.assertRaises(ValueError) as ctx:
            await api.async_mark_out("user-1")
        self.assertIn("troppo presto", str(ctx.exception))
        self.assertEqual(coord.bin_records, {})

    async def test_overdue_return_within_grace(self):
        # Fuori da lunedì, mercoledì ancora da ritirare (grazia 2).
        coord = FakeCoordinator(
            dt.date(2026, 12, 23),
            records={"2026-12-21": {"stato": "fuori"}},
            collections={dt.date(2026, 12, 21): ["umido"]},
            diapers_enabled=True, diapers_types=["umido"],
        )
        api = make_api(coord)
        summary = await api.async_summary()
        nxt = summary["next"]
        self.assertEqual(nxt["date"], "2026-12-21")
        self.assertEqual(nxt["label"], "lunedì 21 dicembre")
        self.assertEqual(nxt["state"], "fuori")
        self.assertTrue(nxt["can_mark_returned"])
        # Pannolini passati non si ripropongono nel ritiro.
        self.assertFalse(nxt["diapers"])
        # Fuori ripetuto in ritardo: idempotente.
        summary = await api.async_mark_out("user-1")
        self.assertEqual(summary["next"]["state"], "fuori")
        self.assertEqual(coord.actions, [])
        summary = await api.async_mark_returned("user-1")
        self.assertEqual(summary["next"]["state"], "nessuna")
        self.assertIsNone(summary["next"]["date"])

    async def test_only_out_type_no_return(self):
        # Plastica (sacco): fuori la vigilia, nessun ritiro chiesto.
        coord = FakeCoordinator(
            dt.date(2026, 12, 27),
            collections={dt.date(2026, 12, 28): ["plastica"]},
        )
        api = make_api(coord)
        summary = await api.async_mark_out("user-1")
        self.assertEqual(summary["next"]["state"], "fuori")
        coord.today = dt.date(2026, 12, 28)
        summary = await api.async_summary()
        self.assertEqual(summary["next"]["state"], "fuori")
        self.assertFalse(summary["next"]["can_mark_returned"])
        with self.assertRaises(ValueError) as ctx:
            await api.async_mark_returned("user-1")
        self.assertIn("non è previsto un ritiro", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
