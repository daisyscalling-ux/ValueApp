"""Plausibilitätsprüfung des Jahres-EPS (eps_plausibel_v1, seit 06.12.2026, Entscheidung des Nutzers „Prüfregel + Zweitquelle“).

Befund 06.12.2026: Von 1.663 Jahresabschlüssen mit EPS weichen 13 um mehr als Faktor 2 von Jahresgewinn ÷ verwässerter
Aktienzahl ab. Echte Fehler darunter: Airbnb (Yahoo 1,03 statt rund 4,03 $), Yamaha Motor (160,58 statt 16,58 ¥), Takeda
(+119,64 ¥ bei Jahresverlust). Andere sind erklärbar und vom 10-K belegt (Vorzugsdividenden bei HPE und Invesco,
Minderheitsanteile bei Live Nation und TKO).
Regel:
- Liegt EPS ÷ (Gewinn ÷ Aktien) zwischen FAKTOR_MIN und FAKTOR_MAX, gilt das EPS.
- Sonst gilt es nur, wenn eine unabhängige amtliche oder freigegebene Quelle denselben Wert (±TOLERANZ) für dasselbe
  Geschäftsjahr nennt: SEC-10-K (Abschluss aus SEC companyfacts oder Abgleich der SEC-Jahre je Aktie), EDINET (Japan) oder
  die freigegebene ROIC-Zeile (roic_eps_freigabe.json).
- Ohne Bestätigung bleibt das EPS offen (KGV-Modelle entfallen), der verworfene Wert und der Grund bleiben sichtbar.
- Fehlen Gewinn oder Aktienzahl, ist keine Prüfung möglich; das EPS bleibt und trägt status „nicht_pruefbar“.
Verzerrung: Die Regel kann richtige Werte bei zwei Aktiengattungen (Porsche SE: Aktienzahl nur einer Gattung) oder nach
Fusionen offen lassen. Sie lässt aber keinen Titel besser aussehen, weil sie nur Werte entfernt, nie einsetzt.
"""
import math

METHODE = 'eps_plausibel_v1'
FAKTOR_MIN, FAKTOR_MAX = 0.5, 2.0
TOLERANZ = 0.01


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _gleich(a, b):
    return _zahl(a) and _zahl(b) and abs(a - b) <= max(abs(a), abs(b), 1e-9) * TOLERANZ


def faktor(eps, gewinn, aktien):
    if not (_zahl(eps) and _zahl(gewinn) and _zahl(aktien)) or aktien <= 0 or gewinn == 0:
        return None
    return eps / (gewinn / aktien)


def _sec(data, a, eps):
    """SEC bestätigt: Abschluss selbst aus SEC companyfacts (EPS dort Pflichtfeld), oder SEC-Wert desselben Stichtags aus dem
    Abgleich der Jahre je Aktie (je_jahr), oder vollständiger Abgleich aller Yahoo-Jahre mit höchstens TOLERANZ Abweichung."""
    q = (a.get('field_sources') or {}).get('eps_trailing') or {}
    if 'SEC' in str(a.get('source')) and not q:
        return 'SEC 10-K (Jahresabschluss aus SEC companyfacts)'
    ps = data.get('per_share') or {}
    sb = ps.get('sec') or {}
    if sb.get('method') != 'sec_annual_per_share_v1':
        return None
    ab = sb.get('abgleich') or {}
    je = ab.get('je_jahr') or {}
    if a.get('end') in je:
        return 'SEC 10-K (Abgleich je Geschäftsjahr)' if _gleich(je[a['end']], eps) else None
    yahoo = [j for j in ps.get('jahre') or [] if j.get('herkunft') == 'yahoo' and _zahl((j.get('fields') or {}).get('eps_diluted'))]
    gleich = [j for j in yahoo if j.get('end') == a.get('end') and _gleich(j['fields']['eps_diluted'], eps)]
    if gleich and _zahl(ab.get('max_abweichung')) and ab['max_abweichung'] <= TOLERANZ and ab.get('jahre') == len(yahoo):
        return 'SEC 10-K (alle Geschäftsjahre abgeglichen)'
    return None


def _edinet(data, a, eps, edinet):
    q = (a.get('field_sources') or {}).get('eps_trailing') or {}
    if q.get('derivation') == 'eps_edinet_v1':
        return 'EDINET (EPS aus dem amtlichen Bericht)'
    s = data.get('symbol') or ''
    if not s.startswith('TSE:') or not edinet:
        return None
    import eps_zweitquelle as Z
    w, _ = Z.edinet_eps(edinet, s, a.get('end'), data.get('splits'))   # ohne Gewinnabgleich: geprüft wird nur das EPS
    return 'EDINET (gleiches Geschäftsjahr)' if _gleich(w, eps) else None


def _roic(data, a, eps, freigabe):
    t = ((freigabe or {}).get('titel') or {}).get(data.get('symbol') or '')
    if isinstance(t, dict) and t.get('end') == a.get('end') and _gleich(t.get('roic'), eps):
        import eps_zweitquelle as Z
        ok, _ = Z.freigegeben(data.get('symbol'), freigabe)
        return 'ROIC (freigegebene Zeile, gleiches Geschäftsjahr)' if ok else None
    return None


def pruefen(data, edinet=None, freigabe=None):
    """Prüft das Jahres-EPS und vermerkt das Ergebnis in annual.eps_pruefung; unbestätigte Ausreißer werden entfernt."""
    a = data.get('annual')
    if not isinstance(a, dict) or not isinstance(a.get('fields'), dict):
        return data
    f = a['fields']
    eps = f.get('eps_trailing')
    if not _zahl(eps):
        return data
    r = faktor(eps, f.get('net_income'), f.get('weighted_shares'))
    basis = {'method': METHODE, 'end': a.get('end'), 'faktor': None if r is None else round(r, 4), 'grenzen': [FAKTOR_MIN, FAKTOR_MAX]}
    if r is None:
        a['eps_pruefung'] = {**basis, 'status': 'nicht_pruefbar', 'grund': 'Jahresgewinn oder Aktienzahl fehlt'}
        return data
    if FAKTOR_MIN <= r <= FAKTOR_MAX:
        a['eps_pruefung'] = {**basis, 'status': 'plausibel'}
        return data
    durch = _sec(data, a, eps) or _edinet(data, a, eps, edinet) or _roic(data, a, eps, freigabe)
    if durch:
        a['eps_pruefung'] = {**basis, 'status': 'bestaetigt', 'bestaetigt_durch': durch,
                             'hinweis': f'EPS weicht um Faktor {r:.2f} von Gewinn ÷ Aktien ab, von {durch} bestätigt (z. B. Vorzugsdividenden, Minderheitsanteile, mehrere Aktiengattungen)'}
        return data
    grund = f'EPS offen: {eps:g} weicht um Faktor {r:.2f} von Gewinn ÷ Aktien ({f["net_income"] / f["weighted_shares"]:.4g}) ab; keine Zweitquelle (SEC, EDINET, freigegebene ROIC-Zeile) bestätigt den Wert'
    a['eps_pruefung'] = {**basis, 'status': 'offen', 'verworfener_wert': eps, 'quelle_des_werts': ((a.get('field_sources') or {}).get('eps_trailing') or {}).get('derivation') or a.get('source'), 'grund': grund}
    f['eps_trailing'] = None
    if isinstance(a.get('missing_fields'), list) and 'eps_trailing' not in a['missing_fields']:
        a['missing_fields'].append('eps_trailing')
    if grund not in data.setdefault('issues', []):
        data['issues'].append(grund)
    return data
