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


def roh(frames, playbook, waehrung, abruf, url):
    """Rohwerte der zwei jüngsten Bilanzstichtage, unabhängig vom Jahresblock: Bei rund 800 Titeln außerhalb der USA fehlt Yahoo die
    Umsatzzeile, collect liefert dann keinen Abschluss und es gilt der behaltene (yahoo_abschluss_bestaetigt_v1)."""
    if playbook != 'financial':
        return []
    bil, guv, out = frames.get('balance') or {}, frames.get('income') or {}, []
    for tag in sorted(bil, reverse=True)[:2]:
        z, g = bil[tag] or {}, guv.get(tag) or {}
        vor = next((bil[d] or {} for d in bil if VORJAHR_TAGE[0] <= _tage(d, tag) <= VORJAHR_TAGE[1]), {})
        out.append({'method': METHODE, 'playbook': playbook, 'end': tag[:10], 'currency': waehrung, 'eigenkapital': _zahl(z.get('Stockholders Equity')),
                    'stammkapital': _zahl(z.get('Common Stock Equity')), 'weitere': _zahl(z.get('Other Equity Interest')),
                    'weitere_vorjahr': _zahl(vor.get('Other Equity Interest')), 'gewinn': _zahl(g.get('Net Income')),
                    'gewinn_stamm': _zahl(g.get('Net Income Common Stockholders')), 'source': 'Yahoo annual statements', 'source_url': url,
                    'retrieved_at': abruf})
    return out


def block(annual, rohe):
    """Block zum endgültigen Abschluss oder None: gleicher Stichtag, gleiche Währung, gleiches Eigenkapital."""
    alt = _zahl(((annual or {}).get('fields') or {}).get('equity'))
    for b in rohe or []:
        ek = b.get('eigenkapital')
        if alt and alt > 0 and ek and b.get('method') == METHODE and b['end'] == annual.get('end') and b.get('currency') == annual.get('currency') \
                and abs(ek / alt - 1) <= GLEICH_EK and art(b):
            return {**b, 'art': art(b)}
    return None


def einsetzen(data, old, playbook):
    """Nach preserve_annual, damit auch ein behaltener Abschluss den Block bekommt. Fehlt die Zeile in einem Abruf, gilt der Block
    desselben Abschlusses weiter (ein Bilanzwert ändert sich nicht), mit ursprünglichem Abrufzeitpunkt."""
    data = dict(data)
    rohe, a = data.pop('stammkapital_roh', None), data.get('annual')
    if not a:
        return data
    bisher = [x['stammkapital'] for x in (a, (old or {}).get('annual') or {}) if x.get('stammkapital')]
    b = (block(a, rohe) or block(a, bisher)) if playbook == 'financial' else None
    a = {k: v for k, v in a.items() if k != 'stammkapital'}
    data['annual'] = {**a, 'stammkapital': b} if b else a
    return data
