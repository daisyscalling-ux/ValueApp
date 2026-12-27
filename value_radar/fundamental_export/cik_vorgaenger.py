"""Geprüfte Vorgängernummer bei der SEC (cik_vorgaenger_v1, seit 27.12.2026, P81).

Anlass: Sysco und ExxonMobil haben eine neue Muttergesellschaft mit neuer SEC-Nummer (CIK). Unter ihr gibt es noch keinen
Jahresabschluss und keine früheren Meldungen; der gespeicherte Abschluss wurde deshalb nicht mehr erneuert.

Regeln (Liste cik_vorgaenger.json): Gültig nur bei gleicher Notierung, ISIN und neuer CIK, mit https-Quelle, SHA-256, Beleg und
nicht abgelaufener Prüfung. Die Vorgängernummer dient nur als Ersatz, wenn die neue Nummer keinen Jahresabschluss liefert.
"""
import datetime as dt
import json
import pathlib
import re

METHODE = 'cik_vorgaenger_v1'
LISTE = pathlib.Path(__file__).with_name('cik_vorgaenger.json')


def liste_laden(pfad=None):
    try:
        d = json.loads(pathlib.Path(pfad or LISTE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return d.get('eintraege') or [] if d.get('method') == METHODE else []


def _tag(x):
    try:
        return dt.date.fromisoformat(str(x))
    except ValueError:
        return None


def vorgaenger(row, liste=None, heute=None):
    """CIK des Vorgängers (int) oder None."""
    heute = heute or dt.datetime.now(dt.timezone.utc).date()
    cik = str(row.get('cik') or '').strip()
    if not cik.isdigit() or not row.get('isin'):
        return None
    for e in liste_laden() if liste is None else liste:
        if (e.get('listing_symbol'), e.get('isin'), e.get('cik')) != (row.get('listing_symbol'), row['isin'], int(cik)):
            continue
        ab, rv, ex = (_tag(e.get(k)) for k in ('ab', 'reviewed_on', 'review_expires'))
        alt = e.get('cik_vorgaenger')
        if (ab and rv and ex and ab <= rv <= heute <= ex and isinstance(alt, int) and alt > 0 and alt != int(cik) and e.get('beleg')
                and str(e.get('source_url', '')).startswith('https://') and re.fullmatch(r'[0-9a-f]{64}', str(e.get('sha256', '')))):
            return alt
    return None
