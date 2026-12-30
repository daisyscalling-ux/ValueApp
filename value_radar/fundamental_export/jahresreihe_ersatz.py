"""Fehlendes Eigenkapital und EPS aus der Yahoo-Jahresreihe (seit 30.12.2026, P103, Entscheidung des Nutzers).

Befund: Bei 25 US-Titeln nennt die SEC-Datenschnittstelle kein Eigenkapital; KBV und Eigenkapitalrendite fehlen dann in der Bewertung.
Die Jahresreihe je Aktie derselben Datei hat den Yahoo-Wert. Bei CaixaBank fehlt so der Gewinn je Aktie.

eigenkapital_jahresreihe_v1, alles nötig, sonst bleibt das Eigenkapital offen:
- SEC-Jahresabschluss ohne Eigenkapital; ein vorhandener Wert wird nie überschrieben.
- Genau ein Yahoo-Jahr mit Stichtag ±STICHTAG_TAGE, gleicher Währung und Jahresgewinn auf GEWINN gleich, vor höchstens
  ALTER_TAGE geliefert. Eigenkapital ungleich 0 und nicht größer als die Bilanzsumme. Negative Werte sind echt.

eps_jahresreihe_v1: zusätzlich nur für die geprüfte Liste EPS_LISTE (Notierung, ISIN, Geschäftsjahr, Prüfdatum mit Ablauf). Nicht
allgemein: Bei Comcast, FedEx, Honeywell u. a. fehlt das EPS wegen einer Abspaltung oder einer Prüfung.

Der Ersatz wird bei jedem Lauf neu belegt; `ohne_ersatz` nimmt ihn vor dem Abgleich mit dem Vorstand zurück.
"""
import copy
import datetime as dt
import hashlib
import json
import math

EK_METHODE = 'eigenkapital_jahresreihe_v1'
EPS_METHODE = 'eps_jahresreihe_v1'
STICHTAG_TAGE = 7
GEWINN = 0.001
ALTER_TAGE = 30
EPS_GEWINN = 0.05   # EPS × Aktienzahl des Jahres gegen den Jahresgewinn
QUELLE = 'Yahoo annual statements'
EPS_LISTE = (
    {'listing_symbol': 'BME:CABK', 'isin': 'ES0140609019', 'currency': 'EUR', 'end': '2025-12-31', 'reviewed_on': '2026-12-30',
     'review_expires': '2027-12-30'},
)


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def ohne_ersatz(data):
    """Ersatzwerte entfernen (Kopie, wenn etwas zu tun ist)."""
    fs = ((data or {}).get('annual') or {}).get('field_sources') or {}
    weg = [k for k, m in (('equity', EK_METHODE), ('eps_trailing', EPS_METHODE)) if (fs.get(k) or {}).get('derivation') == m]
    if not weg:
        return data
    data = copy.deepcopy(data)
    for k in weg:
        data['annual']['field_sources'].pop(k)
        data['annual']['fields'].pop(k, None)
    return data


def _jahr(data, heute):
    """Das eine Yahoo-Jahr, das Stichtag, Währung und Jahresgewinn des Abschlusses trifft, sonst None."""
    a = data.get('annual') or {}
    ende, ni, h = _tag(a.get('end')), (a.get('fields') or {}).get('net_income'), _tag(heute)
    if not ende or not h or not a.get('currency') or not _zahl(ni) or ni == 0:
        return None
    nah = [j for j in (data.get('per_share') or {}).get('jahre') or [] if _tag(j.get('end')) and abs((_tag(j['end']) - ende).days) <= STICHTAG_TAGE]
    if len(nah) != 1:
        return None
    j = nah[0]
    g, z = (j.get('fields') or {}).get('net_income'), _tag(j.get('zuletzt_geliefert'))
    if j.get('herkunft') != 'yahoo' or j.get('currency') != a['currency'] or not _zahl(g) or abs(g - ni) > GEWINN * abs(ni):
        return None
    return j if z and 0 <= (h - z).days <= ALTER_TAGE else None


def _quelle(data, j, methode, feld, isin, grund):
    a, w = data['annual'], j['fields'][feld]
    beleg = {'end': j['end'], 'currency': j['currency'], 'net_income': j['fields']['net_income'], feld: w}
    ys = data.get('yahoo_symbol')
    return {'derivation': methode, 'source': QUELLE, 'source_url': f'https://finance.yahoo.com/quote/{ys}/financials/', 'end': a['end'],
            'quelle_stichtag': j['end'], 'currency': a['currency'], 'retrieved_at': j['zuletzt_geliefert'],
            'sha256': hashlib.sha256(json.dumps(beleg, sort_keys=True).encode()).hexdigest(),
            'inputIdentity': {'listing_symbol': data['symbol'], 'isin': isin, 'currency': a['currency']},
            'matched_fields': ['net_income'], 'wert': w, 'gewinn_quelle': j['fields']['net_income'], 'grund': grund}


def einsetzen(data, isin, heute, liste=EPS_LISTE):
    """Beide Ersatzwerte neu belegen; ohne Beleg bleibt das Feld offen."""
    data = ohne_ersatz(data)
    a = data.get('annual') or {}
    j = _jahr(data, heute) if isin and data.get('symbol') else None
    if not j:
        return data
    f, jf, neu = a['fields'], j['fields'], {}
    ek, summe = jf.get('equity'), f.get('total_assets')
    if f.get('equity') is None and str(a.get('source')).startswith('SEC companyfacts') and _zahl(ek) and ek != 0 \
            and _zahl(summe) and ek <= summe:
        neu['equity'] = _quelle(data, j, EK_METHODE, 'equity', isin, 'SEC-Datenschnittstelle nennt kein Eigenkapital für diesen Abschluss')
    e = next((x for x in liste if (x['listing_symbol'], x['isin'], x['currency'], x['end']) == (data['symbol'], isin, a['currency'], a['end'])
              and x['reviewed_on'] <= str(heute)[:10] <= x['review_expires']), None)
    eps, aktien, ni = jf.get('eps_diluted'), jf.get('shares'), f['net_income']
    split = any(str((s or {}).get('date', ''))[:10] > a['end'] for s in data.get('splits') or [])
    if e and f.get('eps_trailing') is None and not split and str(a.get('source')) == QUELLE and _zahl(eps) and _zahl(aktien) and aktien > 0 \
            and abs(eps * aktien - ni) <= EPS_GEWINN * abs(ni):
        q = _quelle(data, j, EPS_METHODE, 'eps_diluted', isin, 'Yahoo liefert das EPS dieses Abschlusses seit Dezember 2026 nicht mehr')
        neu['eps_trailing'] = q | {'aktien': aktien, 'reviewed_on': e['reviewed_on'], 'review_expires': e['review_expires'],
                                   'wert_geliefert': ((j.get('feld_quellen') or {}).get('eps_diluted') or {}).get('zuletzt_geliefert') or j['zuletzt_geliefert']}
    if not neu:
        return data
    data = copy.deepcopy(data)
    for k, q in neu.items():
        data['annual']['fields'][k] = q['wert']
        data['annual'].setdefault('field_sources', {})[k] = q
    return data
