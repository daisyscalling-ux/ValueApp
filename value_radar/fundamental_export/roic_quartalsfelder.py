"""Messung: Liefert ROIC Umsatz, EBIT und verwässerte Aktienzahl je Quartal (roic_quartalsfelder_probe_v1, seit 22.12.2026, P28)?

Anlass: Yahoo liefert seit Dezember 2026 keinen neuen Quartalsumsatz und kein Quartals-EPS (22.12.: 0 von 1.082 Titeln
frisch, alles aus dem Bestand). Die eigene Schätzung soll Jahr 1 aus berichteten Quartalen und geschätztem Rest bilden;
Entscheidung des Nutzers: ROIC ergänzt fehlende Werte, geprüft an überlappenden Yahoo-Quartalen.

Nur Messung: keine Datei wird geändert, nichts fließt in Bewertung oder Score. Identität, Zeilenart und Währung prüft
roic_quartale.block_bauen (gleiche ISIN, nur Quartalszeilen, Berichtswährung). Je Titel 2 Abrufe (Suche, Quartale).
"""
import datetime as dt
import json
import pathlib
import statistics
import sys

import roic_quartale as R

METHODE = 'roic_quartalsfelder_probe_v1'
# Feld -> (ROIC-Schlüssel in Reihenfolge, Yahoo-Feld in quartal_ist). Schlüssel wie in den Jahreszeilen (roic.ts, eps_zweitquelle.py).
FELDER = {'umsatz': (('is_sales_revenue_turnover', 'is_sales_and_services_revenues'), 'revenue'),
          'ebit': (('is_oper_income',), 'ebit'),
          'gewinn': (('is_net_income',), 'net_income_common'),
          'aktien': (('is_sh_for_diluted_eps',), None)}
MAX_FEHLER_IN_FOLGE = 25   # so viele Titel ohne jede Antwort hintereinander: Kontingent oder Schlüssel, Abbruch


def bedarf(data):
    """Titel mit möglicher Jahresschätzung (Umsatz, EBIT, Gewinn und Währung im Jahresabschluss)."""
    a = data.get('annual') or {}
    f = a.get('fields') or {}
    return bool(a.get('end') and a.get('currency') and R._zahl(f.get('revenue')) and f['revenue'] > 0 and R._zahl(f.get('ebit')) and R._zahl(f.get('net_income')))


def ohne_ebit(data):
    """Titel, die der Lückenfüller nie bei ROIC anfragt, weil im Jahresabschluss kein EBIT steht (vor allem Banken und
    Versicherer, P96). Umsatz, Gewinn und Währung liegen vor; für die Spalte „Heute“ reicht das."""
    a = data.get('annual') or {}
    f = a.get('fields') or {}
    return bool(a.get('end') and a.get('currency') and R._zahl(f.get('revenue')) and f['revenue'] > 0 and R._zahl(f.get('net_income')) and not R._zahl(f.get('ebit')))


AUSWAHL = {'felder': bedarf, 'heute': ohne_ebit}


def feldwerte(zeile):
    out = {}
    for name, (schluessel, _) in FELDER.items():
        out[name] = next((zeile[k] for k in schluessel if R._zahl(zeile.get(k))), None)
    if out['aktien'] is not None and out['aktien'] <= 0:
        out['aktien'] = None
    return out


def quartale(block, zeilen):
    """Geprüfte Quartale des Blocks mit den zusätzlichen Feldern; doppelter Stichtag wird verworfen, nicht ausgewählt."""
    je = {}
    for z in zeilen:
        d = R._datum(z.get('period_end_date') or z.get('date')) if isinstance(z, dict) else None
        if d and str(z.get('period_type', '')).lower() in ('quarterly', 'quarter') and z.get('currency') == block['currency']:
            je.setdefault(d.isoformat(), []).append(z)
    return [{**q, **feldwerte(je[q['quarter_end']][0])} for q in block['quartale'] if len(je.get(q['quarter_end'], [])) == 1]


def vergleich(qs, ist):
    """Relative Abweichung ROIC gegen Yahoo je Feld für Quartale mit Stichtag ±7 Tage; Aktien gegen Gewinn ÷ EPS (|EPS| ≥ 0,20)."""
    out = {k: [] for k in FELDER}
    for q in qs:
        d = R._datum(q['quarter_end'])
        t = [y for y in ist or [] if R._datum(y.get('quarter_end')) and abs((R._datum(y['quarter_end']) - d).days) <= R.TAGE_TOLERANZ]
        if len(t) != 1:
            continue
        for name, (_, yahoo) in FELDER.items():
            if yahoo:
                ref = t[0].get(yahoo)
            else:
                g, e = t[0].get('net_income_common'), t[0].get('eps_diluted')
                ref = g / e if R._zahl(g) and R._zahl(e) and abs(e) >= 0.2 and g / e > 0 else None
            if R._zahl(ref) and ref != 0 and q[name] is not None:
                out[name].append(round(q[name] / ref - 1, 5))
    return out


def auswerten(titel):
    ok = {s: t for s, t in titel.items() if t.get('quartale')}
    z = {'titel': len(titel), 'mit_quartalen': len(ok), 'gruende': {}}
    for t in titel.values():
        if t.get('grund'):
            z['gruende'][t['grund']] = z['gruende'].get(t['grund'], 0) + 1
    for name in FELDER:
        alle = [v for t in ok.values() for v in t['abweichung'][name]]
        z[name] = {'im_juengsten_quartal': sum(t['quartale'][0][name] is not None for t in ok.values()),
                   'in_4_quartalen': sum(sum(q[name] is not None for q in t['quartale'][:4]) == 4 for t in ok.values()),
                   'verglichen': len(alle), 'median_abweichung': statistics.median(map(abs, alle)) if alle else None,
                   'bis_1_prozent': sum(abs(v) <= .01 for v in alle), 'bis_5_prozent': sum(abs(v) <= .05 for v in alle)}
    z['neueres_quartal_als_yahoo'] = sum(bool(t.get('neuer_als_yahoo')) for t in ok.values())
    return z


def messen(ordner, universum, aufloesen, abrufen, auswahl=bedarf):
    isins = {r.get('listing_symbol') or r.get('ticker'): r.get('isin') for r in universum.get('kandidaten') or []}
    titel, leer, abbruch = {}, 0, None
    for p in sorted(pathlib.Path(ordner).glob('*.json')):
        try:
            d = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        s = d.get('symbol') if isinstance(d, dict) else None
        if s not in isins or not auswahl(d):
            continue
        isin = isins[s]
        aufl = zeilen = None
        if isin:
            try:
                aufl = aufloesen(s)
                if aufl and aufl.get('isin') == isin:
                    zeilen = abrufen(aufl['symbol'])
            except Exception:  # noqa: BLE001 - ein Titel darf die Messung nicht beenden; er zählt als ohne Antwort
                pass
            leer = 0 if aufl or zeilen else leer + 1   # eine gefundene Notierung zählt als Antwort
        block, grund = R.block_bauen(s, isin, aufl, zeilen, d['annual']['currency'])
        if block:
            qs = quartale(block, zeilen)
            ist = (d.get('quartal_ist') or {}) if (d.get('quartal_ist') or {}).get('currency') == d['annual']['currency'] else {}
            yq = [R._datum(y.get('quarter_end')) for y in ist.get('quartale') or [] if R._datum(y.get('quarter_end'))]
            titel[s] = {**{k: block[k] for k in ('source_url', 'as_of', 'sha256', 'currency', 'inputIdentity', 'verworfen')},
                        'quartale': qs, 'abweichung': vergleich(qs, ist.get('quartale')),
                        'neuer_als_yahoo': bool(qs and yq and (R._datum(qs[0]['quarter_end']) - max(yq)).days > 45)}
            if not qs:
                titel[s]['grund'] = 'ROIC: Stichtage doppelt'
        else:
            titel[s] = {'grund': grund.split(' (')[0] if 'keine verwendbare' in grund else grund if 'statt' not in grund else 'ROIC: ISIN abweichend'}
        if leer >= MAX_FEHLER_IN_FOLGE:
            abbruch = f'{leer} Titel hintereinander ohne Antwort (zuletzt {s})'
            break
    return {'method': METHODE, 'zeit': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'abbruch': abbruch,
            'zaehlung': auswerten(titel), 'titel': titel}


def main():
    ordner, universum, ziel = sys.argv[1:4]
    art = sys.argv[4] if len(sys.argv) > 4 else 'felder'
    doc = messen(ordner, json.loads(pathlib.Path(universum).read_text(encoding='utf-8')), R.roic_aufloesen, R.roic_abrufen, AUSWAHL[art])
    doc['art'] = art
    pathlib.Path(ziel).write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(json.dumps({'abbruch': doc['abbruch'], 'zaehlung': doc['zaehlung']}, ensure_ascii=False, indent=1))
    if doc['abbruch']:
        sys.exit(1)


if __name__ == '__main__':
    main()
