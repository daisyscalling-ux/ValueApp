"""Eigenkapital der Stammaktionäre bei Finanzwerten (stammkapital_v1, seit 28.12.2026, P82, Entscheidung des Nutzers).

Das Eigenkapital der Quellen enthält Vorzugsaktien und Nachranganleihen (AT1). Je Stammaktie gerechnet ist der Buchwert dann zu
hoch und das KBV zu niedrig; Banken wirken zu billig. Zwei Wege, gemessen mit stammkapital_messung.py (28.12.2026, 275 Titel):
  getrennt        Yahoo meldet 'Common Stock Equity' unter 'Stockholders Equity' (34 Titel; SEC bestätigt 18 von 19).
  nachrangkapital Yahoo meldet 'Other Equity Interest'. Der Posten heißt nicht eindeutig AT1; er zählt nur, wenn die Ausschüttung
                  (Net Income − Net Income Common Stockholders) 3–12 % seines Durchschnitts beträgt (28 Titel).
Hier nur Rohwerte desselben Stichtags als Block annual.stammkapital; die App prüft beim Lesen alles neu (fundamental-supplement.ts).
"""
import math

METHODE = 'stammkapital_v1'
GLEICH_EK = 0.005                      # Eigenkapital des Blocks gegen das des Abschlusses
MIN, MAX_GETRENNT, MAX_NACHRANG = 0.01, 0.5, 0.25
KUPON = (0.03, 0.12)
VORJAHR_TAGE = (330, 400)


def _zahl(x):
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def _tage(a, b):
    import datetime as dt
    return (dt.date.fromisoformat(b[:10]) - dt.date.fromisoformat(a[:10])).days


def art(b):
    """'getrennt', 'nachrangkapital' oder None. Gleiche Prüfung wie in der App."""
    ek, stamm, weitere, vor = (_zahl(b.get(k)) for k in ('eigenkapital', 'stammkapital', 'weitere', 'weitere_vorjahr'))
    n, ns = _zahl(b.get('gewinn')), _zahl(b.get('gewinn_stamm'))
    if ek is None or ek <= 0:
        return None
    if stamm is not None and stamm > 0 and MIN < 1 - stamm / ek <= MAX_GETRENNT:
        return 'getrennt'
    if weitere is None or not MIN < weitere / ek <= MAX_NACHRANG or n is None or ns is None:
        return None
    satz = (n - ns) / ((weitere + (vor if vor is not None and vor > 0 else weitere)) / 2)
    return 'nachrangkapital' if KUPON[0] <= satz <= KUPON[1] else None


def block(annual, frames, playbook, abruf, url=None):
    """Block oder None; nur Finanzmodell, exakt gleicher Stichtag und gleiches Eigenkapital wie der gespeicherte Abschluss."""
    if playbook != 'financial' or not annual or not annual.get('end'):
        return None
    bil, guv = frames.get('balance') or {}, frames.get('income') or {}
    tag = next((d for d in bil if d[:10] == annual['end']), None)
    if tag is None:
        return None
    z, g = bil[tag] or {}, guv.get(tag) or {}
    ek, alt = _zahl(z.get('Stockholders Equity')), _zahl((annual.get('fields') or {}).get('equity'))
    if ek is None or alt is None or alt <= 0 or abs(ek / alt - 1) > GLEICH_EK:
        return None
    vor = next((bil[d] or {} for d in bil if VORJAHR_TAGE[0] <= _tage(d, annual['end']) <= VORJAHR_TAGE[1]), {})
    b = {'method': METHODE, 'playbook': playbook, 'end': annual['end'], 'currency': annual.get('currency'), 'eigenkapital': ek,
         'stammkapital': _zahl(z.get('Common Stock Equity')), 'weitere': _zahl(z.get('Other Equity Interest')),
         'weitere_vorjahr': _zahl(vor.get('Other Equity Interest')), 'gewinn': _zahl(g.get('Net Income')),
         'gewinn_stamm': _zahl(g.get('Net Income Common Stockholders')), 'source': 'Yahoo annual statements', 'source_url': url,
         'retrieved_at': abruf}
    b['art'] = art(b)
    return b if b['art'] else None


def halten(data, old, playbook):
    """Fehlt die Zeile in einem Abruf, gilt der Block desselben Abschlusses weiter (ein Bilanzwert ändert sich nicht), mit
    ursprünglichem Abrufzeitpunkt. Außerhalb des Finanzmodells entfällt er."""
    a = data.get('annual')
    if not a:
        return data
    if playbook != 'financial':
        return {**data, 'annual': {k: v for k, v in a.items() if k != 'stammkapital'}} if 'stammkapital' in a else data
    if a.get('stammkapital'):
        return data
    o = ((old or {}).get('annual') or {}).get('stammkapital')
    alt = _zahl((a.get('fields') or {}).get('equity'))
    if not o or o.get('method') != METHODE or o.get('end') != a.get('end') or o.get('currency') != a.get('currency') or not alt \
            or abs(o['eigenkapital'] / alt - 1) > GLEICH_EK or art(o) != o.get('art'):
        return data
    return {**data, 'annual': {**a, 'stammkapital': o}}
