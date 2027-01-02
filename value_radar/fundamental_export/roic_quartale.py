"""ROIC-Quartals-EPS als gekennzeichneter Lückenfüller (roic_quartal_v1, seit 20.12.2026, Entscheidung des Nutzers
„Nur Lücke füllen“, P41).

Anlass: Die App prüft die Gewinnbasis des Konsens an den letzten vier Quartalen (konsens_quartalsbasis_v1). Dafür braucht
jedes der vier Quartale ein bereinigtes EPS (Yahoo-Gewinnüberraschungen) und ein berichtetes EPS oder einen Quartalsgewinn
(Yahoo-Quartals-GuV). Messung 20.12.2026 über 1.756 Dateien: Bei 130 Titeln fehlt genau ein berichtetes Quartal, meist das
jüngste (Yahoo-Quartals-GuV hinkt nach). ROIC liefert im Tarif Individual Quartals-GuVs (Probe 20.12.2026, Lauf 50640121245).

Diese Datei erzeugt und prüft nur den Rohblock `quartal_roic`. Ob ein Quartal ersetzt wird, entscheidet die App beim Lesen
(fundamental-supplement.ts, roic_quartal_eps_v1: genau ein fehlendes Quartal, Gegenprobe an den übrigen). Der Yahoo-Block
`quartal_ist` bleibt unverändert; ROIC überschreibt nie einen Yahoo-Wert.

Abruf nur, wenn das Fenster genau eine Lücke hat und alle vier Quartale ein bereinigtes EPS haben (sonst hilft ROIC nicht).
Identität: ROIC-Notierung über roic.aufloesen (strikte Notierungsprüfung), ISIN gleich der des Universums; ohne ISIN kein Abruf.
Nur Zeilen mit period_type quarterly und derselben Währung wie die Yahoo-Quartale.
"""
import datetime as dt
import hashlib
import json
import math

METHODE = 'roic_quartal_v1'
QUELLE = 'ROIC v3 quarterly income statement'
LIMIT = 8            # zwei Jahre; Tarif Individual erlaubt 20
TAGE_TOLERANZ = 7    # Stichtag ROIC gegen Yahoo
MAX_ALTER_TAGE = 7   # gespeicherter Block wird erst danach neu abgefragt, solange die Lücke dieselbe ist


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _datum(x):
    try:
        return dt.date.fromisoformat(str(x)[:10])
    except ValueError:
        return None


def fenster(data):
    """Die vier jüngsten Quartale der Gewinnüberraschungen und die darunter ohne berichtetes EPS und ohne Quartalsgewinn.
    Rückgabe (quartale, luecken) oder (None, grund)."""
    su, qi = data.get('surprises') or {}, data.get('quartal_ist') or {}
    if not su.get('usable') or not qi.get('usable'):
        return None, 'Quartalszahlen fehlen'
    ist = {q.get('quarter_end'): q for q in qi.get('quartale') or [] if isinstance(q, dict)}
    qs = sorted([q for q in su.get('quarters') or [] if isinstance(q, dict) and _datum(q.get('quarter_end'))],
                key=lambda q: q['quarter_end'], reverse=True)[:4]
    if len(qs) < 4 or not all(_zahl(q.get('eps_actual')) for q in qs):
        return None, 'keine vier Quartale mit bereinigtem EPS'
    luecken = [q['quarter_end'] for q in qs if not _zahl((ist.get(q['quarter_end']) or {}).get('eps_diluted'))
               and not _zahl((ist.get(q['quarter_end']) or {}).get('net_income_common'))]
    return [q['quarter_end'] for q in qs], luecken


def benoetigt(data):
    """True, wenn genau ein berichtetes Quartal im Fenster fehlt."""
    qs, luecken = fenster(data)
    return qs is not None and len(luecken) == 1


def block_bauen(symbol, isin, aufl, zeilen, waehrung, jetzt=None):
    """Rohblock aus ROIC-Zeilen. Rückgabe (block, None) oder (None, grund). Prüft Identität, Art und Währung je Zeile."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    if not isin:
        return None, 'ISIN der Notierung fehlt'
    if not aufl or not aufl.get('symbol'):
        return None, 'ROIC: keine eindeutige Notierung'
    if aufl.get('isin') != isin:
        return None, f"ROIC: ISIN {aufl.get('isin')} statt {isin}"
    if not isinstance(zeilen, list) or not zeilen:
        return None, 'ROIC: keine Quartalszeilen'
    quartale, verworfen = [], {}
    for z in zeilen:
        if not isinstance(z, dict):
            continue
        d = _datum(z.get('period_end_date') or z.get('date'))
        grund = (None if str(z.get('period_type', '')).lower() in ('quarterly', 'quarter') else 'keine Quartalszeile') or \
                (None if d else 'Stichtag fehlt') or \
                (None if not z.get('symbol') or z.get('symbol') == aufl['symbol'] else 'anderes Symbol') or \
                (None if z.get('currency') == waehrung else f"Währung {z.get('currency')} statt {waehrung}")
        if grund:
            verworfen[grund] = verworfen.get(grund, 0) + 1
            continue
        quartale.append({'quarter_end': d.isoformat(), 'period_label': z.get('period_label'), 'fiscal_year': z.get('fiscal_year'),
                         'eps_diluted': z['diluted_eps'] if _zahl(z.get('diluted_eps')) else None,
                         'net_income': z['is_net_income'] if _zahl(z.get('is_net_income')) else None,
                         'currency': z.get('currency')})
    if not quartale:
        return None, 'ROIC: keine verwendbare Quartalszeile (' + ', '.join(f'{k}: {v}' for k, v in sorted(verworfen.items())) + ')'
    quartale.sort(key=lambda q: q['quarter_end'], reverse=True)
    roh = json.dumps(zeilen, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return {'method': METHODE, 'source': QUELLE,
            'source_url': f"https://api.roic.ai/v3.0.0/fundamental/income-statement/{zeilen[0].get('symbol_quelle') or aufl['symbol']}?period_type=quarterly&order=desc&limit={LIMIT}",
            'as_of': jetzt.isoformat(), 'sha256': hashlib.sha256(roh).hexdigest(), 'sha256_basis': 'kanonisches JSON der Antwortzeilen',
            'currency': waehrung,
            'inputIdentity': {'listing_symbol': symbol, 'isin': isin, 'roic_symbol': aufl['symbol'], 'roic_isin': aufl.get('isin'),
                              'currency': waehrung, 'security_type': aufl.get('type'),
                              # boersenwechsel_v1 (roic.py): Abschlüsse stehen bei ROIC noch unter der früheren Notierung.
                              **({'fruehere_notierung': zeilen[0]['symbol_quelle']} if zeilen[0].get('symbol_quelle') else {})},
            'verworfen': verworfen, 'quartale': quartale[:LIMIT]}, None


def einsetzen(data, isin, aufloesen, abrufen, jetzt=None):
    """Setzt data['quartal_roic'] (oder entfernt ihn, wenn keine Lücke besteht). Ein Abruf nur bei genau einer Lücke und
    wenn kein höchstens MAX_ALTER_TAGE alter Block dieser Notierung das Lückenquartal schon enthält. Fehler lassen den
    gespeicherten Block stehen (datiert; die App prüft die Frische)."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    alt = data.get('quartal_roic')
    qs, luecken = fenster(data)
    if qs is None or len(luecken) != 1:
        data.pop('quartal_roic', None)
        return data
    s = data.get('symbol')
    if isinstance(alt, dict) and alt.get('method') == METHODE and (alt.get('inputIdentity') or {}).get('listing_symbol') == s:
        try:
            frisch = (jetzt - dt.datetime.fromisoformat(alt['as_of'])).days <= MAX_ALTER_TAGE
        except (KeyError, TypeError, ValueError):
            frisch = False
        l = _datum(luecken[0])
        if frisch and any(abs((_datum(q.get('quarter_end')) - l).days) <= TAGE_TOLERANZ for q in alt.get('quartale') or [] if _datum(q.get('quarter_end'))):
            return data
    waehrung = (data.get('quartal_ist') or {}).get('currency')
    try:
        aufl = aufloesen(s) if isin else None
        zeilen = abrufen(aufl['symbol']) if aufl and aufl.get('symbol') and aufl.get('isin') == isin else None
    except Exception:
        return data
    block, grund = block_bauen(s, isin, aufl, zeilen, waehrung, jetzt)
    if block:
        data['quartal_roic'] = block
    else:
        data.setdefault('issues', []).append(f'ROIC-Quartale nicht übernommen: {grund}')
    return data


def roic_aufloesen(symbol):
    import pathlib, sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    import roic
    return roic.aufloesen(symbol)


def roic_abrufen(roic_symbol):
    import pathlib, sys
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    import roic
    return roic.income_quarterly(roic_symbol, limit=LIMIT)


def probelauf(ordner, universum, ziel):
    """Nur Messung: Rohblöcke für alle Dateien mit genau einer Lücke, ohne Dateien zu ändern."""
    import pathlib
    isins = {r.get('listing_symbol'): r.get('isin') for r in json.loads(pathlib.Path(universum).read_text(encoding='utf-8')).get('kandidaten') or []}
    erg, zaehlung = {}, {}
    for p in sorted(pathlib.Path(ordner).glob('*.json')):
        if p.name == 'index.json':
            continue
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not benoetigt(d):
            continue
        d.pop('quartal_roic', None)
        d['issues'] = []
        d = einsetzen(d, isins.get(d.get('symbol')), roic_aufloesen, roic_abrufen)
        k = 'block' if d.get('quartal_roic') else (d['issues'][-1] if d['issues'] else 'Abruf fehlgeschlagen')
        zaehlung[k] = zaehlung.get(k, 0) + 1
        erg[d.get('symbol')] = d.get('quartal_roic') or {'grund': k}
    doc = {'method': 'roic_quartal_probelauf_v1', 'zeit': dt.datetime.now(dt.timezone.utc).isoformat(), 'zaehlung': zaehlung, 'titel': erg}
    pathlib.Path(ziel).write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(zaehlung, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    import sys
    if len(sys.argv) == 5 and sys.argv[1] == 'probelauf':
        probelauf(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        print('Aufruf: roic_quartale.py probelauf <fundamentals-ordner> <cf_universum.json> <ausgabe.json>')
        sys.exit(2)
