"""Marktdaten rund um einen Split (split_markt_v1, seit 30.12.2026, P102, Entscheidung des Nutzers).

Befund: Yahoo stellt Kurs, Aktienzahl und Analystenziel nicht gleichzeitig um. Hitachi Construction (3:1 am 29.12.2026) hatte am
Splittag Kurs 1.759, aber noch 206,8 Mio. statt 620,3 Mio. Aktien und das Ziel 5.970: Fair Value rund dreimal zu hoch. Beim
Hermès-ADR (5:1) blieb die Aktienzahl über zwei Tage alt; der Split fehlte zuerst in der Liste und verschwand danach wieder.

Regel: Der letzte Stand vor dem Split bleibt als Vergleich gespeichert, bis Kurs, Aktienzahl und Analystenziel umgestellt sind.
- Erkannt wird ein Split aus der Liste (Datum nach der Kurszeit des Vorstands, höchstens VORLAUF_TAGE voraus) oder daran, dass
  Yahoo den Kurs zur selben Kurszeit um einen Splitfaktor umrechnet.
- Nur Splitfaktoren: r oder 1/r ist ein Vielfaches von 0,5 zwischen FAKTOR_MIN und FAKTOR_MAX. Abspaltungen (2,39) bringen keine
  neuen Aktien und zählen nicht; Faktor 100 wäre ein Wechsel zwischen Pfund und Pence.
- Umgestellt ist ein Wert, wenn sein Verhältnis zum Vorstand näher am Faktor liegt als an 1 (logarithmisch).
- Sind alle umgestellt, trägt der Block `abgeschlossen` und sperrt nicht mehr. Er bleibt bis zur Frist als Gedächtnis, damit derselbe
  Split nicht noch einmal gegen einen schon umgestellten Vorstand geprüft wird.
- Nach FRIST_TAGE endet die Regel; die allgemeine Prüfung der Aktienzahl gilt weiter.
Die Pipeline ändert keinen Wert. Die App rechnet nach und lässt den Fair Value offen, solange die Werte gemischt sind.
"""
import datetime as dt
import math

METHODE = 'split_markt_v1'
FAKTOR_MIN, FAKTOR_MAX = 1.5, 50
VORLAUF_TAGE = 1
FRIST_TAGE = 30
SELBER_SPLIT_TAGE = 7
LISTE_TOLERANZ = 0.001
KURS_TOLERANZ = 0.005


def _pos(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0


def _tag(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except ValueError:
        return None


def splitfaktor(r, toleranz=LISTE_TOLERANZ):
    """Der glatte Splitfaktor zu r (neue Aktien je alte) oder None."""
    if not _pos(r):
        return None
    g = r if r >= 1 else 1 / r
    glatt = round(g * 2) / 2
    if not FAKTOR_MIN <= glatt <= FAKTOR_MAX or abs(g / glatt - 1) > toleranz:
        return None
    return glatt if r >= 1 else 1 / glatt


def _umgestellt(neu, alt, faktor):
    x = math.log(neu / alt)
    return abs(x - math.log(faktor)) < abs(x)


def _erkennen(data, old, heute):
    m, o = data['market'], old['market']
    k, kv = m['fields']['price'], o['fields']['price']
    if m.get('quote_at') and m.get('quote_at') == o.get('quote_at'):
        f = splitfaktor(kv / k, KURS_TOLERANZ)
        if f:
            return f, str(m['quote_at'])[:10], 'Kurs zur selben Kurszeit umgerechnet'
    stand, f, tag = _tag(o.get('quote_at')), 1.0, None
    for s in data.get('splits') or []:
        d, r = _tag((s or {}).get('date')), splitfaktor((s or {}).get('ratio'))
        if d and r and stand and stand < d <= heute + dt.timedelta(days=VORLAUF_TAGE) and (heute - d).days <= FRIST_TAGE:
            f, tag = f * r, d.isoformat()
    return (f, tag, 'Splitliste') if tag and f != 1 else None


def pruefen(data, old, heute):
    """Setzt data['split_markt'] mit dem Vorstand und den umgestellten Werten; ohne Split kein Block."""
    data = {k: v for k, v in data.items() if k != 'split_markt'}
    old, tag = old or {}, _tag(heute)
    m, o, alt = data.get('market') or {}, old.get('market') or {}, old.get('split_markt') or {}
    f = m.get('fields') or {}
    if data.get('symbol') != old.get('symbol') or not tag or not _pos(f.get('price')) or not _pos(f.get('shares_out')):
        return data
    if alt.get('method') != METHODE or alt.get('currency') != m.get('currency') or (tag - _tag(alt['seit'])).days > FRIST_TAGE:
        alt = {}
    if alt and not alt.get('abgeschlossen'):
        b = dict(alt)
    else:
        if alt:
            data['split_markt'] = alt
        of = o.get('fields') or {}
        if m.get('currency') != o.get('currency') or not _pos(of.get('price')) or not _pos(of.get('shares_out')):
            return data
        e = _erkennen(data, old, tag)
        if not e or (alt and abs((_tag(e[1]) - _tag(alt['split_datum'])).days) <= SELBER_SPLIT_TAGE):
            return data
        b = {'method': METHODE, 'faktor': e[0], 'split_datum': e[1], 'beleg': e[2], 'seit': tag.isoformat(), 'currency': m.get('currency'),
             'vorher': {'quote_at': o.get('quote_at'), 'price': of['price'], 'shares_out': of['shares_out'],
                        'target_mean': of['target_mean'] if _pos(of.get('target_mean')) else None}}
    v = b['vorher']
    ok = {'price': _umgestellt(f['price'], v['price'], 1 / b['faktor']), 'shares_out': _umgestellt(f['shares_out'], v['shares_out'], b['faktor'])}
    if _pos(f.get('target_mean')) and _pos(v.get('target_mean')):
        ok['target_mean'] = _umgestellt(f['target_mean'], v['target_mean'], 1 / b['faktor'])
    data['split_markt'] = b | {'umgestellt': ok} | ({'abgeschlossen': tag.isoformat()} if all(ok.values()) else {})
    return data
