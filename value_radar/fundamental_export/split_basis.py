"""Aktienbasis nach Splits (split_basis_v1, seit 13.12.2026).

Befund 13.12.2026: Der Kurs ist split-bereinigt, das Jahres-EPS oft nicht. Der Abschluss liegt vor dem Split, und SEC-10-K
und Yahoo-Jahresabschlüsse rechnen dann noch auf der alten Aktienzahl. SanDisk (8:1 am 20.11.2026): EPS 73,76 $ bei Kurs
85,59 $, also KGV 1,2. Gemessen über 48 Dateien mit Split nach dem Stichtag: bei 4 belegt unbereinigt (SNDK, APH, DD, Keyence),
1 unklar (CVNA), die übrigen bereits bereinigt oder mit Faktor unter der Schwelle.

Regel:
- F = Produkt der Splitverhältnisse (neue Aktien je alte) mit Datum nach dem Stichtag des Abschlusses.
- Nur wesentliche Splits zählen: F ≥ WESENTLICH oder F ≤ 1/WESENTLICH. Kleine Faktoren (Gratisaktien 10 %, Spin-off-
  Anpassungen) bleiben unverändert, weil die Aktienzahl sie nicht sicher von Rückkäufen oder Ausgaben trennt.
- Beleg ist die Aktienzahl: q = heutige Aktienzahl (Yahoo shares_out) ÷ gewichtete Aktienzahl des Abschlusses.
  - q ≈ F und EPS ≈ Gewinn ÷ Aktienzahl: unbereinigt belegt. EPS ÷ F, Aktienzahl × F; gekennzeichnet mit Faktor,
    Splits und Beleg. „≈“ heißt |ln(x/ziel)| ≤ ln(TOLERANZ).
  - q ≈ F, aber EPS ≈ Gewinn ÷ (Aktienzahl × F): EPS schon bereinigt, nur die Aktienzahl × F (Yahoo-Reihen: DHL, Siemens
    Energy, Brookfield).
  - |ln q| ≤ ln(TOLERANZ): bereits bereinigt, nichts ändern (Status vermerkt).
  - sonst: Basis unklar. EPS bleibt offen (KGV-Modelle entfallen), Grund und verworfener Wert bleiben sichtbar.
- Reihe je Aktie (per_share.jahre): nur Yahoo- und Archivjahre (SEC- und EDINET-Jahre sind beim Export schon split-
  bereinigt) und nur der belegte Fall „unbereinigt“. Jahre ohne eigene Aktienzahl folgen dem Befund des nächsten späteren
  Jahres mit demselben Faktor, gekennzeichnet als „Beleg aus Nachbarjahr“. Unklare Jahre bleiben unverändert und werden
  nicht geöffnet: Über viele Jahre ändert sich die Aktienzahl auch durch Rückkäufe und Ausgaben, eine Abweichung ist dort
  kein Beleg für einen Fehler (Messung 13.12.2026: sonst 295 Jahre offen, darunter bereits bereinigte wie Novo 2022).
Verzerrung: Die Regel ändert nur Werte, deren Basis die Aktienzahl belegt. Unklare Fälle werden offen, nicht geschätzt.
Ein unbereinigtes EPS lässt einen Titel nach einem Split um den Faktor F zu billig aussehen (KGV 1,2 statt 9,3 bei SanDisk);
die Regel nimmt diesen Vorteil weg und gibt keinem Titel einen neuen.
"""
import math

METHODE = 'split_basis_v1'
WESENTLICH = 1.5
TOLERANZ = 1.25


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def faktor(splits, ende):
    """(F, Liste der Splits) nach dem Stichtag; F = 1.0 ohne Splits."""
    f, liste = 1.0, []
    for s in splits or []:
        if isinstance(s, dict) and str(s.get('date', '')) > str(ende)[:10] and _zahl(s.get('ratio')) and s['ratio'] > 0:
            f *= s['ratio']
            liste.append({'date': str(s['date'])[:10], 'ratio': s['ratio']})
    return f, liste


def wesentlich(f):
    return _zahl(f) and f > 0 and (f >= WESENTLICH or f <= 1 / WESENTLICH)


def _nahe(x, ziel):
    return _zahl(x) and x > 0 and _zahl(ziel) and ziel > 0 and abs(math.log(x / ziel)) <= math.log(TOLERANZ)


def befund(f, aktien_heute, aktien_abschluss, eps=None, gewinn=None):
    """Basis von Aktienzahl und EPS eines Abschlusses relativ zum heutigen Kurs.

    'bereinigt'   Aktienzahl passt zu heute (q ≈ 1): nichts ändern.
    'unbereinigt' Aktienzahl auf alter Basis (q ≈ F) und EPS passt zu Gewinn ÷ Aktienzahl: EPS ÷ F, Aktien × F.
    'nur_aktien'  Aktienzahl auf alter Basis, EPS aber schon bereinigt (EPS ≈ Gewinn ÷ (Aktien × F)): nur Aktien × F.
    'unklar'      sonst, auch wenn Gewinn oder Aktienzahl fehlen.
    """
    if not (_zahl(aktien_heute) and _zahl(aktien_abschluss)) or aktien_heute <= 0 or aktien_abschluss <= 0:
        return 'unklar'
    q = aktien_heute / aktien_abschluss
    if _nahe(q, 1.0):
        return 'bereinigt'
    if not _nahe(q, f) or not (_zahl(eps) and _zahl(gewinn)) or eps == 0 or gewinn == 0:
        return 'unklar'
    r = eps * aktien_abschluss / gewinn   # 1: EPS auf Basis der Aktienzahl; 1/F: EPS schon bereinigt
    if _nahe(r, 1.0):
        return 'unbereinigt'
    if _nahe(r * f, 1.0):
        return 'nur_aktien'
    return 'unklar'


def _aktien_heute(data):
    m = ((data.get('market') or {}).get('fields') or {})
    return m.get('shares_out') if _zahl(m.get('shares_out')) else None


def _jahresabschluss(data, heute):
    a = data.get('annual')
    if not isinstance(a, dict) or not isinstance(a.get('fields'), dict) or not a.get('end'):
        return
    alt = a.get('split_basis')
    if isinstance(alt, dict) and alt.get('method') == METHODE and alt.get('end') == a['end']:
        return   # schon geprüft (idempotent); ein neuer Abschluss trägt keinen Vermerk
    f, liste = faktor(data.get('splits'), a['end'])
    if not wesentlich(f):
        return
    fe = a['fields']
    ws = fe.get('weighted_shares')
    b = befund(f, heute, ws, fe.get('eps_trailing'), fe.get('net_income'))
    basis = {'method': METHODE, 'end': a['end'], 'faktor': round(f, 6), 'splits': liste,
             'aktien_heute': heute, 'aktien_abschluss': ws,
             'verhaeltnis': round(heute / ws, 4) if _zahl(heute) and _zahl(ws) and ws > 0 else None}
    if b == 'bereinigt':
        a['split_basis'] = {**basis, 'status': 'bereits_bereinigt'}
        return
    if b in ('unbereinigt', 'nur_aktien'):
        neu = {'weighted_shares': ws * f}
        if b == 'unbereinigt':
            neu['eps_trailing'] = fe['eps_trailing'] / f
        hinweis = (f"{'Gewinn je Aktie und Aktienzahl' if b == 'unbereinigt' else 'Aktienzahl'} um Split bereinigt "
                   f"(Faktor {f:g} nach dem Stichtag {a['end']}); belegt durch die Aktienzahl ({heute:.4g} heute zu "
                   f"{ws:.4g} im Abschluss) und Gewinn ÷ Aktienzahl")
        a['split_basis'] = {**basis, 'status': 'bereinigt' if b == 'unbereinigt' else 'nur_aktien_bereinigt',
                            'vorher': {k: fe.get(k) for k in neu}, 'hinweis': hinweis}
        fe.update(neu)
        q = a.setdefault('field_sources', {})
        for k in neu:
            q[k] = {**(q.get(k) or {}), 'split_bereinigung': METHODE, 'split_faktor': round(f, 6)}
        if hinweis not in data.setdefault('issues', []):
            data['issues'].append(hinweis)
        return
    eps = fe.get('eps_trailing')
    grund = (f"EPS offen: Split mit Faktor {f:g} nach dem Stichtag {a['end']}, Aktienbasis unklar "
             f"(Aktienzahl heute zu Abschluss {basis['verhaeltnis']}, erwartet 1 oder {f:g}, oder EPS passt nicht zu Gewinn ÷ Aktienzahl)")
    a['split_basis'] = {**basis, 'status': 'offen', 'verworfener_wert': eps, 'grund': grund}
    if _zahl(eps):
        fe['eps_trailing'] = None
        if isinstance(a.get('missing_fields'), list) and 'eps_trailing' not in a['missing_fields']:
            a['missing_fields'].append('eps_trailing')
    if grund not in data.setdefault('issues', []):
        data['issues'].append(grund)


def _reihe(data, heute):
    ps = data.get('per_share')
    jahre = [j for j in (ps or {}).get('jahre') or [] if isinstance(j, dict) and isinstance(j.get('fields'), dict) and j.get('end')
             and j.get('herkunft') in (None, 'yahoo', 'archiv')]
    if not jahre:
        return
    befunde = {}
    for j in jahre:
        f, _ = faktor(data.get('splits'), j['end'])
        alt = j.get('split_basis')
        if isinstance(alt, dict) and alt.get('method') == METHODE and alt.get('status') == 'bereinigt':
            befunde[j['end']] = 'unbereinigt' if 'eps_diluted' in (alt.get('vorher') or {}) else 'nur_aktien'   # schon bereinigt: Befund der Quelle bleibt Beleg für Nachbarjahre
        elif wesentlich(f) and _zahl(j['fields'].get('shares')):
            befunde[j['end']] = befund(f, heute, j['fields']['shares'], j['fields'].get('eps_diluted'), j['fields'].get('net_income'))
    mit_beleg = sorted(befunde)
    for j in jahre:
        alt = j.get('split_basis')
        if isinstance(alt, dict) and alt.get('method') == METHODE:
            continue
        f, liste = faktor(data.get('splits'), j['end'])
        if not wesentlich(f):
            continue
        fe = j['fields']
        if j['end'] in befunde:
            b, beleg = befunde[j['end']], 'eigene Aktienzahl'
        else:
            spaeter = [e for e in mit_beleg if e > j['end'] and faktor(data.get('splits'), e)[0] == f]
            b, beleg = (befunde[spaeter[0]], f'Beleg aus Nachbarjahr {spaeter[0]}') if spaeter else ('unklar', 'keine Aktienzahl in der Reihe')
        if b not in ('unbereinigt', 'nur_aktien'):
            continue
        felder = ('eps_diluted', 'shares') if b == 'unbereinigt' else ('shares',)
        vorher = {k: fe.get(k) for k in felder if _zahl(fe.get(k))}
        if not vorher:
            continue
        if 'eps_diluted' in vorher:
            fe['eps_diluted'] = vorher['eps_diluted'] / f
        if 'shares' in vorher:
            fe['shares'] = vorher['shares'] * f
        j['split_basis'] = {'method': METHODE, 'faktor': round(f, 6), 'splits': liste, 'beleg': beleg,
                            'status': 'bereinigt' if b == 'unbereinigt' else 'nur_aktien_bereinigt', 'vorher': vorher}


def jahresabschluss(data):
    """Jahres-EPS auf die Aktienbasis des heutigen Kurses, nur mit Beleg; vor der EPS-Prüfung aufrufen."""
    if isinstance(data, dict) and data.get('splits'):
        _jahresabschluss(data, _aktien_heute(data))
    return data


def reihe(data):
    """Reihe je Aktie auf die Aktienbasis des heutigen Kurses; nach dem Nachtragen gehaltener EPS-Werte aufrufen."""
    if isinstance(data, dict) and data.get('splits'):
        _reihe(data, _aktien_heute(data))
    return data
