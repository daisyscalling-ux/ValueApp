"""Geschäftsentwicklung über mehrere Jahre (geschaeft_trend_v1, seit 09.12.2026, Entscheidung des Nutzers).

Frage für den Halte-Check der App (nach Buffett): Hat sich das Geschäft dauerhaft verschlechtert? Je Titel des Universums
vier Jahreskennzahlen, je das letzte Jahr gegen den Median der drei Vorjahre:
- umsatz:  Umsatz zweimal in Folge gefallen und insgesamt um mindestens 10 % (UMSATZ_RUECKGANG).
- marge:   EBITDA-Marge mindestens 5 Prozentpunkte und 20 % unter dem Median (nur bei positivem Median).
- roa:     Gesamtkapitalrendite (Jahresüberschuss ÷ Bilanzsumme) mindestens 3 Pp und 30 % unter dem Median (positiver Median).
- schulden: Nettoschulden ÷ Bilanzsumme mindestens 15 Pp über dem Median (große Übernahme oder Finanzierung aus Schulden).

Regeln:
- Quellen: daten/roic_archiv (Umsatz, EBITDA; roic_annual_archive_v1) und daten/cf_financial_history.json (Rendite, Schulden;
  observed-financial-history-v1). Je Kennzahl genau eine Quellenreihe, keine Mischung (die längste lückenlose Reihe).
- Identität: Notierung gleich, ISIN gleich (oder geprüfte Korrektur, korrigierte_isin); sonst verworfen und gezählt.
- Mindestens vier aufeinanderfolgende Geschäftsjahre; Umsatz nur in einer Berichtswährung; letztes Geschäftsjahr höchstens
  MAX_ALTER_TAGE alt. Sonst bleibt die Kennzahl offen mit Grund.
- Finanzwerte (Playbook financial): EBITDA-Marge und Nettoschulden sind nicht aussagekräftig (by_design).
- Jedes Jahr trägt sein erstes Beobachtungsdatum (erstmals), damit die App „nach deinem Kauf berichtet“ zeigen kann.
- Zykliker werden nur gekennzeichnet; wie sie zählen, entscheidet die App (Halte-Check).
Nur Kontext: scoreContribution 0. Die App rechnet die Signale beim Lesen aus den Jahreswerten nach.
"""
import datetime as dt
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from listing_reference import korrigierte_isin  # noqa: E402

METHOD = 'geschaeft_trend_v1'
JAHRE = 4
MAX_ALTER_TAGE = 550
UMSATZ_RUECKGANG = -0.10
MARGE_PP, MARGE_REL = 0.05, -0.20
ROA_PP, ROA_REL = 0.03, -0.30
SCHULDEN_PP = 0.15
FH_METRIK = {'netIncomeEndingAssets': 'roa', 'netDebtAssets': 'schulden'}
QUELLE_ROIC = 'ROIC Jahreswerte (Archiv roic_annual_archive_v1)'
UTC = dt.timezone.utc


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _tag(s):
    return str(s or '')[:10]


def lueckenlos(jahre):
    """Letzte JAHRE Einträge [(geschaeftsjahr, ...)], nur wenn aufeinanderfolgend; sonst None."""
    if len(jahre) < JAHRE:
        return None
    t = jahre[-JAHRE:]
    return t if all(t[i + 1][0] - t[i][0] == 1 for i in range(JAHRE - 1)) else None


def _r(x):
    """Auf 9 Stellen gerundet, damit Grenzfälle (genau 20 %) nicht an der Gleitkommadarstellung scheitern."""
    return round(x, 9)


def signal(kennzahl, werte):
    """True/False aus vier Jahreswerten (ältestes zuerst); None, wenn die Regel nicht anwendbar ist."""
    if len(werte) != JAHRE or not all(_zahl(v) for v in werte):
        return None
    vor, letzt = werte[:-1], werte[-1]
    med = statistics.median(vor)
    if kennzahl == 'umsatz':
        if werte[1] <= 0:
            return None
        return bool(letzt < werte[2] < werte[1] and _r(letzt / werte[1] - 1) <= UMSATZ_RUECKGANG)
    if kennzahl == 'marge':
        return None if med <= 0 else bool(_r(letzt - med) <= -MARGE_PP and _r(letzt / med - 1) <= MARGE_REL)
    if kennzahl == 'roa':
        return None if med <= 0 else bool(_r(letzt - med) <= -ROA_PP and _r(letzt / med - 1) <= ROA_REL)
    if kennzahl == 'schulden':
        return bool(_r(letzt - med) >= SCHULDEN_PP)
    raise ValueError(kennzahl)


def _offen(grund):
    return {'signal': None, 'grund': grund, 'jahre': []}


def _bewerte(kennzahl, reihe, heute, quelle, url=None, waehrung=None):
    """reihe: [(geschaeftsjahr, ende, wert, erstmals)] aufsteigend."""
    t = lueckenlos(reihe)
    if not t:
        return _offen(f'weniger als {JAHRE} aufeinanderfolgende Geschäftsjahre')
    alter = (heute - dt.date.fromisoformat(t[-1][1])).days
    if alter > MAX_ALTER_TAGE:
        return {**_offen(f'letztes Geschäftsjahr {t[-1][1]} älter als {MAX_ALTER_TAGE} Tage'), 'jahre': []}
    werte = [x[2] for x in t]
    s = signal(kennzahl, werte)
    out = {'signal': s, 'grund': None if s is not None else 'Vorjahre ohne positiven Wert: Rückgang nicht bewertbar',
           'quelle': quelle, 'jahre': [{'ende': x[1], 'wert': round(x[2], 6) if kennzahl != 'umsatz' else x[2], 'erstmals': x[3]} for x in t]}
    if url:
        out['quelle_url'] = url
    if waehrung:
        out['waehrung'] = waehrung
    return out


def roic_reihen(archiv):
    """Umsatz und EBITDA-Marge aus einem Archiv-Dokument; Werte je Geschäftsjahr."""
    um, ma, wae = [], [], set()
    for ende, j in sorted((archiv.get('jahre') or {}).items()):
        w, fy = j.get('werte') or {}, j.get('fiscal_year')
        if not isinstance(fy, int) or not _zahl(w.get('ttm_net_sales')):
            continue
        wae.add(j.get('waehrung'))
        um.append((fy, _tag(ende), w['ttm_net_sales'], _tag(j.get('erstmals'))))
        if w['ttm_net_sales'] > 0 and _zahl(w.get('ttm_ebitda')):
            ma.append((fy, _tag(ende), w['ttm_ebitda'] / w['ttm_net_sales'], _tag(j.get('erstmals'))))
    return um, ma, wae


def fh_reihen(serien):
    """Je Kennzahl die längste lückenlose Quellenreihe aus der Finanzhistorie (keine Mischung der Quellen)."""
    best = {}
    for s in serien:
        k = FH_METRIK.get(s.get('metric'))
        if not k or s.get('frequency') != 'annual':
            continue
        r = []
        for ende, p in (s.get('periods') or {}).items():
            rv = p.get('revisions') or []
            if rv and _zahl(rv[-1].get('value')):
                r.append((int(ende[:4]), _tag(ende), rv[-1]['value'], _tag(p.get('firstObservedAt'))))
        r.sort()
        # gleiches Kalenderjahr doppelt (abweichender Stichtag): Reihe unbrauchbar
        if len({x[0] for x in r}) != len(r):
            continue
        url = None
        for p in (s.get('periods') or {}).values():
            for rv in p.get('revisions') or []:
                url = (rv.get('evidence') or {}).get('sourceUrl') or url
        src = ', '.join(sorted(set(((s.get('method') or {}).get('sources') or {}).values())))
        t = lueckenlos(r)
        rang = (len(t) if t else 0, r[-1][1] if r else '')
        if k not in best or rang > best[k][0]:
            best[k] = (rang, r, src, url)
    return {k: v[1:] for k, v in best.items()}


def berechne(universum, archive, fh_serien, heute, generated_at):
    titel, verworfen = {}, {'identitaet_roic': 0, 'identitaet_historie': 0}
    fh_je = {}
    for s in fh_serien:
        fh_je.setdefault((s.get('identity') or {}).get('listing_symbol'), []).append(s)
    for r in universum:
        ls = r.get('listing_symbol')
        if not ls:
            continue
        fin = r.get('playbook') == 'financial'
        cyc = r.get('cyclicality') if isinstance(r.get('cyclicality'), dict) else {}
        k = {}
        a = archive.get(ls)
        if a is None:
            k['umsatz'] = k['marge'] = _offen('keine Jahreswerte im ROIC-Archiv')
        elif korrigierte_isin((a.get('inputIdentity') or {}).get('isin'), r) is False:
            verworfen['identitaet_roic'] += 1
            k['umsatz'] = k['marge'] = _offen('Identität verworfen: ISIN im Archiv weicht ab')
        else:
            um, ma, wae = roic_reihen(a)
            t = lueckenlos(um)
            wt = {j.get('waehrung') for e, j in (a.get('jahre') or {}).items() if t and _tag(e) in {x[1] for x in t}}
            k['umsatz'] = _offen('Berichtswährung wechselt in den Jahren') if t and len(wt) != 1 else \
                _bewerte('umsatz', um, heute, QUELLE_ROIC, waehrung=next(iter(wt)) if t else None)
            k['marge'] = _offen('Finanzwert: EBITDA-Marge nicht aussagekräftig') if fin else _bewerte('marge', ma, heute, QUELLE_ROIC)
        ss = fh_je.get(ls) or []
        gut = [s for s in ss if korrigierte_isin((s.get('identity') or {}).get('isin'), r) is not False]
        if ss and not gut:
            verworfen['identitaet_historie'] += 1
        fh = fh_reihen(gut)
        for kk in ('roa', 'schulden'):
            if kk == 'schulden' and fin:
                k[kk] = _offen('Finanzwert: Nettoschulden zur Bilanz nicht aussagekräftig')
            elif kk not in fh:
                k[kk] = _offen('keine Jahreswerte in der Finanzhistorie' if ss else 'Titel nicht in der Finanzhistorie')
            else:
                reihe, src, url = fh[kk]
                k[kk] = _bewerte(kk, reihe, heute, src or 'Finanzhistorie', url=url)
        titel[ls] = {'identity': {'listing_symbol': ls, 'isin': r.get('isin'), 'currency': r.get('currency')},
                     'zyklisch': bool(cyc.get('cyclical')), 'finanzwert': fin, 'kennzahlen': k}
    zus = {'titel': len(titel)}
    for kk in ('umsatz', 'marge', 'roa', 'schulden'):
        xs = [t['kennzahlen'][kk]['signal'] for t in titel.values()]
        zus[kk] = {'signal': sum(1 for x in xs if x is True), 'ohne': sum(1 for x in xs if x is False), 'offen': sum(1 for x in xs if x is None)}
    return {'schema': 1, 'method': METHOD, 'generatedAt': generated_at, 'scoreContribution': 0,
            'schwellen': {'jahre': JAHRE, 'max_alter_tage': MAX_ALTER_TAGE, 'umsatz_rueckgang': UMSATZ_RUECKGANG,
                          'marge_pp': MARGE_PP, 'marge_rel': MARGE_REL, 'roa_pp': ROA_PP, 'roa_rel': ROA_REL, 'schulden_pp': SCHULDEN_PP},
            'zusammenfassung': zus, 'verworfen': verworfen, 'titel': titel,
            'grenzen': ['Jahreswerte, keine Quartale: ein Bruch zeigt sich erst mit dem nächsten Jahresabschluss.',
                        'Rückgänge können vorübergehend sein (Zyklus, Einmaleffekte, Abschreibungen); kein Verkaufssignal.',
                        'Strategie- und Managementwechsel erfasst dieses Modul nicht.']}


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main(daten):
    d = Path(daten)
    uni = json.loads((d / 'cf_universum.json').read_text())
    archive = {}
    for f in sorted((d / 'roic_archiv').glob('*.json')):
        try:
            a = json.loads(f.read_text())
        except ValueError:
            continue
        ls = (a.get('inputIdentity') or {}).get('listing_symbol')
        if a.get('method') == 'roic_annual_archive_v1' and ls:
            archive[ls] = a
    fh = json.loads((d / 'cf_financial_history.json').read_text())
    jetzt = dt.datetime.now(UTC)
    out = berechne(uni.get('kandidaten') or [], archive, list((fh.get('series') or {}).values()), jetzt.date(),
                   jetzt.isoformat(timespec='seconds'))
    out['eingaben'] = {'universum': {'stand': uni.get('stand'), 'sha256': _sha(d / 'cf_universum.json')},
                       'finanzhistorie': {'method': fh.get('method'), 'sha256': _sha(d / 'cf_financial_history.json')},
                       'roic_archiv': {'dateien': len(archive)}}
    (d / 'cf_geschaeft_trend.json').write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':')))
    print(json.dumps({'zusammenfassung': out['zusammenfassung'], 'verworfen': out['verworfen']}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'value_radar/daten')
