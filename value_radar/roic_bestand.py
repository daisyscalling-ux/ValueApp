"""Gelieferte ROIC-Jahre behalten (roic_jahr_bestand_v1, seit 01.01.2027, P125, Entscheidung des Nutzers).

ROIC liefert je Titel nur ein festes Fenster von Geschaeftsjahren. Zum Jahreswechsel (01.01.2027, 00:00 UTC) fiel das Jahr 2021
weg, obwohl das Geschaeftsjahr 2026 noch nicht vorlag: Zyklusreihe und KGV-Band rechneten ploetzlich mit 4 statt 5 Jahren.
Dieses Modul haelt jedes gelieferte Jahr fest und ergaenzt das fehlende aelteste Jahr fuer die Rechnung.

Regeln:
- Bestand daten/roic_bestand.json je Notierung mit inputIdentity (Notierung, ISIN, Waehrung); es wird nie ein Jahr geloescht.
- Ein von ROIC geliefertes Jahr gilt immer vor dem Bestand. Der Bestand ersetzt nie eigene Daten.
- Ergaenzt wird nur unmittelbar vor dem aeltesten gelieferten Jahr, lueckenlos und hoechstens bis MAX_JAHRE. Kommt das neue
  Geschaeftsjahr, faellt das Jahr von selbst wieder aus der Rechnung; die Methode (hoechstens 5 Jahre) bleibt gleich.
- Mindestens MIN_LIVE gelieferte Jahre: Ein Ausfall der Quelle wird nicht mit altem Bestand ueberdeckt.
- Gleiche Notierung, ISIN, Waehrung und Berichtswaehrung; zuletzt geliefert vor hoechstens MAX_TAGE Tagen. Sonst bleibt es offen.
- Gekennzeichnet: cyclicality.history.bestand_jahre / bestand_methode bzw. "bestand" an der KGV-Zeile.
"""
import datetime as dt
import json
from pathlib import Path

import valuation
from listing_reference import korrigierte_isin

METHODE = 'roic_jahr_bestand_v1'
MAX_JAHRE = 5      # wie ZM_JAHRE (valuation.ts) und peObservations (phase-data.ts)
MIN_LIVE = 3
MAX_TAGE = 550     # wie das Hoechstalter eines Jahresabschlusses in der App
DATEI = Path(__file__).resolve().parent / 'daten' / 'roic_bestand.json'
QUELLE = {'zyklus': 'ROIC v3 fundamental/income-statement (Jahreszeilen)', 'multiples': 'ROIC v3 fundamental/multiples (Jahreszeilen)'}
KGV_FELDER = ('period_type', 'period_end_date', 'fiscal_year', 'currency', 'average_price_earnings_ratio', 'pe_ratio')


def _liste(block):
    d = block.get('data') if isinstance(block, dict) else block
    return [z for z in d if isinstance(z, dict)] if isinstance(d, list) else []


def _jahr(z, feld):
    j = z.get(feld)
    return j if isinstance(j, int) and not isinstance(j, bool) and 1990 <= j <= 2100 else None


def _berichtswaehrung(eingang):
    for z in _liste((eingang.get('_roic_raw') or {}).get('income')):
        if isinstance(z.get('currency'), str):
            return z['currency']
    return None


def _live(eingang):
    """Gelieferte Jahre: {'zyklus': {jahr: (zeile, waehrung)}, 'multiples': {...}}."""
    wb = _berichtswaehrung(eingang)
    reihe = ((eingang.get('_cyclicality') or {}).get('history') or {}).get('rows') or []
    zyklus = {_jahr(z, 'year'): (dict(z), wb) for z in reihe if isinstance(z, dict) and _jahr(z, 'year')}
    kgv = {}
    for z in _liste((eingang.get('_roic_raw') or {}).get('multiples')):
        j = _jahr(z, 'fiscal_year')
        if j and j not in kgv and str(z.get('period_type') or 'annual') == 'annual':
            kgv[j] = ({k: z[k] for k in KGV_FELDER if z.get(k) is not None}, z.get('currency'))
    return {'zyklus': zyklus, 'multiples': kgv}


def fehlende(live, bestand, heute):
    """Bestandsjahre unmittelbar vor dem aeltesten gelieferten Jahr, neuestes zuerst: [(jahr, eintrag)]."""
    if len(live) < MIN_LIVE:
        return []
    waehrung = live[max(live)][1]
    out, j = [], min(live) - 1
    while len(live) + len(out) < MAX_JAHRE:
        e = bestand.get(str(j))
        if not e or not waehrung or e.get('waehrung') != waehrung:
            break
        alter = (dt.date.fromisoformat(heute) - dt.date.fromisoformat(e['zuletzt'])).days
        if not 0 <= alter <= MAX_TAGE:
            break
        out.append((j, e))
        j -= 1
    return out


def _merken(titel, live, heute):
    for art, jahre in live.items():
        ziel = titel.setdefault(art, {})
        for j, (zeile, waehrung) in jahre.items():
            ziel[str(j)] = {'zeile': zeile, 'waehrung': waehrung, 'zuletzt': heute}
        titel[art] = dict(sorted(ziel.items()))


def _zyklus_ergaenzen(eingang, neu):
    c = eingang['_cyclicality']
    zeilen = [dict(e['zeile']) for _, e in neu]
    margen = list(c.get('margins') or []) + [z['net_margin'] for z in zeilen if z.get('net_margin') is not None]
    d = valuation.zyklisch_aus_margen(margen)
    if not d.get('margen'):      # weniger als vier Jahre; nahe null (variationskoeffizient None) bleibt die Reihe erhalten
        return False
    eingang['_cyclicality'] = {
        **c, 'margins': margen, 'cv': d['variationskoeffizient'], 'cyclical': bool(d['zyklisch']), 'years': d['jahre'],
        'history': {**c['history'], 'rows': list(c['history']['rows']) + zeilen, 'bestand_methode': METHODE,
                    'bestand_jahre': sorted(j for j, _ in neu), 'bestand_zuletzt': min(e['zuletzt'] for _, e in neu)}}
    return True


def _kgv_wert(z):
    for k in ('average_price_earnings_ratio', 'pe_ratio'):
        if isinstance(z.get(k), (int, float)) and z[k]:
            return z[k]
    return None


def _kgv_median(zeilen):
    """Wie roic.bundle: Median der positiven Jahres-KGV ab vier Werten, sonst None."""
    w = sorted(x for x in map(_kgv_wert, zeilen) if x and x > 0)
    if len(w) < 4:
        return None
    m = len(w) // 2
    return w[m] if len(w) % 2 else (w[m - 1] + w[m]) / 2


def _kgv_ab_drei(zeilen):
    """Wie roic.pe_history: gerundete Werte zwischen 1 und 200, Median ab drei."""
    w = sorted(round(x, 1) for x in map(_kgv_wert, zeilen) if x and 1 <= x <= 200)
    if len(w) < 3:
        return None
    m = len(w) // 2
    return round(w[m] if len(w) % 2 else (w[m - 1] + w[m]) / 2, 1)


def _gleich(a, b):
    return isinstance(a, (int, float)) and isinstance(b, (int, float)) and abs(a - b) <= 1e-6 * max(1, abs(b))


def _kgv_ergaenzen(eingang, neu):
    roh = dict(eingang['_roic_raw'])
    live = _liste(roh['multiples'])
    # hist_pe_median nur neu bilden, wenn der heutige Wert nachweislich aus denselben ROIC-Zeilen stammt: Median ab vier Werten,
    # sonst das juengste Jahr (roic.bundle) oder der Median ab drei Werten (roic.pe_history), oder wenn er deshalb ganz fehlt.
    # Werte anderer Quellen bleiben unberuehrt.
    bisher, median = eingang.get('hist_pe_median'), _kgv_median(live + [e['zeile'] for _, e in neu])
    herkunft = [_kgv_median(live), _kgv_wert(max(live, key=lambda z: z.get('fiscal_year') or 0)), _kgv_ab_drei(live)]
    if median is not None and (bisher is None or any(_gleich(bisher, q) for q in herkunft)):
        eingang['hist_pe_median'] = median
    zeilen = live + [{**e['zeile'], 'bestand': METHODE, 'zuletzt': e['zuletzt']} for _, e in neu]
    roh['multiples'] = {**roh['multiples'], 'data': zeilen} if isinstance(roh['multiples'], dict) else zeilen
    eingang['_roic_raw'] = roh


def anwenden(rows, datei=DATEI, heute=None, ergaenzen=True):
    """Gelieferte Jahre festhalten und weggefallene in _ts_input ergaenzen. Rueckgabe: Zaehler.
    Die Datei wird zuerst geschrieben; scheitert das Lesen eines vorhandenen Bestands, wird er nicht ueberschrieben."""
    datei = Path(datei)
    heute = heute or dt.datetime.now(dt.timezone.utc).date().isoformat()
    doc = json.loads(datei.read_text(encoding='utf-8')) if datei.exists() else {'schema': 1, 'method': METHODE, 'quelle': QUELLE, 'titel': {}}
    if doc.get('schema') != 1 or doc.get('method') != METHODE or not isinstance(doc.get('titel'), dict):
        raise ValueError('unbekanntes Format des ROIC-Bestands')
    z = {'titel': 0, 'zyklus_ergaenzt': 0, 'kgv_ergaenzt': 0, 'identitaet_abweichend': 0, 'ohne_jahre': 0}
    offen = []
    for r in rows:
        sym, ein = r.get('listing_symbol'), r.get('_ts_input')
        if not isinstance(sym, str) or not isinstance(ein, dict):
            continue
        roh = ein.get('_roic_raw')
        if not isinstance(roh, dict) or roh.get('symbol') != sym:
            z['ohne_jahre'] += 1
            continue
        live = _live(ein)
        if not any(live.values()):
            z['ohne_jahre'] += 1
            continue
        ident = {k: r.get(k) for k in ('listing_symbol', 'isin', 'currency')}
        titel = doc['titel'].get(sym) or {'inputIdentity': ident}
        alt = titel['inputIdentity']
        korr = korrigierte_isin(alt.get('isin'), r)
        if korr is False or not ident['isin'] or alt.get('currency') != ident['currency']:
            z['identitaet_abweichend'] += 1
            continue
        if korr:
            titel['isinKorrekturen'] = titel.get('isinKorrekturen', []) + [{**korr, 'tag': heute}]
        titel['inputIdentity'] = ident
        fehlt = {art: fehlende(live[art], titel.get(art) or {}, heute) for art in live}
        _merken(titel, live, heute)
        doc['titel'][sym] = titel
        z['titel'] += 1
        offen.append((r, ein, fehlt))
    doc['titel'] = dict(sorted(doc['titel'].items()))
    doc['aktualisiert'] = heute
    datei.parent.mkdir(parents=True, exist_ok=True)
    tmp = datei.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + '\n', encoding='utf-8')
    tmp.replace(datei)
    if ergaenzen:
        for r, ein, fehlt in offen:
            if fehlt['zyklus'] and _zyklus_ergaenzen(ein, fehlt['zyklus']):
                # Die App liest die Reihe aus der Zeile (cf_universum.json), der Scanner aus _ts_input: beide gleich halten.
                r['cyclicality'] = ein['_cyclicality']
                z['zyklus_ergaenzt'] += 1
            if fehlt['multiples']:
                vorher = ein.get('hist_pe_median')
                _kgv_ergaenzen(ein, fehlt['multiples'])
                if r.get('hist_pe_median') == vorher or _gleich(r.get('hist_pe_median'), vorher):
                    r['hist_pe_median'] = ein['hist_pe_median']
                z['kgv_ergaenzt'] += 1
    return z
