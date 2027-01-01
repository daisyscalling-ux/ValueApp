"""Fehlender Gewinn je Aktie einzelner Jahre aus EDINET (eps_edinet_jahr_v1, seit 01.01.2027, P109).

Befund, eigener Fehler: Bei 16 japanischen Titeln fehlt in der Yahoo-Reihe das EPS eines Jahres (meist GJ 2025), obwohl es in der
Fünfjahresübersicht des Jahresberichts steht, die schon in cf_edinet_je_aktie.json liegt. Sie wurde bisher nur für Jahre vor der
Yahoo-Reihe und zum Abgleich genutzt.

Eingesetzt wird nur bei einem fehlenden EPS eines Yahoo- oder Archivjahres, wenn alles zutrifft:
- Notierung, ISIN und JPY gleich; der Abgleich EDINET gegen Yahoo derselben Datei hat bestanden (mindestens ein Jahr).
- Gleicher Stichtag, Jahresgewinn auf GEWINN_TOLERANZ gleich.
- Kein Split nach dem Stichtag: Der Bericht kennt ihn vielleicht nicht, Kurs und EPS stünden auf verschiedener Basis.
- EPS × Aktienzahl trifft den Gewinn auf AKTIEN_TOLERANZ (wie jahr_aus_bestand_v1).
Verwässert; nennt der Bericht keine Verwässerung, das unverwässerte EPS, gekennzeichnet in `eps_art`. Die App prüft erneut.
"""
import copy
import math
import re

METHODE = 'eps_edinet_jahr_v1'
GEWINN_TOLERANZ = 0.01
AKTIEN_TOLERANZ = 0.10


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _edinet_jahre(eintrag):
    """{Stichtag: (Bericht, Felder)}; der neueste Bericht steht zuerst und gilt."""
    out = {}
    for b in eintrag.get('berichte') or []:
        for j in b.get('jahre') or []:
            if isinstance(j.get('end'), str):
                out.setdefault(j['end'], (b, j.get('fields') or {}))
    return out


def _wert(j, jahre, splits):
    """Kennzeichnung mit Wert oder None."""
    f, (b, e) = j.get('fields') or {}, jahre.get(j.get('end'), ({}, {}))
    if not re.fullmatch(r'S[0-9A-Z]{7}', str(b.get('docID'))) or not re.fullmatch(r'[0-9a-f]{64}', str(b.get('fileSha256'))):
        return None
    eps, art = e.get('eps_diluted'), 'verwässert'
    if not _zahl(eps):
        eps, art = e.get('eps_basic'), 'unverwässert (keine Verwässerung berichtet)'
    g, gb, sh = f.get('net_income'), e.get('net_income'), f.get('shares')
    if not all(_zahl(x) for x in (eps, g, gb, sh)) or not g or sh <= 0:
        return None
    if abs(gb / g - 1) > GEWINN_TOLERANZ or abs(eps * sh / g - 1) > AKTIEN_TOLERANZ:
        return None
    if any(isinstance(s, dict) and str(s.get('date', ''))[:10] > j['end'] for s in splits or []):
        return None
    return eps, {'derivation': METHODE, 'docID': b['docID'], 'sha256': b['fileSha256'], 'eps_art': art, 'gewinn_bericht': gb,
                 'source': 'EDINET 有価証券報告書 (主要な経営指標等の推移)', 'source_url': 'https://disclosure2.edinet-fsa.go.jp/'}


def einsetzen(data, edinet, isin):
    ps = data.get('per_share')
    if not str(data.get('symbol', '')).startswith('TSE:') or not isinstance(ps, dict) or not isinstance(ps.get('jahre'), list):
        return data
    eintrag = ((edinet or {}).get('stocks') or {}).get(data['symbol']) or {}
    ident, ab = eintrag.get('inputIdentity') or {}, (ps.get('edinet') or {}).get('abgleich') or {}
    ok = (isin and ident.get('isin') == isin and ident.get('listing_symbol') == data['symbol'] and ident.get('currency') == 'JPY'
          and not ps.get('edinet_status') and _zahl(ab.get('jahre')) and ab['jahre'] >= 1)
    jahre, neu = _edinet_jahre(eintrag) if ok else {}, copy.deepcopy(ps['jahre'])
    for j in neu:
        f, q = j.get('fields'), j.get('feld_quellen') or {}
        if not isinstance(f, dict) or j.get('herkunft') not in (None, 'yahoo', 'archiv') or j.get('currency') != 'JPY':
            continue
        if (q.get('eps_diluted') or {}).get('derivation') == METHODE:   # bisherigen Ersatz zurücknehmen und neu prüfen
            f['eps_diluted'] = None
            q.pop('eps_diluted')
        if not _zahl(f.get('eps_diluted')):
            w = _wert(j, jahre, data.get('splits'))
            if w:
                f['eps_diluted'], q['eps_diluted'] = w
        if q:
            j['feld_quellen'] = q
        else:
            j.pop('feld_quellen', None)
    return data if neu == ps['jahre'] else {**data, 'per_share': {**ps, 'jahre': neu}}
