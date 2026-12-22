"""Einheitenfehler der Jahres-Aktienzahl (aktien_einheit_v1, seit 22.12.2026, P46).

Befund 22.12.2026 über 1.662 Abschlüsse mit Aktienzahl: Bei zwei Titeln liegt sie um eine Zehnerpotenz daneben. McDonald's 716,4
(SEC-Wert in Millionen), Syensqo 1.028.643.990 statt 102.864.399 (Yahoo). Folge bei Syensqo: eps_plausibel_v1 verwarf das
richtige EPS von −0,60, weil sie Gewinn ÷ falsche Aktienzahl als Maßstab nahm.

Regel: Die Aktienzahl wird nur berichtigt, wenn zwei unabhängige Belege dieselbe Zehnerpotenz (10^±1 bis 10^±6) nennen:
1. die heutige Aktienzahl (Yahoo shares_out) auf ± AKTIEN_TOLERANZ (wie DECADE_TOLERANCE in valuation-data.ts), und
2. Jahresgewinn ÷ verwässertes EPS desselben Abschlusses auf ± EPS_TOLERANZ.
Der zweite Beleg schützt vor ADRs mit Verhältnis 10:1 oder 100:1 (PetroChina PCCYF: EPS passt zur gemeldeten Zahl, keine
Änderung). Fehlt ein Beleg, bleibt alles wie geliefert. Der gelieferte Wert bleibt in annual.aktien_einheit sichtbar.
Ein von eps_plausibel_v1 verworfenes EPS desselben Abschlusses dient als Beleg und wird zurückgesetzt; die Prüfung läuft danach
erneut. Andere Gründe für ein offenes EPS (Split, Abspaltung) bleiben unberührt.
Verzerrung: Die Regel ändert nur die Einheit, nie den Gewinn. Sie kann ein EPS zurückbringen, auch ein negatives (Syensqo).
"""
import math

METHODE = 'aktien_einheit_v1'
AKTIEN_TOLERANZ = 0.15
EPS_TOLERANZ = 0.05
MAX_POTENZ = 6


def _zahl(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def potenz(wert, vergleich, toleranz):
    """Zehnerpotenz k ≠ 0 mit wert ≈ vergleich × 10^k, sonst None."""
    if not (_zahl(wert) and _zahl(vergleich)) or wert <= 0 or vergleich <= 0:
        return None
    k = round(math.log10(wert / vergleich))
    return k if k and abs(k) <= MAX_POTENZ and abs(wert / vergleich / 10 ** k - 1) <= toleranz else None


def berichtigen(data):
    a = data.get('annual')
    f = a.get('fields') if isinstance(a, dict) else None
    if not isinstance(f, dict):
        return data
    w, ni, eps = f.get('weighted_shares'), f.get('net_income'), f.get('eps_trailing')
    p = a.get('eps_pruefung') or {}
    zurueck = eps is None and p.get('method') == 'eps_plausibel_v1' and p.get('status') == 'offen' and p.get('end') == a.get('end') and _zahl(p.get('verworfener_wert'))
    beleg = p['verworfener_wert'] if zurueck else eps
    if not (_zahl(ni) and _zahl(beleg)) or beleg == 0 or ni / beleg <= 0:
        return data
    heute = ((data.get('market') or {}).get('fields') or {}).get('shares_out')
    k = potenz(w, heute, AKTIEN_TOLERANZ)
    if k is None or k != potenz(w, ni / beleg, EPS_TOLERANZ):
        return data
    neu = w * 10 ** -k if k < 0 else w / 10 ** k
    hinweis = (f'Aktienzahl des Abschlusses {a.get("end")} berichtigt: geliefert {w:,.10g}, Einheitenfehler um Faktor 10^{k}, gilt {neu:,.0f}; '
               f'belegt durch heutige Aktienzahl ({heute:,.0f}) und Gewinn ÷ EPS ({ni / beleg:,.0f})')
    f['weighted_shares'] = neu
    a['aktien_einheit'] = {'method': METHODE, 'end': a.get('end'), 'geliefert': w, 'potenz': k, 'aktien_heute': heute, 'gewinn_durch_eps': ni / beleg, 'hinweis': hinweis}
    if zurueck:
        f['eps_trailing'] = beleg
        a['missing_fields'] = [x for x in a.get('missing_fields') or [] if x != 'eps_trailing']
        data['issues'] = [x for x in data.get('issues') or [] if x != p.get('grund')]
        a.pop('eps_pruefung')
    if hinweis not in data.setdefault('issues', []):
        data['issues'].append(hinweis)
    return data
