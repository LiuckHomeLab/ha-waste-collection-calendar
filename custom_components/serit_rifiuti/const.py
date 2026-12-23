"""Costanti dell'integrazione Waste Collection Calendar."""

DOMAIN = "serit_rifiuti"

CONF_CALENDARIO = "calendario"
CONF_COMUNE = "comune"
CONF_ZONA = "zona"
CONF_PDF_URL = "pdf_url"
CONF_NOTIFY_ENABLED = "notify_enabled"
CONF_NOTIFY_TIME = "notify_time"
CONF_NOTIFY_TARGETS = "notify_targets"
CONF_NOTIFY_WHEN_EMPTY = "notify_when_empty"
CONF_CALENDAR_CHANGE_NOTIFY_ENABLED = "calendar_change_notify_enabled"
CONF_BIN_REMINDER_ENABLED = "bin_reminder_enabled"
CONF_BIN_REMINDER_TIME = "bin_reminder_time"
CONF_BIN_RETURN_REMINDER_ENABLED = "bin_return_reminder_enabled"
CONF_BIN_RETURN_REMINDER_TIME = "bin_return_reminder_time"
CONF_BIN_REMINDER_TARGETS = "bin_reminder_targets"
CONF_BIN_RESET_DAYS = "bin_reset_days"
CONF_BIN_TYPES = "bin_types"  # legacy v<=1.4.3: stessa lista fuori/ritiro
CONF_BIN_OUT_TYPES = "bin_out_types"
CONF_BIN_RETURN_TYPES = "bin_return_types"
CONF_DIAPERS_ENABLED = "diapers_enabled"
CONF_DIAPERS_TYPES = "diapers_types"
CONF_DIAPERS_NOTE = "diapers_note"
CONF_DIAPERS_CONFIRM_ENABLED = "diapers_confirm_enabled"
CONF_ECOCENTRO_MODE = "ecocentro_mode"
CONF_ECOCENTRO_SHOW = "ecocentro_show"
CONF_ECOCENTRO_PRIMARY = "ecocentro_primary"
CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED = "ecocentro_change_notify_enabled"
CONF_ECOCENTRO_MANUAL_NAME = "ecocentro_manual_name"
CONF_ECOCENTRO_MANUAL_ADDRESS = "ecocentro_manual_address"
CONF_ECOCENTRO_MANUAL_SCHEDULE = "ecocentro_manual_schedule"
CONF_ECOCENTRO_MANUAL_NOTE = "ecocentro_manual_note"

DEFAULT_NOTIFY_TIME = "20:00:00"
# Promemoria bidone: disattivati e senza destinatari di default
# (nessun default personale); orari proposti nel form opzioni.
DEFAULT_BIN_REMINDER_TIME = "21:30:00"
DEFAULT_BIN_RETURN_REMINDER_TIME = "19:00:00"
# Giorni dopo il ritiro in cui un bidone "fuori" resta da ritirare
# prima del reset automatico.
DEFAULT_BIN_RESET_DAYS = 2

# Tutte le chiavi di configurazione/opzioni: salvare una sezione delle
# opzioni conserva le altre, anche se svuotate.
ALL_OPTION_KEYS = (
    CONF_CALENDARIO,
    CONF_COMUNE,
    CONF_ZONA,
    CONF_PDF_URL,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_TIME,
    CONF_NOTIFY_TARGETS,
    CONF_NOTIFY_WHEN_EMPTY,
    CONF_CALENDAR_CHANGE_NOTIFY_ENABLED,
    CONF_BIN_REMINDER_ENABLED,
    CONF_BIN_REMINDER_TIME,
    CONF_BIN_RETURN_REMINDER_ENABLED,
    CONF_BIN_RETURN_REMINDER_TIME,
    CONF_BIN_REMINDER_TARGETS,
    CONF_BIN_RESET_DAYS,
    CONF_BIN_OUT_TYPES,
    CONF_BIN_RETURN_TYPES,
    CONF_DIAPERS_ENABLED,
    CONF_DIAPERS_TYPES,
    CONF_DIAPERS_NOTE,
    CONF_DIAPERS_CONFIRM_ENABLED,
    CONF_ECOCENTRO_MODE,
    CONF_ECOCENTRO_SHOW,
    CONF_ECOCENTRO_PRIMARY,
    CONF_ECOCENTRO_CHANGE_NOTIFY_ENABLED,
    CONF_ECOCENTRO_MANUAL_NAME,
    CONF_ECOCENTRO_MANUAL_ADDRESS,
    CONF_ECOCENTRO_MANUAL_SCHEDULE,
    CONF_ECOCENTRO_MANUAL_NOTE,
)

# Pagine con l'elenco dei calendari annuali: Gespa (nuova, dal
# 1 giugno 2026) con fallback alla vecchia pagina Serit.
CALENDARI_URL = "https://gespaspa.it/it/page/calendari"
SERIT_CALENDARI_URL = "https://www.serit.info/calendari/"

# Valori predefiniti per le config entry create prima della v1.3.0,
# quando l'integrazione supportava solo Mozzecane.
DEFAULT_CALENDARIO = "Mozzecane Zona A e B"
DEFAULT_COMUNE = "Mozzecane"
DEFAULT_ZONA = "A"

# Mappa dai nomi stampati sul PDF ai nomi usati nelle entita'
# (minuscoli, compatibili con le automazioni di notifica esistenti).
# "PLASTICA E LATTINE" e' un'unica raccolta: viene esposta come "plastica".
TYPE_MAP = {
    "SECCO": "secco",
    "UMIDO": "umido",
    "CARTA": "carta",
    "PLASTICA": "plastica",
    "LATTINE": "lattine",
    "VERDE": "verde",
    "VETRO": "vetro",
}

# Tipi esposti dall'integrazione, in ordine di presentazione nelle opzioni.
WASTE_TYPES = ("secco", "umido", "carta", "plastica", "lattine", "vetro", "verde")

# Default sensati, separati per direzione:
# - conferma fuori: tutti i tipi vanno esposti la sera prima, anche
#   sacchetti e fasci;
# - conferma ritiro: solo contenitori da ritirare il giorno dopo.
# Carta (fascio/scatola), plastica/lattine (sacco) e verde
# (fascio/sacco) di default non richiedono ritiro. Entrambe le liste
# sono modificabili da Configura -> Conferma bidone, anche svuotandole.
DEFAULT_BIN_OUT_TYPES = list(WASTE_TYPES)
DEFAULT_BIN_RETURN_TYPES = ["secco", "umido", "vetro"]
# Legacy: prima della separazione una sola lista valeva per entrambe.
DEFAULT_BIN_TYPES = list(DEFAULT_BIN_RETURN_TYPES)

TYPE_ICONS = {
    "plastica": "🧴",
    "carta": "📄",
    "vetro": "🍾",
    "umido": "🍌",
    "verde": "🌿",
    "secco": "🗑️",
    "lattine": "🥫",
}

# Colori di presentazione per tipo (widget telefono, phone_api):
# giallo plastica/lattine come il coperchio dell'icona card, blu
# carta, verde vetro, verde chiaro verde, marrone umido, grigio
# secco. La card non li usa: nessuna regressione visiva in HA.
TYPE_COLORS = {
    "plastica": "#F5B301",
    "carta": "#3B82F6",
    "vetro": "#2E7D32",
    "umido": "#8D6E63",
    "verde": "#7CB342",
    "secco": "#9E9E9E",
    "lattine": "#F5B301",
}

NOTIFY_TITLE = "♻️ Raccolta differenziata"


def build_notification(
    types: list[str], diapers: bool = False, diapers_note: str = ""
) -> tuple[str, str]:
    """Titolo e messaggio della notifica serale per la raccolta di domani."""
    if not types:
        return NOTIFY_TITLE, "Domani non è previsto alcun ritiro 🎉"
    elenco = " ".join(
        f"{TYPE_ICONS.get(t, '🗑️')} {t.capitalize()}" for t in types
    )
    message = f"Stasera porta fuori: {elenco}"
    if diapers:
        message += "\n👶 Pannolini"
        note = str(diapers_note or "").strip()
        if note:
            message += f" — {note}"
    return NOTIFY_TITLE, message
