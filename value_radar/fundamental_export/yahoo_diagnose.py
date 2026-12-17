"""Messung, warum Yahoo keinen Jahresabschluss liefert (yahoo_abschluss_diagnose_v1, seit 17.12.2026, P36).

Anlass: Seit dem Lauf vom 07.12.2026 lieferte yahoo_annual() für fast alle Titel keinen Abschluss mehr. Der alte Block blieb
erhalten (preserve_annual) und verfiel nach 7 Tagen; ab 15.12. galt der Abschluss in der App bei rund 430 statt 1.234 Titeln.
Der Abdeckungsbericht zählte gehaltene Blöcke als abgedeckt und blieb deshalb unauffällig.

Dieses Modul misst nur. Es ändert keinen Wert, keine Auswahl und keinen Score:
- je Titel: Größe jeder Yahoo-Tabelle, Ausnahmen beim Abruf, yfinance-Lognachrichten (gekürzt) und der Grund nach den Regeln
  von yahoo_annual();
- je Lauf: Zählung der Gründe und eine Warnung, wenn der Anteil gehaltener, abgelaufener Abschlüsse über der Schwelle liegt.
"""
import datetime as dt
import logging
from collections import Counter

METHODE = 'yahoo_abschluss_diagnose_v1'
# Warnschwelle: Anteil 'retained_stale' an allen Titeln mit Status. Bis 14.12.2026 lag er bei 1–2 % (18–37 von 1.675),
# danach bei 74 % (1.235). 5 % liegt klar über dem Normalstand und meldet einen breiten Ausfall am ersten Tag nach dem Verfall.
WARN_ANTEIL_VERALTET = 0.05
MAX_MELDUNGEN = 5
MAX_MELDUNG_ZEICHEN = 200
TABELLEN = (('income', 'income_stmt'), ('balance', 'balance_sheet'), ('cashflow', 'cashflow'))
# Reihenfolge der Gründe, wie yahoo_annual() die Kandidaten verwirft.
GRUENDE = ('geliefert', 'abruf_fehler', 'tabellen_leer', 'kein_jahr_im_fenster', 'neueres_gj_fehlt', 'umsatz_fehlt')


class _Sammler(logging.Handler):
    """Sammelt yfinance-Lognachrichten ab WARNING, gekürzt, ohne sie auszugeben."""

    def __init__(self):
        super().__init__(level=logging.WARNING)
        self.meldungen = []

    def emit(self, record):
        if len(self.meldungen) < MAX_MELDUNGEN:
            try:
                text = record.getMessage()
            except Exception:  # noqa: BLE001 - eine fehlerhafte Lognachricht darf den Abruf nicht stören
                text = str(record.msg)
            self.meldungen.append(f'{record.levelname}: {text}'[:MAX_MELDUNG_ZEICHEN])


def tabellen_abrufen(ticker, to_json):
    """Ruft die drei Jahrestabellen ab wie bisher. Rückgabe (frames, tabellen, meldungen).

    frames ist dasselbe Format wie zuvor ({key: json}). Eine Ausnahme beim Abruf wird wie bisher weitergereicht, nachdem sie
    in tabellen festgehalten ist; der Aufrufer entscheidet wie vorher (Abruf gescheitert).
    """
    logger = logging.getLogger('yfinance')
    sammler = _Sammler()
    logger.addHandler(sammler)
    frames, tabellen = {}, {}
    try:
        for key, attr in TABELLEN:
            try:
                frame = getattr(ticker, attr)
            except Exception as exc:
                tabellen[key] = {'zeilen': None, 'spalten': None, 'fehler': type(exc).__name__}
                raise
            form = getattr(frame, 'shape', None)
            tabellen[key] = {'zeilen': int(form[0]) if form else 0, 'spalten': int(form[1]) if form else 0, 'fehler': None}
            frames[key] = to_json(frame)
    finally:
        logger.removeHandler(sammler)
    return frames, tabellen, sammler.meldungen


def _zahl(x):
    try:
        n = float(x)
    except (TypeError, ValueError):
        return None
    return n if n == n and n not in (float('inf'), float('-inf')) else None


def grund(frames, info, now=None):
    """Grund nach den Regeln von yahoo_annual(): warum dort kein Abschluss entsteht, oder 'geliefert'."""
    now = now or dt.datetime.now(dt.timezone.utc).date()
    inc = (frames or {}).get('income') or {}
    if not inc:
        return 'tabellen_leer'
    kandidaten = []
    for datum in sorted(inc, reverse=True):
        try:
            ende = dt.date.fromisoformat(str(datum)[:10])
        except ValueError:
            continue
        if 0 <= (now - ende).days <= 460:
            kandidaten.append((datum, ende))
    if not kandidaten:
        return 'kein_jahr_im_fenster'
    latest = info.get('lastFiscalYearEnd') if isinstance(info, dict) else None
    try:
        letztes = dt.datetime.fromtimestamp(latest, dt.timezone.utc).date() if latest else None
    except (TypeError, ValueError, OverflowError, OSError):
        letztes = None
    passend = [(d, e) for d, e in kandidaten if not (letztes and letztes > e + dt.timedelta(days=35))]
    if not passend:
        return 'neueres_gj_fehlt'
    for datum, _ in passend:
        umsatz = _zahl((inc.get(datum) or {}).get('Total Revenue'))
        if umsatz is not None and umsatz > 0:
            return 'geliefert'
    return 'umsatz_fehlt'


def diagnose(frames, tabellen, meldungen, info, now=None, abruf_fehler=None):
    """Eintrag je Titel (Feld 'yahoo_abschluss' in der Datei)."""
    g = 'abruf_fehler' if abruf_fehler else grund(frames, info, now)
    return {'methode': METHODE, 'grund': g, 'tabellen': tabellen, 'meldungen': list(meldungen or [])[:MAX_MELDUNGEN],
            'scoreContribution': 0}


def bericht(dateien, versorgung):
    """Zusammenfassung je Lauf. dateien: Liste der Titeldateien (dict), versorgung: index['annualSupply'].

    Rückgabe (eintrag für coverage.json, Warntext oder None).
    """
    gruende = Counter()
    ohne = 0
    meldungen = Counter()
    bestaetigung = Counter()
    for d in dateien:
        e = (d or {}).get('yahoo_abschluss')
        if not isinstance(e, dict) or e.get('methode') != METHODE:
            ohne += 1
            continue
        gruende[e.get('grund') or 'unbekannt'] += 1
        if e.get('bestaetigung'):  # yahoo_abschluss_bestaetigt_v1 (seit 17.12.2026)
            bestaetigung[e['bestaetigung']] += 1
        for m in e.get('meldungen') or []:
            meldungen[str(m)[:120]] += 1
    zustaende = Counter((v or {}).get('state') for v in (versorgung or {}).values())
    gesamt = sum(zustaende.values())
    veraltet = zustaende.get('retained_stale', 0)
    anteil = round(veraltet / gesamt, 4) if gesamt else None
    eintrag = {'methode': METHODE, 'gruende': dict(sorted(gruende.items())), 'ohne_diagnose': ohne,
               'bestaetigung': dict(sorted(bestaetigung.items())),
               'haeufigste_meldungen': [{'text': t, 'anzahl': n} for t, n in meldungen.most_common(5)],
               'versorgung': dict(sorted((str(k), v) for k, v in zustaende.items())), 'anteil_veraltet': anteil,
               'warnschwelle': WARN_ANTEIL_VERALTET}
    warnung = None
    if anteil is not None and anteil > WARN_ANTEIL_VERALTET:
        teile = ', '.join(f'{k} {v}' for k, v in sorted(gruende.items(), key=lambda x: -x[1]))
        warnung = (f'Yahoo-Jahresabschluss: {veraltet} von {gesamt} Titeln nur mit gehaltenem, abgelaufenem Block '
                   f'({anteil:.0%}, Schwelle {WARN_ANTEIL_VERALTET:.0%}). Gründe dieses Laufs: {teile or "keine Diagnose"}')
    return eintrag, warnung
