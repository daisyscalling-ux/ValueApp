"""Fehlendes Geschäftsjahr der Cashflow-Reihe aus EDINET (cash_edinet_v1, seit 28.12.2026, P91, Entscheidung des Nutzers).

Yahoo liefert bei einigen japanischen Titeln das jüngste Geschäftsjahr nicht; die Reihe für die Cash-Conversion altert dann
über 550 Tage und der DCF bleibt offen. Der Jahresbericht liegt aber schon in cf_edinet_cashflow.json (operativer Cashflow,
Investitionen brutto: Sachanlagen + Immaterielle) und cf_edinet_je_aktie.json (Jahresgewinn). Das Jahr wird als eigener Block
cash_history.edinet neben die Yahoo-Jahre gestellt, nie in sie gemischt; die App prüft und hängt an (cash-conversion.ts).

Nur EDINET: gemessen am 28.12.2026 stimmen die Investitionen in 125 von 134 gemeinsamen Jahren auf 1 % mit Yahoo überein. Die
SEC-Reihe enthält nur Sachanlagen (112 von 1.198 Jahren über 20 % niedriger) und ließe Firmen zu gut aussehen.
"""
import datetime as dt
import json
import math
import pathlib

METHODE = 'cash_edinet_v1'
CASH_DATEI = pathlib.Path(__file__).resolve().parents[1] / 'daten' / 'cf_edinet_cashflow.json'
JAHR_TAGE = (330, 400)        # volles Geschäftsjahr
FOLGE_TAGE = (300, 430)       # Abstand zum letzten Yahoo-Jahr, wie check() in cash-conversion.ts
ABRUF_MAX_TAGE = 400          # wie EDINET_MAX_ALTER_TAGE
GEWINN_TOLERANZ = 0.01        # Gewinn des letzten Yahoo-Jahres muss in EDINET gleich sein (gleiche Gewinnabgrenzung)
ABLEITUNGEN = ('gross_ppe_plus_intangibles', 'reported_gross_ppe_and_intangibles_total')
_CASH = None


def cash_laden():
    global _CASH
    if _CASH is None:
        try:
            _CASH = json.loads(CASH_DATEI.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            _CASH = {}
    return _CASH


def _zahl(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _tage(a, b):
    return (dt.date.fromisoformat(str(b)[:10]) - dt.date.fromisoformat(str(a)[:10])).days


def block(data, cash, gewinne, isin, heute=None):
    """(Block, None) oder (None, Grund). Grund None: nichts zu tun."""
    s, h = data.get('symbol') or '', data.get('cash_history')
    if not s.startswith('TSE:') or not isinstance(h, dict) or not h.get('annuals'):
        return None, None
    e = ((cash or {}).get('stocks') or {}).get(s)
    g = ((gewinne or {}).get('stocks') or {}).get(s)
    a = (e or {}).get('annual') or {}
    letzt = max(h['annuals'], key=lambda x: x['end'])
    if not e or not a.get('end') or a['end'] <= letzt['end']:
        return None, None
    heute = heute or dt.datetime.now(dt.timezone.utc).date().isoformat()
    for q in (e, g or {}):
        i = q.get('inputIdentity') or {}
        if not isin or i.get('listing_symbol') != s or i.get('isin') != isin or i.get('currency') != 'JPY':
            return None, 'Identität weicht ab oder ist nicht belegt'
    if a.get('currency') != 'JPY' or any(x.get('currency') != 'JPY' for x in h['annuals']):
        return None, 'Währung weicht ab'
    if not a.get('start') or not JAHR_TAGE[0] <= _tage(a['start'], a['end']) <= JAHR_TAGE[1]:
        return None, 'kein volles Geschäftsjahr'
    if not FOLGE_TAGE[0] <= _tage(letzt['end'], a['end']) <= FOLGE_TAGE[1]:
        return None, 'schließt nicht an das letzte Jahr an'
    if not e.get('retrievedAt') or not 0 <= _tage(e['retrievedAt'], heute) <= ABRUF_MAX_TAGE or a['end'] > heute:
        return None, 'Abruf zu alt'
    f = a.get('fields') or {}
    ocf, capex = f.get('operating_cashflow'), f.get('capex')
    abl = ((a.get('field_sources') or {}).get('capex') or {}).get('derivation')
    if a.get('state') != 'available' or a.get('conflicts') or not _zahl(ocf) or not _zahl(capex) or capex < 0 or abl not in ABLEITUNGEN:
        return None, 'Cashflow oder Investitionen nicht belegt'
    jahre = {}
    for b in sorted(g.get('berichte') or [], key=lambda b: str(b.get('submitDateTime', ''))):
        for j in b.get('jahre') or []:
            if _zahl((j.get('fields') or {}).get('net_income')):
                jahre[j['end']] = (j['fields']['net_income'], b)
    if a['end'] not in jahre or jahre[a['end']][1].get('docID') != a.get('docID'):
        return None, 'Jahresgewinn desselben Berichts fehlt'
    alt, neu = (letzt.get('fields') or {}).get('net_income'), jahre.get(letzt['end'], (None,))[0]
    if not _zahl(alt) or not _zahl(neu) or abs(alt - neu) > max(abs(alt), abs(neu), 1) * GEWINN_TOLERANZ:
        return None, 'Gewinn des letzten gemeinsamen Jahres weicht ab'
    return {'method': METHODE, 'source': 'EDINET (Finanzbehörde Japan)', 'source_url': a.get('source_url'), 'docID': a['docID'],
            'sha256': a.get('fileSha256'), 'published_at': a.get('published_at'), 'retrieved_at': e['retrievedAt'],
            'listing_symbol': s, 'isin': isin, 'start': a['start'], 'end': a['end'], 'currency': 'JPY',
            'fields': {'operating_cashflow': ocf, 'capex': capex, 'net_income': jahre[a['end']][0]}, 'capex_derivation': abl,
            'gewinn_vergleich': {'end': letzt['end'], 'anbieter': alt, 'edinet': neu}}, None


def einsetzen(data, cash, gewinne, isin, heute=None):
    """Setzt oder entfernt cash_history.edinet; liefert Yahoo das Jahr selbst, entfällt der Block."""
    h = data.get('cash_history')
    if not isinstance(h, dict):
        return data
    h.pop('edinet', None)
    h.pop('edinet_status', None)
    b, grund = block(data, cash, gewinne, isin, heute)
    if b:
        h['edinet'] = b
    elif grund:
        h['edinet_status'] = 'EDINET-Geschäftsjahr nicht übernommen: ' + grund
    return data
