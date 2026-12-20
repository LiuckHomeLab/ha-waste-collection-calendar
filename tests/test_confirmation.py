"""Test conferma bidone fuori/ritirato, fuori da HA."""

import datetime as dt
import pathlib
import sys

sys.path.insert(
    0,
    str(
        pathlib.Path(__file__).resolve().parents[1]
        / "custom_components"
        / "serit_rifiuti"
    ),
)

from confirmation import (  # noqa: E402
    apply_cancel,
    apply_in,
    apply_out,
    build_bin_reminder,
    expire_records,
    mark_reminder_sent,
    relevant_state,
    reminders_due,
)

# Raccolte lunedì 21 e giovedì 24 dicembre 2026.
COLLECTIONS = {
    dt.date(2026, 12, 21): ["umido", "carta"],
    dt.date(2026, 12, 24): ["umido"],
    dt.date(2026, 12, 28): ["secco"],
}
NOW = "2026-12-20T20:00:00+01:00"


def test_relevant_state_windows():
    # Domenica sera: domani raccolta, da confermare fuori.
    state = relevant_state({}, COLLECTIONS, dt.date(2026, 12, 20))
    assert state["stato"] == "da_confermare"
    assert state["data"] == dt.date(2026, 12, 21)
    assert state["azione"] == "porta_fuori"
    # Martedì: nessuna raccolta attiva, prossima giovedì.
    state = relevant_state({}, COLLECTIONS, dt.date(2026, 12, 22))
    assert state["stato"] == "nessuna_raccolta"
    assert state["prossima_data"] == dt.date(2026, 12, 24)
    assert state["prossima_rifiuti"] == ["umido"]


def test_out_in_cycle_and_persistence_shape():
    records, date = apply_out({}, COLLECTIONS, dt.date(2026, 12, 20), NOW)
    assert date == dt.date(2026, 12, 21)
    assert records["2026-12-21"]["stato"] == "fuori"
    assert records["2026-12-21"]["fuori_il"] == NOW
    # Idempotente: secondo segna fuori non sposta l'orario.
    records2, _ = apply_out(
        records, COLLECTIONS, dt.date(2026, 12, 20), "2026-12-20T21:00:00+01:00"
    )
    assert records2["2026-12-21"]["fuori_il"] == NOW
    # Giorno del ritiro: fuori, azione ritira.
    state = relevant_state(records, COLLECTIONS, dt.date(2026, 12, 21))
    assert state["stato"] == "fuori" and state["azione"] == "riporta_dentro"
    # Ritirato chiude il ciclo; resta visibile il giorno stesso.
    records, date = apply_in(
        records, COLLECTIONS, dt.date(2026, 12, 21), "2026-12-21T18:00:00+01:00"
    )
    assert date == dt.date(2026, 12, 21)
    state = relevant_state(records, COLLECTIONS, dt.date(2026, 12, 21))
    assert state["stato"] == "rientrato" and state["azione"] == "nessuna"
    # Mercoledì sera tocca alla raccolta di giovedì.
    state = relevant_state(records, COLLECTIONS, dt.date(2026, 12, 23))
    assert state["data"] == dt.date(2026, 12, 24)
    assert state["stato"] == "da_confermare"


def test_in_without_out_and_cancel():
    # Ritiro senza conferma fuori: chiude comunque il ciclo di oggi.
    records, date = apply_in({}, COLLECTIONS, dt.date(2026, 12, 21), NOW)
    assert date == dt.date(2026, 12, 21)
    assert records["2026-12-21"]["stato"] == "rientrato"
    # Nessun bidone fuori in un giorno senza raccolta: niente da fare.
    records2, date2 = apply_in({}, COLLECTIONS, dt.date(2026, 12, 22), NOW)
    assert date2 is None and records2 == {}
    # Annulla torna da confermare.
    records, _ = apply_out({}, COLLECTIONS, dt.date(2026, 12, 20), NOW)
    records, date = apply_cancel(records, COLLECTIONS, dt.date(2026, 12, 20))
    assert date == dt.date(2026, 12, 21) and records == {}


def test_overdue_return_and_auto_reset():
    records, _ = apply_out({}, COLLECTIONS, dt.date(2026, 12, 20), NOW)
    # Martedì (giorno dopo): ancora da ritirare, priorità sulla prossima.
    state = relevant_state(records, COLLECTIONS, dt.date(2026, 12, 22))
    assert state["stato"] == "fuori" and state["data"] == dt.date(2026, 12, 21)
    # Oltre la grazia (2 giorni): reset automatico.
    expired, changed = expire_records(records, dt.date(2026, 12, 24), 2)
    assert changed and expired == {}
    # Dentro la grazia non si azzera.
    kept, changed = expire_records(records, dt.date(2026, 12, 23), 2)
    assert not changed and kept == records
    # Mai confermato (solo flag promemoria): azzerato il giorno dopo.
    pending = mark_reminder_sent({}, "fuori", dt.date(2026, 12, 21),
                                 dt.date(2026, 12, 20))
    expired, changed = expire_records(pending, dt.date(2026, 12, 22), 2)
    assert changed and expired == {}
    # Storico ritirato: tenuto 30 giorni, poi pulito.
    done = {"2026-12-21": {"stato": "rientrato"}}
    kept, _ = expire_records(done, dt.date(2027, 1, 20), 2)
    assert kept == done
    expired, _ = expire_records(done, dt.date(2027, 1, 21), 2)
    assert expired == {}


def _due(records, now, **kwargs):
    defaults = dict(
        out_enabled=True,
        out_time=dt.time(21, 30),
        in_enabled=True,
        in_time=dt.time(19, 0),
    )
    defaults.update(kwargs)
    return reminders_due(records, COLLECTIONS, now, **defaults)


def test_out_reminder_once_and_morning_catchup():
    evening = dt.datetime(2026, 12, 20, 21, 45)
    due = _due({}, evening)
    assert [(d["tipo"], d["data"]) for d in due] == [
        ("fuori", dt.date(2026, 12, 21))
    ]
    # Prima dell'orario: niente.
    assert _due({}, dt.datetime(2026, 12, 20, 21, 0)) == []
    # Già inviato: niente duplicati.
    sent = mark_reminder_sent({}, "fuori", dt.date(2026, 12, 21),
                              dt.date(2026, 12, 20))
    assert _due(sent, evening) == []
    # Confermato fuori: niente promemoria.
    records, _ = apply_out({}, COLLECTIONS, dt.date(2026, 12, 20), NOW)
    assert _due(records, evening) == []
    # HA spento la sera: recupero la mattina del ritiro, una volta.
    due = _due({}, dt.datetime(2026, 12, 21, 7, 0))
    assert [(d["tipo"], d["data"]) for d in due] == [
        ("fuori", dt.date(2026, 12, 21))
    ]
    assert _due({}, dt.datetime(2026, 12, 21, 15, 0)) == []
    # Disattivato: mai.
    assert _due({}, evening, out_enabled=False) == []


def test_return_reminder_daily_until_in():
    records, _ = apply_out({}, COLLECTIONS, dt.date(2026, 12, 20), NOW)
    # Giorno del ritiro dopo le 19: promemoria ritiro.
    due = _due(records, dt.datetime(2026, 12, 21, 19, 30))
    assert [(d["tipo"], d["data"]) for d in due] == [
        ("rientro", dt.date(2026, 12, 21))
    ]
    # Inviato oggi: non si ripete oggi, riparte domani se ancora fuori.
    sent = mark_reminder_sent(records, "rientro", dt.date(2026, 12, 21),
                              dt.date(2026, 12, 21))
    assert _due(sent, dt.datetime(2026, 12, 21, 20, 0)) == []
    due = _due(sent, dt.datetime(2026, 12, 22, 19, 30))
    assert [(d["tipo"], d["data"]) for d in due] == [
        ("rientro", dt.date(2026, 12, 21))
    ]
    # Ritirato: niente più promemoria.
    records, _ = apply_in(records, COLLECTIONS, dt.date(2026, 12, 21), NOW)
    assert _due(records, dt.datetime(2026, 12, 21, 20, 0)) == []


def test_reminder_messages():
    title, message = build_bin_reminder(
        "fuori", dt.date(2026, 12, 21), ["umido", "carta"],
        "Mozzecane Zona A", dt.date(2026, 12, 20),
    )
    assert title.startswith("⚠️")
    assert "domani" in message and "Mozzecane Zona A" in message
    assert "Umido" in message
    title, message = build_bin_reminder(
        "rientro", dt.date(2026, 12, 21), ["umido"],
        "Mozzecane Zona A", dt.date(2026, 12, 22),
    )
    assert title == "⚠️ Bidone da ritirare"
    assert "ieri" in message and "ritiralo" in message


def test_bin_types_filtering():
    collections = {
        dt.date(2026, 12, 21): ["plastica", "carta"],
        dt.date(2026, 12, 22): ["umido", "plastica"],
        dt.date(2026, 12, 24): ["vetro"],
    }
    # Solo umido (configurazione Luca): domani plastica/carta = niente
    # conferma, prossima raccolta resta visibile negli attributi.
    state = relevant_state(
        {}, collections, dt.date(2026, 12, 20), bin_types=["umido"]
    )
    assert state["stato"] == "nessuna_raccolta"
    assert state["prossima_rifiuti"] == ["plastica", "carta"]
    assert state["prossima_rifiuti_bidone"] == []
    # Sera prima dell'umido misto: conferma solo per umido, ma
    # l'elenco raccolta resta completo.
    state = relevant_state(
        {}, collections, dt.date(2026, 12, 21), bin_types=["umido"]
    )
    assert state["stato"] == "da_confermare"
    assert state["rifiuti"] == ["umido", "plastica"]
    assert state["rifiuti_bidone"] == ["umido"]
    # Azioni saltano i giorni senza bidone.
    records, date = apply_out(
        {}, collections, dt.date(2026, 12, 20), NOW, ["umido"]
    )
    assert date == dt.date(2026, 12, 22)
    # Promemoria fuori/ritiro solo tipi con bidone.
    due = reminders_due(
        {}, collections, dt.datetime(2026, 12, 20, 21, 45),
        out_enabled=True, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), bin_types=["umido"],
    )
    assert due == []
    due = reminders_due(
        {}, collections, dt.datetime(2026, 12, 21, 21, 45),
        out_enabled=True, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), bin_types=["umido"],
    )
    assert [(d["tipo"], d["rifiuti"]) for d in due] == [("fuori", ["umido"])]
    due = reminders_due(
        records, collections, dt.datetime(2026, 12, 22, 19, 30),
        out_enabled=True, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), bin_types=["umido"],
    )
    assert [(d["tipo"], d["rifiuti"]) for d in due] == [("rientro", ["umido"])]
    # Selezione vuota salvata: nessuna conferma per nessun tipo.
    state = relevant_state(
        {}, collections, dt.date(2026, 12, 21), bin_types=[]
    )
    assert state["stato"] == "nessuna_raccolta"
    assert state["tipi_bidone"] == []
    # Default sensato senza configurazione: secco/umido/vetro.
    state = relevant_state({}, collections, dt.date(2026, 12, 23))
    assert state["stato"] == "da_confermare"
    assert state["rifiuti_bidone"] == ["vetro"]


def test_split_out_and_return_types():
    # Configurazione Luca: fuori tutti, ritiro solo umido.
    collections = {
        dt.date(2026, 12, 21): ["plastica"],
        dt.date(2026, 12, 22): ["umido", "plastica"],
    }
    kwargs = dict(
        out_types=["secco", "umido", "carta", "plastica", "lattine", "vetro", "verde"],
        return_types=["umido"],
    )
    # Sacchetto plastica: conferma fuori, nessun ritiro.
    state = relevant_state({}, collections, dt.date(2026, 12, 20), **kwargs)
    assert state["stato"] == "da_confermare"
    assert state["rifiuti_fuori"] == ["plastica"]
    assert state["rifiuti_rientro"] == []
    records, date = apply_out(
        {}, collections, dt.date(2026, 12, 20), NOW, **kwargs
    )
    assert date == dt.date(2026, 12, 21)
    # Giorno dopo: nessuna azione ritiro per plastica; tocca fuori umido.
    state = relevant_state(records, collections, dt.date(2026, 12, 21), **kwargs)
    assert state["data"] == dt.date(2026, 12, 22)
    assert state["azione"] == "porta_fuori"
    assert state["rifiuti_fuori"] == ["umido", "plastica"]
    assert state["rifiuti_rientro"] == ["umido"]
    assert state["rifiuti_ritiro"] == ["umido"]
    assert state["tipi_ritiro"] == state["tipi_rientro"]
    # Nessun promemoria ritiro per il sacchetto, anche se attivo.
    due = reminders_due(
        records, collections, dt.datetime(2026, 12, 21, 19, 30),
        out_enabled=False, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), **kwargs,
    )
    assert due == []
    # Segna ritirato non chiude un tipo solo-fuori.
    records2, date2 = apply_in(
        records, collections, dt.date(2026, 12, 21), NOW, **kwargs
    )
    assert date2 is None and records2 == records
    # Reset il giorno dopo per solo-fuori.
    expired, changed = expire_records(
        records, dt.date(2026, 12, 22), 2,
        collections=collections, return_types=["umido"],
    )
    assert changed and expired == {}
    # Promemoria fuori misto nomina tutti, ritiro solo umido.
    due = reminders_due(
        {}, collections, dt.datetime(2026, 12, 21, 21, 45),
        out_enabled=True, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), **kwargs,
    )
    assert [(d["tipo"], d["rifiuti"]) for d in due] == [
        ("fuori", ["umido", "plastica"])
    ]
    records, _ = apply_out(
        records, collections, dt.date(2026, 12, 21), NOW, **kwargs
    )
    due = reminders_due(
        records, collections, dt.datetime(2026, 12, 22, 19, 30),
        out_enabled=True, out_time=dt.time(21, 30),
        in_enabled=True, in_time=dt.time(19, 0), **kwargs,
    )
    assert [(d["tipo"], d["rifiuti"]) for d in due] == [
        ("rientro", ["umido"])
    ]


def test_notification_action_is_date_specific():
    from confirmation import (
        apply_in_on_date,
        apply_out_on_date,
        notification_action,
        notification_tag,
        parse_notification_action,
    )

    action = notification_action("entry1", dt.date(2026, 12, 21), "fuori")
    assert parse_notification_action(action) == (
        "entry1",
        "fuori",
        dt.date(2026, 12, 21),
    )
    assert parse_notification_action("ALTRO|entry1|fuori|2026-12-21") is None
    assert notification_tag("entry1", dt.date(2026, 12, 21), "fuori") == (
        "serit_rifiuti_entry1_fuori_2026-12-21"
    )

    # Pulsante della raccolta di domani: conferma solo quella data.
    records, date = apply_out_on_date(
        {}, COLLECTIONS, dt.date(2026, 12, 21), dt.date(2026, 12, 20), NOW
    )
    assert date == dt.date(2026, 12, 21)
    assert records["2026-12-21"]["stato"] == "fuori"

    # Notifica vecchia: non conferma la raccolta successiva.
    records, date = apply_out_on_date(
        {}, COLLECTIONS, dt.date(2026, 12, 21), dt.date(2026, 12, 23), NOW
    )
    assert date is None and records == {}

    # Ritiro datato entro la grazia; oltre grazia non agisce.
    records, date = apply_in_on_date(
        {"2026-12-21": {"stato": "fuori"}},
        COLLECTIONS,
        dt.date(2026, 12, 21),
        dt.date(2026, 12, 22),
        NOW,
    )
    assert date == dt.date(2026, 12, 21)
    assert records["2026-12-21"]["stato"] == "rientrato"
    records, date = apply_in_on_date(
        {"2026-12-21": {"stato": "fuori"}},
        COLLECTIONS,
        dt.date(2026, 12, 21),
        dt.date(2026, 12, 24),
        NOW,
    )
    assert date is None
