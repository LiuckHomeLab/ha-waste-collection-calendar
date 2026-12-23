"""Parser del calendario rifiuti Gespa (ex Serit) in PDF.

Struttura del PDF (verificata sui calendari Serit 2026, ~45 comuni):
- 28 pagine quadrate; le pagine 3-26 sono i 12 mesi, 2 pagine per mese.
  L'ultima pagina contiene anche gennaio dell'anno successivo in una
  colonna compatta a destra: viene importato, cosi' a cavallo d'anno
  le raccolte di gennaio sono note anche prima che esca il nuovo PDF.
- Ogni riga-giorno ha il nome del giorno a sinistra (x ~ 55) e la
  raccolta in una o due colonne-zona. Le intestazioni di colonna
  ("ZONA A", "ZONA BLU", ...) sono stampate in testa alla pagina del
  mese e vengono rilevate automaticamente; i calendari a zona unica
  non hanno intestazione e usano la zona "UNICA".
- Le note informative a destra (x >= 420) vengono ignorate.

Il parser valida il risultato confrontando il nome del giorno stampato
con il calendario reale: se il layout del PDF cambia, solleva ValueError
invece di restituire date sbagliate.

Formato Valeggio sul Mincio (13 pagine: 1 informativa + 12 mesi):
- Una pagina per mese, Zona A a sinistra (x < 270), giorno e numero al
  centro (x ~275-350), Zona B a destra (x 390-630); note a x >= 630 e
  legenda a y > 900 vengono ignorate.
- Le raccolte sono stampate sulla stessa riga del giorno (top entro
  ~1 pt da quello dell'etichetta giorno, cioe' ~24 pt sotto il giorno
  precedente): vengono assegnate alla riga con top piu' vicino.
- Su alcune righe la grafica decorativa (giochi, hashtag) si sovrappone
  al testo e l'estrazione parole fonde le lettere. Le parole reali pero'
  restano distinguibili dal corpo carattere: etichette giorno 15 pt,
  raccolte 14-15 pt, decorazioni 11 o 27 pt. Filtrando per dimensione
  (extract_words con extra_attrs) tutte le righe 2026 si leggono per
  intero, incluse quelle oscurate a occhio nell'estrazione semplice
  (es. 16 e 18 febbraio): nessuna data viene dedotta o inventata, e se
  una riga manca davvero il parser solleva ValueError come per il
  formato standard.

Formato Gespa 2027 (Serit e' diventata Gespa dal 1 giugno 2026):
- Template nuovo, verificato sui calendari Dolce' 2027 (zona unica)
  e Mozzecane Zona A/B 2027: pagine piu' alte, titolo "MESE ANNO",
  righe "numero + giorno", raccolte al centro, contatti e
  mini-calendari a destra. Con due zone le colonne sono piu' strette,
  le intestazioni "ZONA A/B" stanno poco sotto il titolo e le
  raccolte usano un corpo carattere piu' piccolo: il parser rileva
  intestazioni e corpo dominante dalla struttura, senza confondere
  la legenda in basso con una raccolta.
- L'anno autorevole e' quello stampato nei titoli dei mesi, non il
  nome file: Gespa puo' pubblicare "mozzecane-a-b-27.pdf" mentre
  l'anno corrente e' ancora il 2026. Se i titoli non indicano un
  anno in modo univoco si usa l'indicazione del chiamante (nome file
  o anno corrente) e la validazione dei giorni della settimana
  resta il controllo finale.
- Riconosciuto dalla struttura, non da logo/nome/contatti: un cambio
  di marchio da solo non lo rompe, un layout diverso solleva
  ValueError e a monte restano cache + segnalazione Repairs.
"""

from __future__ import annotations

import datetime
import io
import re
from collections import Counter

import pdfplumber

GIORNI = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"]
KEYWORDS = {"UMIDO", "SECCO", "CARTA", "PLASTICA", "LATTINE", "VERDE", "VETRO"}
MAX_X = 420  # oltre ci sono le note informative, non le raccolte
FIRST_MONTH_PAGE = 3  # pagine 0-2: copertina, istruzioni, tipologie
ZONA_UNICA = "UNICA"
MESI = [
    "GENNAIO", "FEBBRAIO", "MARZO", "APRILE", "MAGGIO", "GIUGNO",
    "LUGLIO", "AGOSTO", "SETTEMBRE", "OTTOBRE", "NOVEMBRE", "DICEMBRE",
]
GIORNI_MAIUSCOLI = [g.upper() for g in GIORNI]


def year_from_url(url: str) -> int | None:
    """Ricava l'anno dal nome del file PDF, es. ...-2027.pdf.

    Se il nome contiene piu' anni (es. "calendario-2026-2027.pdf")
    vince il piu' recente; la cartella di upload non conta. Gespa
    usa anche la forma breve finale "...-27.pdf": viene letta come
    2027 solo come indicazione per ordinare i candidati, perche'
    l'anno definitivo lo dichiara il contenuto del PDF.
    """
    filename = url.rsplit("/", 1)[-1].split("?", 1)[0].lower()
    years = re.findall(r"(20\d{2})", filename)
    if years:
        return max(int(y) for y in years)
    short = re.search(r"(?:^|[-_])(2\d|3\d)\.pdf$", filename)
    return 2000 + int(short.group(1)) if short else None


def _detect_zones(
    words: list[dict], max_x: float = MAX_X, max_top: float = 90
) -> list[tuple[str, float]]:
    """Rileva le colonne-zona dalle intestazioni "ZONA X" della pagina.

    Restituisce [(etichetta, centro_x), ...] ordinate da sinistra a
    destra, oppure [(ZONA_UNICA, 0)] se non c'e' intestazione.
    ``max_x`` si allarga per l'anteprima di gennaio dell'anno
    successivo, stampata a destra delle note informative.
    """
    zones: list[tuple[str, float]] = []
    for word in words:
        if word["text"].upper() != "ZONA":
            continue
        if word["top"] > max_top or not 100 < word["x0"] < max_x:
            continue
        label = None
        for other in words:
            if (
                other["x0"] > word["x1"]
                and abs(other["top"] - word["top"]) < 6
                and other["x0"] < max_x
            ):
                if label is None or other["x0"] < label["x0"]:
                    label = other
        if label is not None:
            center = (word["x0"] + label["x1"]) / 2
            zones.append((label["text"].upper().strip('.,"“”'), center))
    zones.sort(key=lambda z: z[1])
    seen: list[tuple[str, float]] = []
    for zona in zones:
        if zona[0] not in [z[0] for z in seen]:
            seen.append(zona)
    return seen or [(ZONA_UNICA, 0.0)]


def _detect_year_from_pages(
    pages_words: list[list[dict]],
) -> int | None:
    """Anno dai titoli grandi "MESE ANNO", se univoco.

    Servono almeno 10 mesi distinti dello stesso anno e nessun altro
    anno con altrettanti mesi: l'anteprima di gennaio dell'anno
    successivo (un solo mese) non puo' vincere, e un PDF ambiguo
    restituisce None invece di indovinare.
    """
    months_by_year: dict[int, set[int]] = {}
    for words in pages_words:
        heading = _month_heading_year(words)
        if heading is not None:
            month, year = heading
            months_by_year.setdefault(year, set()).add(month)
    ranked = sorted(
        ((len(months), year) for year, months in months_by_year.items()),
        reverse=True,
    )
    if not ranked or ranked[0][0] < 10:
        return None
    if len(ranked) > 1 and ranked[1][0] == ranked[0][0]:
        return None
    return ranked[0][1]


def detect_pdf_year(data: bytes) -> int | None:
    """Anno stampato nei titoli dei mesi del PDF, se univoco."""
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        return _detect_year_from_pages(
            [page.extract_words(extra_attrs=["size"]) for page in pdf.pages]
        )


def parse_pdf_with_year(
    data: bytes, year_hint: int | None = None
) -> tuple[dict[str, dict[str, list[str]]], int]:
    """Parsa il PDF restituendo anche l'anno effettivo del calendario.

    L'anno stampato nei titoli dei mesi vince sull'indicazione del
    chiamante: a dicembre il nuovo calendario puo' chiamarsi
    "...-27.pdf" mentre l'anno corrente e' ancora il 2026, e usare
    l'anno corrente farebbe fallire la validazione dei giorni.
    """
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        detected = _detect_year_from_pages(
            [page.extract_words(extra_attrs=["size"]) for page in pdf.pages]
        )
        year = detected or year_hint
        if year is None:
            raise ValueError(
                "Anno del calendario non determinabile dai titoli "
                "dei mesi ne' dal nome file. Layout del PDF cambiato?"
            )
        if _is_gespa_template(pdf, year):
            return _parse_gespa_2027(pdf, year), year
        if len(pdf.pages) == 13:
            return _parse_valeggio(pdf, year), year
        return _parse_standard(pdf, year), year


def parse_pdf(data: bytes, year: int) -> dict[str, dict[str, list[str]]]:
    """Parsa il PDF e restituisce {data_iso: {zona: [tipi...]}}.

    Le zone sono le etichette stampate sul PDF ("A", "B", "BLU", ...)
    oppure "UNICA" per i calendari a zona singola. I tipi sono i nomi
    stampati sul PDF (maiuscoli), nell'ordine di stampa.
    Solleva ValueError se la struttura non corrisponde a quella attesa.
    """
    days, _year = parse_pdf_with_year(data, year)
    return days


def _parse_next_january_preview(
    pages_words: list[list[dict]],
    year: int,
    zones: list[tuple[str, float]],
) -> dict[str, dict[str, list[str]]]:
    """Gennaio dell'anno successivo dall'ultima pagina del PDF standard.

    Nel calendario Mozzecane 2026 e' una colonna compatta a destra
    della pagina informativa finale: 31 righe-giorno allineate,
    intestazioni "ZONA A/B" sopra le raccolte e titolo ruotato
    "GENNAIO 2027". Il titolo ruotato si estrae a frammenti, quindi
    l'identificazione si basa sulla struttura e sulla sequenza reale
    dei giorni della settimana di gennaio ``year + 1``: se non
    corrisponde, la pagina non viene interpretata come anteprima.
    Se invece le righe corrispondono ma le zone stampate non sono
    quelle del resto del calendario, solleva ValueError invece di
    assegnare le raccolte alla zona sbagliata.
    """
    expected_labels = [label for label, _ in zones]
    for words in pages_words:
        weekday_words = [
            word
            for word in words
            if word["text"].lower() in GIORNI
        ]
        # Raggruppa per colonna: le righe di gennaio hanno lo stesso
        # x0; gli orari di apertura a sinistra hanno pochi giorni e
        # non formano mai un gruppo da 31.
        columns: dict[int, list[dict]] = {}
        for word in weekday_words:
            columns.setdefault(round(word["x0"]), []).append(word)
        for column_x, rows in columns.items():
            if len(rows) != 31:
                continue
            rows.sort(key=lambda word: word["top"])
            dates = [
                datetime.date(year + 1, 1, day) for day in range(1, 32)
            ]
            if any(
                row["text"].lower() != GIORNI[date.weekday()]
                for row, date in zip(rows, dates)
            ):
                continue

            headings = [
                zone
                for zone in _detect_zones(words, max_x=float("inf"))
                if zone[1] > column_x + 30
            ]
            if expected_labels == [ZONA_UNICA]:
                if headings not in ([], [(ZONA_UNICA, 0.0)]):
                    raise ValueError(
                        f"Gennaio {year + 1}: intestazioni zona "
                        f"{headings} in un calendario a zona unica. "
                        "Layout del PDF cambiato?"
                    )
                boundary = None
            else:
                if [label for label, _ in headings] != expected_labels:
                    raise ValueError(
                        f"Gennaio {year + 1}: zone trovate "
                        f"{[label for label, _ in headings]}, attese "
                        f"{expected_labels}. Layout del PDF cambiato?"
                    )
                boundary = (
                    (headings[0][1] + headings[1][1]) / 2
                    if len(headings) == 2
                    else None
                )

            result: dict[str, dict[str, list[str]]] = {}
            for idx, (row, date) in enumerate(zip(rows, dates)):
                y_top = row["top"] - 2
                if idx + 1 < len(rows):
                    y_bottom = rows[idx + 1]["top"] - 2
                else:
                    # Sotto l'ultima riga ci sono le note: chiudi la
                    # fascia con lo stesso passo delle righe, altrimenti
                    # una parola come "carta" nelle note diventa una
                    # raccolta inventata il 31 gennaio.
                    y_bottom = row["top"] + (row["top"] - rows[idx - 1]["top"]) - 2
                entry: dict[str, list[str]] = {
                    label: [] for label in expected_labels
                }
                for word in words:
                    text = word["text"].upper().strip(".,")
                    if (
                        text in KEYWORDS
                        and y_top <= word["top"] < y_bottom
                        and word["x0"] > column_x + 20
                    ):
                        if boundary is None:
                            zona = expected_labels[0]
                        else:
                            zona = (
                                expected_labels[0]
                                if word["x0"] < boundary
                                else expected_labels[1]
                            )
                        if text not in entry[zona]:
                            entry[zona].append(text)
                result[date.isoformat()] = entry
            if sum(1 for entry in result.values() if any(entry.values())) < 4:
                raise ValueError(
                    f"Gennaio {year + 1}: anteprima senza raccolte "
                    "plausibili. Layout del PDF cambiato?"
                )
            return result
    return {}


def _parse_standard(pdf, year: int) -> dict[str, dict[str, list[str]]]:
    """Formato standard: 28 pagine, 2 pagine per mese."""
    result: dict[str, dict[str, list[str]]] = {}
    if True:
        if len(pdf.pages) < FIRST_MONTH_PAGE + 24:
            raise ValueError(
                f"PDF con {len(pdf.pages)} pagine: attese almeno "
                f"{FIRST_MONTH_PAGE + 24} (12 mesi x 2 pagine) "
                "oppure 13 (formato Valeggio)"
            )
        zones = _detect_zones(pdf.pages[FIRST_MONTH_PAGE].extract_words())
        if len(zones) > 2:
            raise ValueError(f"Troppe colonne-zona rilevate: {zones}")
        boundary = (zones[0][1] + zones[1][1]) / 2 if len(zones) == 2 else None

        for month in range(1, 13):
            pages = [
                pdf.pages[FIRST_MONTH_PAGE + (month - 1) * 2],
                pdf.pages[FIRST_MONTH_PAGE + (month - 1) * 2 + 1],
            ]
            page_words = [page.extract_words() for page in pages]
            rows: list[tuple[int, dict]] = []
            for page_idx, words in enumerate(page_words):
                for word in words:
                    text = word["text"].lower()
                    if word["x0"] < 100 and any(
                        text.startswith(giorno) for giorno in GIORNI
                    ):
                        rows.append((page_idx, word))
            rows.sort(key=lambda r: (r[0], r[1]["top"]))

            if month == 12:
                ndays = 31
            else:
                ndays = (
                    datetime.date(year, month + 1, 1) - datetime.date(year, month, 1)
                ).days
            if len(rows) != ndays:
                raise ValueError(
                    f"Mese {month}/{year}: trovate {len(rows)} righe-giorno, "
                    f"attese {ndays}. Layout del PDF cambiato?"
                )

            for idx, (page_idx, weekday_word) in enumerate(rows):
                date = datetime.date(year, month, idx + 1)
                expected = GIORNI[date.weekday()]
                if not weekday_word["text"].lower().startswith(expected):
                    raise ValueError(
                        f"{date.isoformat()}: il PDF dice "
                        f"'{weekday_word['text']}', il calendario '{expected}'. "
                        "Anno sbagliato o layout cambiato?"
                    )
                same_page = [r[1] for r in rows if r[0] == page_idx]
                pos = same_page.index(weekday_word)
                y_top = weekday_word["top"] - 2
                y_bottom = (
                    same_page[pos + 1]["top"] - 2
                    if pos + 1 < len(same_page)
                    else float("inf")
                )
                entry: dict[str, list[str]] = {label: [] for label, _ in zones}
                for word in page_words[page_idx]:
                    text = word["text"].upper().strip(".,")
                    if (
                        text in KEYWORDS
                        and y_top <= word["top"] < y_bottom
                        and 100 < word["x0"] < MAX_X
                    ):
                        if boundary is None:
                            zona = zones[0][0]
                        else:
                            zona = (
                                zones[0][0]
                                if word["x0"] < boundary
                                else zones[1][0]
                            )
                        if text not in entry[zona]:
                            entry[zona].append(text)
                result[date.isoformat()] = entry
        # Ultima pagina: gennaio dell'anno successivo, se stampato.
        result.update(
            _parse_next_january_preview(
                [
                    page.extract_words()
                    for page in pdf.pages[FIRST_MONTH_PAGE + 24:]
                ],
                year,
                zones,
            )
        )
    return result


def _parse_valeggio(pdf, year: int) -> dict[str, dict[str, list[str]]]:
    """Formato Valeggio sul Mincio: 13 pagine, 1 pagina per mese.

    Vedi docstring del modulo per layout e gestione delle righe
    oscurate dalla grafica decorativa (filtro per corpo carattere,
    nessuna data dedotta: righe mancanti = ValueError).
    """
    result: dict[str, dict[str, list[str]]] = {}
    for month in range(1, 13):
        words = pdf.pages[month].extract_words(extra_attrs=["size"])
        if not any(
            w["text"] == MESI[month - 1] and w["top"] < 100 and w["size"] > 25
            for w in words
        ):
            raise ValueError(
                f"Pagina {month + 1}: titolo {MESI[month - 1]} non trovato. "
                "Layout Valeggio cambiato?"
            )
        if not any(w["text"] == str(year) and w["top"] < 60 for w in words):
            raise ValueError(
                f"{MESI[month - 1]}: anno {year} non stampato in testa. "
                "Anno sbagliato o layout cambiato?"
            )
        # Intestazioni zona in testa pagina (escluse le note a destra).
        zones: list[tuple[str, float]] = []
        for word in words:
            if word["text"].upper() != "ZONA" or word["top"] > 90:
                continue
            if word["x0"] >= 630:
                continue
            label = None
            for other in words:
                if (
                    other["x0"] > word["x1"]
                    and abs(other["top"] - word["top"]) < 6
                    and other["x0"] < 630
                ):
                    if label is None or other["x0"] < label["x0"]:
                        label = other
            if label is not None:
                zones.append(
                    (label["text"].upper().strip('.,"“”'), word["x0"])
                )
        zones.sort(key=lambda z: z[1])
        labels = [z[0] for z in zones]
        if len(labels) != 2 or len(set(labels)) != 2:
            raise ValueError(
                f"{MESI[month - 1]}: attese 2 colonne-zona, "
                f"trovate {labels}. Layout Valeggio cambiato?"
            )

        # Righe-giorno: etichetta 15 pt al centro, numero a destra.
        rows: list[tuple[float, str, int]] = []
        for word in words:
            if (
                word["text"] in GIORNI_MAIUSCOLI
                and 260 < word["x0"] < 360
                and 100 < word["top"] < 900
                and abs(word["size"] - 15) < 0.6
            ):
                numbers = [
                    o
                    for o in words
                    if abs(o["top"] - word["top"]) < 3
                    and word["x1"] < o["x0"] < 360
                    and o["text"].isdigit()
                    and abs(o["size"] - 15) < 0.6
                ]
                if numbers:
                    rows.append(
                        (word["top"], word["text"], int(numbers[0]["text"]))
                    )
        rows.sort()
        ndays = (
            datetime.date(year + (month == 12), month % 12 + 1, 1)
            - datetime.date(year, month, 1)
        ).days
        found = [num for _, _, num in rows]
        if found != list(range(1, ndays + 1)):
            missing = [d for d in range(1, ndays + 1) if d not in found]
            raise ValueError(
                f"Mese {month}/{year} (Valeggio): righe-giorno {found}, "
                f"attese 1-{ndays} (mancanti: {missing}). "
                "Layout del PDF cambiato?"
            )

        for top, weekday_name, day in rows:
            date = datetime.date(year, month, day)
            expected = GIORNI_MAIUSCOLI[date.weekday()]
            if weekday_name != expected:
                raise ValueError(
                    f"{date.isoformat()}: il PDF dice '{weekday_name}', "
                    f"il calendario '{expected}'. "
                    "Anno sbagliato o layout cambiato?"
                )
            entry: dict[str, list[str]] = {label: [] for label in labels}
            # Raccolte sulla stessa riga del giorno, corpo 14-15 pt:
            # esclude decorazioni (11/27 pt), note (x >= 630) e
            # legenda (y > 900).
            collections = [
                w
                for w in words
                if w["text"] in KEYWORDS
                and abs(w["top"] - top) < 8
                and w["top"] < 900
                and 13.5 <= w["size"] <= 15.5
            ]
            for word in sorted(collections, key=lambda w: w["x0"]):
                if 40 <= word["x0"] < 270:
                    zona = labels[0]
                elif 390 <= word["x0"] < 630:
                    zona = labels[1]
                else:
                    continue
                if word["text"] not in entry[zona]:
                    entry[zona].append(word["text"])
            result[date.isoformat()] = entry
    return result


def _month_heading_year(words: list[dict]) -> tuple[int, int] | None:
    """(mese, anno) dal titolo grande "GENNAIO 2027", se c'e'.

    Il titolo del template Gespa e' a sinistra, corpo ~27 pt; i
    mini-calendari laterali e l'anteprima di gennaio dell'anno
    successivo hanno corpo piccolo e sono ignorati.
    """
    for word in words:
        text = word["text"].upper()
        if (
            text in MESI
            and word["x0"] < 120
            and word["top"] < 100
            and word.get("size", 0) > 18
        ):
            same_line = [
                w
                for w in words
                if abs(w["top"] - word["top"]) < 6 and w["x0"] > word["x1"]
            ]
            years = [
                int(w["text"])
                for w in same_line
                if re.fullmatch(r"20\d{2}", w["text"])
            ]
            if len(set(years)) == 1:
                return MESI.index(text) + 1, years[0]
    return None


def _month_heading(words: list[dict], year: int) -> int | None:
    """Mese dal titolo grande, solo se l'anno e' quello richiesto."""
    heading = _month_heading_year(words)
    if heading is not None and heading[1] == year:
        return heading[0]
    return None


def _is_gespa_template(pdf, year: int) -> bool:
    """True se il PDF usa il nuovo template Gespa (dal 2027).

    Riconoscimento strutturale, non dal nome file: almeno 10 titoli
    mese "MESE <anno>" grandi e righe "numero + giorno" a sinistra.
    Logo, nome e contatti cambiati non influiscono.
    """
    headings = 0
    for page in pdf.pages:
        words = page.extract_words(extra_attrs=["size"])
        if _month_heading(words, year) is not None:
            headings += 1
    return headings >= 10


# Nome storico usato dai test e dalle versioni precedenti.
_is_gespa_2027 = _is_gespa_template


def _gespa_collection_size(
    month_pages: dict[int, list[list[dict]]],
) -> float:
    """Corpo carattere dominante delle raccolte nelle pagine mese.

    Zona unica: ~9 pt. Due zone: colonne piu' strette e raccolte a
    ~6,5 pt (CARTA/VERDE leggermente piu' piccoli). La legenda in
    basso (~8,15 pt, top ~531) e i contatti a destra sono esclusi dal
    conteggio; se due corpi lontani si equivalgono il layout e'
    ambiguo e si solleva ValueError invece di indovinare.
    """
    counts: Counter[float] = Counter()
    for pages_words in month_pages.values():
        for words in pages_words:
            for word in words:
                size = word.get("size", 0)
                if (
                    word["text"].upper().strip(".,") in KEYWORDS
                    and 120 < word["x0"] < 430
                    and word["top"] < 520
                    and 5.5 <= size <= 11
                ):
                    counts[round(size * 2) / 2] += 1
    if not counts:
        raise ValueError(
            "Template Gespa: nessuna raccolta al centro delle pagine "
            "mese. Layout del PDF cambiato?"
        )
    ranked = counts.most_common()
    dominant, dominant_count = ranked[0]
    if dominant_count < 40:
        raise ValueError(
            f"Template Gespa: solo {dominant_count} raccolte con corpo "
            f"dominante {dominant} pt. Layout del PDF cambiato?"
        )
    for size, count in ranked[1:]:
        if count == dominant_count and abs(size - dominant) > 0.75:
            raise ValueError(
                "Template Gespa: corpo delle raccolte ambiguo "
                f"({dominant} pt e {size} pt, {count} occorrenze). "
                "Layout del PDF cambiato?"
            )
    return dominant


def _parse_gespa_2027(pdf, year: int) -> dict[str, dict[str, list[str]]]:
    """Template Gespa (verificato su Dolce' e Mozzecane A/B 2027).

    28 pagine piu' alte delle vecchie quadrate; 2 pagine per mese con
    titolo "MESE ANNO", righe "numero giorno-settimana" a sinistra
    (corpo ~13,5 pt), raccolte in maiuscolo al centro, santi e
    festivita', traduzioni inglesi, contatti e mini-calendari a
    destra da ignorare. "PLASTICA LATTINE" e' stampato senza "E".
    A zona unica le raccolte sono ~9 pt; con due zone le intestazioni
    "ZONA A/B" stanno a top ~98, poco sotto il titolo, e le raccolte
    scendono a ~6,5 pt: intestazioni e corpo dominante sono rilevati
    dalla struttura e devono essere coerenti in tutti i mesi. Se
    l'assegnazione di zona e' ambigua il parser solleva ValueError
    invece di indovinare (cache + Repairs a monte).
    """
    # Pagine mese in ordine: titolo grande con l'anno richiesto.
    month_pages: dict[int, list[list[dict]]] = {}
    for page in pdf.pages:
        words = page.extract_words(extra_attrs=["size"])
        month = _month_heading(words, year)
        if month is not None:
            month_pages.setdefault(month, [words])
        elif month_pages:
            # Seconda pagina del mese corrente (senza titolo grande):
            # appartiene all'ultimo mese aperto finche' non ne inizia
            # un altro; le pagine informative iniziali sono prima di
            # gennaio e non entrano mai qui.
            last = max(month_pages)
            if len(month_pages[last]) == 1:
                # Solo se contiene righe-giorno grandi a sinistra.
                if any(
                    w["text"].lower() in GIORNI
                    and w["x0"] < 120
                    and w.get("size", 0) > 11
                    for w in words
                ):
                    month_pages[last].append(words)
    if sorted(month_pages) != list(range(1, 13)):
        raise ValueError(
            f"Template Gespa: mesi trovati {sorted(month_pages)}, "
            "attesi 1-12. Layout del PDF cambiato?"
        )

    # Intestazioni zona coerenti in tutti i mesi: nel template a due
    # zone stanno a top ~98 (sotto il titolo, sopra la prima riga),
    # quindi il limite del formato standard (90) le perderebbe e le
    # due colonne verrebbero fuse in una zona unica sbagliata.
    zones_by_month = {
        month: _detect_zones(pages_words[0], max_top=115)
        for month, pages_words in month_pages.items()
    }
    zone_labels = {
        tuple(label for label, _center in zones)
        for zones in zones_by_month.values()
    }
    if len(zone_labels) != 1:
        raise ValueError(
            f"Template Gespa: intestazioni zona incoerenti tra i mesi "
            f"{sorted(zone_labels)}. Layout del PDF cambiato?"
        )
    zones = zones_by_month[1]
    if len(zones) > 2:
        raise ValueError(f"Troppe colonne-zona rilevate: {zones}")
    boundary = (zones[0][1] + zones[1][1]) / 2 if len(zones) == 2 else None
    collection_size = _gespa_collection_size(month_pages)

    result: dict[str, dict[str, list[str]]] = {}
    for month in range(1, 13):
        pages_words = month_pages[month]
        if len(pages_words) != 2:
            raise ValueError(
                f"Mese {month}/{year} (Gespa): {len(pages_words)} pagine, "
                "attese 2. Layout del PDF cambiato?"
            )
        rows: list[tuple[int, dict, int]] = []  # (pagina, parola giorno, numero)
        for page_idx, words in enumerate(pages_words):
            for word in words:
                if (
                    word["text"].lower() in GIORNI
                    and 40 < word["x0"] < 120
                    and word.get("size", 0) > 11
                ):
                    numbers = [
                        w
                        for w in words
                        if abs(w["top"] - word["top"]) < 4
                        and w["x1"] < word["x0"]
                        and w["text"].isdigit()
                        and w.get("size", 0) > 11
                    ]
                    if not numbers:
                        raise ValueError(
                            f"Mese {month}/{year} (Gespa): riga "
                            f"'{word['text']}' senza numero di giorno. "
                            "Layout del PDF cambiato?"
                        )
                    rows.append(
                        (page_idx, word, int(numbers[0]["text"]))
                    )
        rows.sort(key=lambda r: (r[0], r[1]["top"]))
        ndays = (
            datetime.date(year + (month == 12), month % 12 + 1, 1)
            - datetime.date(year, month, 1)
        ).days
        found = [num for _, _, num in rows]
        if found != list(range(1, ndays + 1)):
            raise ValueError(
                f"Mese {month}/{year} (Gespa): righe-giorno {found}, "
                f"attese 1-{ndays}. Layout del PDF cambiato?"
            )
        for page_idx, weekday_word, day in rows:
            date = datetime.date(year, month, day)
            expected = GIORNI[date.weekday()]
            if weekday_word["text"].lower() != expected:
                raise ValueError(
                    f"{date.isoformat()}: il PDF dice "
                    f"'{weekday_word['text']}', il calendario "
                    f"'{expected}'. Anno sbagliato o layout cambiato?"
                )
            same_page = [r[1] for r in rows if r[0] == page_idx]
            pos = same_page.index(weekday_word)
            y_top = weekday_word["top"] - 2
            y_bottom = (
                same_page[pos + 1]["top"] - 2
                if pos + 1 < len(same_page)
                else float("inf")
            )
            entry: dict[str, list[str]] = {label: [] for label, _ in zones}
            # Ordine di stampa da sinistra a destra dentro la zona:
            # l'ordine di estrazione del PDF non e' garantito.
            for word in sorted(
                pages_words[page_idx], key=lambda w: w["x0"]
            ):
                text = word["text"].upper().strip(".,")
                # Raccolte: maiuscolo italiano al centro, corpo
                # dominante rilevato (~9 pt zona unica, ~6,5 pt due
                # zone). Esclude legenda in basso (corpo ~8,15 pt),
                # note/contatti a destra (x >= 430) e traduzioni
                # inglesi (non sono parole chiave).
                if (
                    text in KEYWORDS
                    and y_top <= word["top"] < y_bottom
                    and 120 < word["x0"] < 430
                    and abs(word.get("size", 0) - collection_size) <= 0.75
                ):
                    if boundary is None:
                        zona = zones[0][0]
                    else:
                        zona = (
                            zones[0][0]
                            if word["x0"] < boundary
                            else zones[1][0]
                        )
                    if text not in entry[zona]:
                        entry[zona].append(text)
            result[date.isoformat()] = entry
    return result


def validate_parsed(
    days: dict[str, dict[str, list[str]]], year: int, zona: str
) -> None:
    """Controlli prima di sostituire la cache con dati nuovi.

    Anno completo, zona configurata presente (o calendario a zona
    unica) e un numero plausibile di raccolte: se il nuovo PDF e'
    di un altro comune/zona o il parser ha letto solo una parte,
    solleva ValueError e la cache precedente resta in uso.
    """
    expected_days = (
        datetime.date(year + 1, 1, 1) - datetime.date(year, 1, 1)
    ).days
    in_year = [d for d in days if d.startswith(f"{year}-")]
    if len(in_year) != expected_days:
        raise ValueError(
            f"Calendario {year} incompleto: {len(in_year)} giorni, "
            f"attesi {expected_days}"
        )
    zones = zones_in(days)
    if zona not in zones and zones != [ZONA_UNICA]:
        raise ValueError(
            f"Zona {zona} non presente nel PDF (zone trovate: {zones})"
        )
    # Con piu' zone devono risultare raccolte in ogni colonna: una
    # colonna vuota significa confine/intestazioni letti male, e
    # accettare i dati rischierebbe di attribuire all'utente le
    # raccolte della zona sbagliata.
    for label in zones:
        collections = sum(1 for d in in_year if days[d].get(label))
        if collections < 40:
            raise ValueError(
                f"Solo {collections} giorni di raccolta per la zona "
                f"{label} nel {year}: PDF o layout non riconosciuti"
            )


def zones_in(data: dict[str, dict[str, list[str]]]) -> list[str]:
    """Etichette zona presenti nei dati parsati, in ordine di colonna."""
    for entry in data.values():
        return list(entry.keys())
    return []
