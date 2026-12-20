"""ROIC-Quartalsprobe (roic_quartal_probe_v1, seit 20.12.2026, Entscheidung des Nutzers).

Frage: Liefert ROIC im Tarif Individual Quartals-GuVs? Am 11.12.2026 lehnte ROIC den Quartals-Endpunkt mit HTTP 402 ab.
Vermutete Ursache (eigener Fehler): angefragt waren 24 Quartale, der Tarif erlaubt 20 (laut Preisliste „20 quarters“).
Ablauf:
- 2 Kontrollabrufe NASDAQ:AAPL mit limit 20 und limit 24 (belegt oder widerlegt die Ursache);
- danach die Titel, deren Prognose wegen fehlender Quartale nicht prüfbar ist („Gewinnbasis der letzten vier Quartale nicht
  prüfbar“ im Universum), je ein Abruf mit limit 20.
Ausgabe nur als Artefakt: Status, Zahl der Quartale, jüngster Stichtag, Währung, vorhandene EPS-Felder, sha256 der Antwort.
Nichts fließt in Bewertung oder Score. Abbruch bei 401 oder 429; Abbruch, wenn auch limit 20 bei AAPL 402 liefert.
"""
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

METHODE = 'roic_quartal_probe_v1'
BASIS = 'https://api.roic.ai/v3.0.0/fundamental/income-statement/'
LIMIT = 20          # Tarif Individual: 20 Quartale
KONTROLLE = 'NASDAQ:AAPL'
PAUSE_S = 0.3       # weit unter 300 Abrufen je Minute
MUSTER = re.compile(r'Gewinnbasis der letzten vier Quartale nicht prüfbar \(([^)]*)\)')
EPS_FELDER = ('is_eps', 'eps', 'is_diluted_eps', 'diluted_eps', 'is_basic_eps', 'basic_eps', 'is_net_income', 'net_income')


def auswahl(universum):
    """Titel mit fehlender Quartalsbasis -> [(symbol, isin, waehrung, grund)], eindeutig und sortiert."""
    out = {}
    for r in universum.get('kandidaten', []):
        m = MUSTER.search(str(r.get('eps_forward_status') or ''))
        s = r.get('listing_symbol')
        if m and isinstance(s, str) and re.fullmatch(r'[A-Z0-9_-]+:[A-Z0-9._-]+', s, re.I):
            out[s] = (s, r.get('isin'), r.get('currency'), m.group(1))
    return [out[k] for k in sorted(out)]


def zusammenfassen(status, roh, symbol):
    """HTTP-Antwort -> Kennzahlen der Abdeckung (ohne Werte aus der Bewertung)."""
    z = {'symbol': symbol, 'status': status, 'sha256': hashlib.sha256(roh).hexdigest() if roh else None}
    if status != 200:
        try:
            z['fehler'] = (json.loads(roh).get('error') or {}).get('code')
        except Exception:
            z['fehler'] = None
        return z
    d = json.loads(roh)
    zeilen = d.get('data') if isinstance(d, dict) else None
    if not isinstance(zeilen, list):
        z['fehler'] = 'unbekanntes_format'
        return z
    q = [r for r in zeilen if isinstance(r, dict) and str(r.get('period_type', '')).lower() in ('quarterly', 'quarter')]
    enden = sorted(str(r.get('period_end_date') or r.get('date') or '')[:10] for r in q)
    z.update({'zeilen': len(zeilen), 'quartale': len(q), 'juengster': enden[-1] if enden else None, 'aeltester': enden[0] if enden else None,
              'waehrungen': sorted({str(r.get('currency')) for r in q if r.get('currency')}),
              'eps_felder': sorted({k for r in q for k in EPS_FELDER if isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool)}),
              'felder_beispiel': sorted(q[0].keys())[:80] if q else []})
    return z


def abrufen(symbol, limit, key, oeffnen=urllib.request.urlopen):
    url = BASIS + urllib.parse.quote(symbol, safe=':') + '?' + urllib.parse.urlencode({'period_type': 'quarterly', 'order': 'desc', 'limit': limit})
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + key, 'User-Agent': 'value-radar-probe'})
    try:
        with oeffnen(req, timeout=30) as r:
            return r.status, r.read(5_000_000)
    except urllib.error.HTTPError as e:
        return e.code, e.read(100_000)


def lauf(universum, key, oeffnen=urllib.request.urlopen, schlafen=time.sleep, jetzt=None):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    erg = {'method': METHODE, 'zeit': jetzt.isoformat(timespec='seconds'), 'limit': LIMIT, 'kontrolle': [], 'titel': [], 'abbruch': None}
    for lim in (LIMIT, 24):
        st, roh = abrufen(KONTROLLE, lim, key, oeffnen)
        z = zusammenfassen(st, roh, KONTROLLE)
        z['limit'] = lim
        erg['kontrolle'].append(z)
        schlafen(PAUSE_S)
        if st in (401, 429):
            erg['abbruch'] = f'Kontrolle HTTP {st}'
            return erg
    if erg['kontrolle'][0]['status'] != 200:
        erg['abbruch'] = 'Kontrolle mit limit 20 nicht erfolgreich: Quartale im Tarif nicht verfügbar'
        return erg
    for sym, isin, cur, grund in auswahl(universum):
        st, roh = abrufen(sym, LIMIT, key, oeffnen)
        z = zusammenfassen(st, roh, sym)
        z.update({'isin': isin, 'waehrung_notierung': cur, 'grund_universum': grund})
        erg['titel'].append(z)
        schlafen(PAUSE_S)
        if st in (401, 429):
            erg['abbruch'] = f'{sym}: HTTP {st}'
            break
    t = erg['titel']
    erg['zaehlung'] = {'titel': len(t), 'http_200': sum(x['status'] == 200 for x in t), 'mit_4_quartalen': sum((x.get('quartale') or 0) >= 4 for x in t),
                       'mit_eps': sum(bool(x.get('eps_felder')) for x in t), 'status': {str(s): sum(x['status'] == s for x in t) for s in sorted({x['status'] for x in t})}}
    return erg


def main():
    key = os.environ.get('ROIC_API_KEY')
    if not key:
        sys.exit('ROIC_API_KEY fehlt')
    uni = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))
    erg = lauf(uni, key)
    Path(sys.argv[2]).write_text(json.dumps(erg, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({'kontrolle': [(k['limit'], k['status'], k.get('quartale'), k.get('fehler')) for k in erg['kontrolle']],
                      'zaehlung': erg.get('zaehlung'), 'abbruch': erg['abbruch']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
