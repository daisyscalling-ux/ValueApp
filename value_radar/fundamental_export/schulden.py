"""Gesamtschulden ohne Anbieterwert (seit 06.12.2026, Entscheidungen des Nutzers nach Messung).

Befund 06.12.2026: 32 Unternehmen ohne „Total Debt“ im Jahresabschluss. Bei 21 davon rechnete die Bewertung mit den
ROIC-Nettoschulden desselben Jahres; ROIC setzt die Schulden dort auf 0, die Nettoschulden waren also nur −Kasse.
Für schuldenfreie Firmen (Keyence, Fanuc, Nintendo) stimmt das, für E.ON, Knorr-Bremse, Novonesis und Siegfried nicht.
Regel (Entscheidung „Offen, außer geprüft schuldenfrei“):
- Die App übernimmt keine ROIC-Schuld von 0 mehr (valueapp-cf fundamental-supplement.ts); ohne Gesamtschulden bleiben die
  Nettoschulden offen und die EV-Methoden fallen weg.
- US-Abschluss: Finanzschulden aus demselben 10-K (Block operating_lease, finanzschulden_sec), wenn der Posten vollständig ist
  (Gesamtposten oder langfristiger plus kurzfristiger Teil). Ohne Operating-Leasing; die Leasing-Einordnung ist dann
  „nicht enthalten“. Kennzeichnung sec_finanzschulden_v1.
- Geprüft schuldenfrei: kuratierte Liste schuldenfrei.json je Notierung, ISIN und Geschäftsjahr mit Beleg aus dem
  Geschäftsbericht (Quell-URL, Prüfsumme, Seite, Prüfdatum, Ablauf). Dann Gesamtschulden 0 (Kredite und Anleihen; Leasing
  nicht enthalten). Kennzeichnung gepruefte_schuldenfreiheit_v1.
Ein fehlender Schulden-Tag im 10-K ist kein Beleg: 45 US-Titel mit Yahoo-Schulden haben keinen der 26 geprüften Tags
(z. B. Cisco 29,5 Mrd., Nvidia 11,0 Mrd., Medtronic 28,0 Mrd. $).
"""
import datetime as dt
import json
import math
import pathlib

SEC_METHODE = 'sec_finanzschulden_v1'
FREI_METHODE = 'gepruefte_schuldenfreiheit_v1'
LISTE = pathlib.Path(__file__).with_name('schuldenfrei.json')
# Belegt unvollständige Anbieterschulden (seit 31.12.2026, P118, Entscheidung des Nutzers): Yahoo und ROIC melden bei einigen
# Titeln nur das Leasing (Carrefour 5,3 statt 15,6 Mrd. €). Der Bericht ersetzt den Anbieterwert nur, solange dieser genau dem
# geprüften falschen Wert entspricht; liefert der Anbieter etwas anderes, gilt der Anbieter.
BERICHT_METHODE = 'schulden_bericht_v1'
LISTE_BERICHT = pathlib.Path(__file__).with_name('schulden_bericht.json')
ANBIETER_TOLERANZ = 0.001
STICHTAG_TOLERANZ_TAGE = 15      # Keyence: Geschäftsjahr bis 20.03., Yahoo führt 31.03.
# Unvollständige Posten: nur ein Teil (langfristig ohne kurzfristig oder umgekehrt) unterschätzt die Schulden (BDX).
TEILPOSTEN = {'LongTermDebtNoncurrent', 'LongTermDebtCurrent', 'LongTermDebtAndCapitalLeaseObligations',
              'LongTermDebtAndCapitalLeaseObligationsCurrent'}
KURZ = {'ShortTermBorrowings', 'CommercialPaper'}
GESAMT_FL = {'DebtAndCapitalLeaseObligations', 'LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities',
             'LongTermDebt', 'DebtLongtermAndShorttermCombinedAmount'}
PAARE = ({'LongTermDebtNoncurrent', 'LongTermDebtCurrent'},
         {'LongTermDebtAndCapitalLeaseObligations', 'LongTermDebtAndCapitalLeaseObligationsCurrent'})


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def vollstaendig(tag):
    """Posten vollständig: ein Gesamtposten oder ein vollständiges Paar (lang + kurz), Kurzfristkredite dürfen dazukommen."""
    teile = set(str(tag or '').split('+')) - KURZ
    if not teile:
        return False
    if len(teile) == 1:
        return next(iter(teile)) in GESAMT_FL
    return any(teile == p for p in PAARE)


def _hinweis(data, text):
    liste = data.setdefault('issues', [])
    if text not in liste:
        liste.append(text)


def _ohne_schulden(a):
    return isinstance(a, dict) and isinstance(a.get('fields'), dict) and not _zahl(a['fields'].get('total_debt'))


def _setzen(a, wert, quelle):
    f = dict(a['fields']); f['total_debt'] = float(wert)
    a = {**a, 'fields': f, 'field_sources': {**(a.get('field_sources') or {}), 'total_debt': quelle}}
    if isinstance(a.get('missing_fields'), list):
        a['missing_fields'] = [k for k in a['missing_fields'] if k != 'total_debt']
    return a


def sec_einsetzen(data):
    """Fehlende Gesamtschulden eines US-Abschlusses aus den SEC-Finanzschulden desselben Stichtags (Block operating_lease)."""
    a, ol = data.get('annual'), data.get('operating_lease')
    if not _ohne_schulden(a) or not isinstance(ol, dict) or a.get('currency') != 'USD' or ol.get('currency') != 'USD':
        return data
    s = ol.get('finanzschulden_sec')
    if ol.get('end') != a.get('end') or not isinstance(s, dict) or not _zahl(s.get('wert')) or s['wert'] < 0:
        return data
    if not vollstaendig(s.get('tag')):
        _hinweis(data, f"Gesamtschulden offen: SEC-Finanzschulden unvollständig ({s.get('tag')})")
        return data
    quelle = {'derivation': SEC_METHODE, 'source': ol.get('source'), 'source_url': ol.get('source_url'), 'sha256': ol.get('sha256'),
              'tag': s.get('tag'), 'accession': s.get('accession'), 'end': s.get('ende'),
              'hinweis': 'Finanzschulden aus dem 10-K (Kredite, Anleihen, Finanzierungsleasing; ohne Operating-Leasing); Anbieter lieferte keine Gesamtschulden'}
    data['annual'] = _setzen(a, s['wert'], quelle)
    lease = ol.get('operating_lease_liability')
    if isinstance(lease, dict) and _zahl(lease.get('wert')) and lease['wert'] > 0:
        data['operating_lease'] = {**ol, 'total_debt': float(s['wert']), 'einordnung': 'nicht_enthalten', 'grund': None,
                                   'gesamtschulden_ersatz': SEC_METHODE}
    return data


def _datum(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def eintrag_gueltig(e, heute):
    """Pflichtfelder, Prüfung nicht abgelaufen, Beleg mit Quelle und Prüfsumme."""
    if not isinstance(e, dict) or e.get('method') != FREI_METHODE:
        return False
    if not all(isinstance(e.get(k), str) and e[k].strip() for k in ('listing_symbol', 'isin', 'beleg', 'source_url', 'sha256')):
        return False
    gj, rv, ab = _datum(e.get('geschaeftsjahr_ende')), _datum(e.get('reviewed_on')), _datum(e.get('review_expires'))
    return bool(gj and rv and ab and rv <= heute <= ab and len(e['sha256']) == 64 and e['source_url'].startswith('https://'))


def frei_einsetzen(data, row, liste=None, heute=None):
    """Gesamtschulden 0 bei geprüfter Schuldenfreiheit: gleiche Notierung, ISIN und Geschäftsjahr (±15 Tage), Prüfung gültig."""
    a = data.get('annual')
    if not _ohne_schulden(a):
        return data
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    if liste is None:
        liste = json.loads(LISTE.read_text(encoding='utf-8')) if LISTE.exists() else {}
    if (liste or {}).get('method') != FREI_METHODE:
        return data
    sym, isin, ende = row.get('listing_symbol') or row.get('ticker'), row.get('isin'), _datum(a.get('end'))
    for e in liste.get('eintraege') or []:
        if not eintrag_gueltig(e, heute) or e['listing_symbol'] != sym:
            continue
        if e['isin'] != isin:
            _hinweis(data, 'Geprüfte Schuldenfreiheit verworfen: ISIN abweichend')
            return data
        if not ende or abs((ende - _datum(e['geschaeftsjahr_ende'])).days) > STICHTAG_TOLERANZ_TAGE:
            _hinweis(data, 'Geprüfte Schuldenfreiheit gilt für ein anderes Geschäftsjahr; Gesamtschulden offen')
            return data
        quelle = {'derivation': FREI_METHODE, 'source_url': e['source_url'], 'sha256': e['sha256'], 'seite': e.get('seite'),
                  'geschaeftsjahr_ende': e['geschaeftsjahr_ende'], 'beleg': e['beleg'][:300], 'reviewed_on': e['reviewed_on'],
                  'review_expires': e['review_expires'],
                  'hinweis': 'Geprüft schuldenfrei laut Geschäftsbericht: keine Kredite oder Anleihen; Leasingverbindlichkeiten nicht enthalten'}
        data['annual'] = _setzen(a, 0.0, quelle)
        return data
    return data


def bericht_gueltig(e, heute):
    """Pflichtfelder, Prüfung nicht abgelaufen, Posten ergeben die Summe, Summe über dem Anbieterwert."""
    if not isinstance(e, dict) or e.get('method') != BERICHT_METHODE:
        return False
    if not all(isinstance(e.get(k), str) and e[k].strip() for k in ('listing_symbol', 'isin', 'waehrung', 'beleg', 'source_url', 'sha256', 'seite')):
        return False
    gj, rv, ab = _datum(e.get('geschaeftsjahr_ende')), _datum(e.get('reviewed_on')), _datum(e.get('review_expires'))
    if not (gj and rv and ab and rv <= heute <= ab and len(e['sha256']) == 64 and e['source_url'].startswith('https://')):
        return False
    w, a, p = e.get('gesamtschulden'), e.get('anbieter_wert'), e.get('posten')
    if not (_zahl(w) and _zahl(a) and isinstance(p, list) and p and all(isinstance(x, dict) and _zahl(x.get('wert')) and x['wert'] >= 0 for x in p)):
        return False
    return w > a >= 0 and abs(sum(x['wert'] for x in p) - w) <= 1


def bericht_einsetzen(data, row, liste=None, heute=None):
    """Belegte Gesamtschulden statt eines geprüft unvollständigen Anbieterwerts: gleiche Notierung, ISIN, Währung und Geschäftsjahr."""
    a = data.get('annual')
    if not isinstance(a, dict) or not isinstance(a.get('fields'), dict):
        return data
    wert, alt = a['fields'].get('total_debt'), (a.get('field_sources') or {}).get('total_debt')
    eigen = isinstance(alt, dict) and alt.get('derivation') == BERICHT_METHODE
    if not _zahl(wert):
        return data
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    if liste is None:
        liste = json.loads(LISTE_BERICHT.read_text(encoding='utf-8')) if LISTE_BERICHT.exists() else {}
    if (liste or {}).get('method') != BERICHT_METHODE:
        return data
    sym = row.get('listing_symbol') or row.get('ticker')
    for e in liste.get('eintraege') or []:
        if not bericht_gueltig(e, heute) or e['listing_symbol'] != sym:
            continue
        if e['isin'] != row.get('isin'):
            _hinweis(data, 'Belegte Gesamtschulden verworfen: ISIN abweichend')
            return data
        if a.get('end') != e['geschaeftsjahr_ende'] or a.get('currency') != e['waehrung']:
            return data
        if not eigen and abs(wert - e['anbieter_wert']) > ANBIETER_TOLERANZ * max(e['anbieter_wert'], 1):
            _hinweis(data, 'Belegte Gesamtschulden nicht eingesetzt: Der Anbieter liefert inzwischen einen anderen Wert')
            return data
        quelle = {'derivation': BERICHT_METHODE, 'isin': e['isin'], 'end': e['geschaeftsjahr_ende'], 'anbieter_wert': float(e['anbieter_wert']),
                  'posten': e['posten'], 'source_url': e['source_url'], 'sha256': e['sha256'], 'seite': e['seite'], 'beleg': e['beleg'][:300],
                  'reviewed_on': e['reviewed_on'], 'review_expires': e['review_expires'],
                  'hinweis': 'Gesamtschulden laut Konzernbilanz mit Leasing; der Anbieterwert ließ Kredite, Anleihen oder Konzerndarlehen weg'}
        data['annual'] = _setzen(a, e['gesamtschulden'], quelle)
        return data
    return data
