"""ROIC-Quartals-GuV als gekennzeichnete Ergänzung für die eigene Schätzung (roic_quartal_guv_v1, seit 22.12.2026, P28,
Entscheidung des Nutzers „ROIC ergänzt Yahoo“).

Anlass: Die eigene Schätzung bildet Jahr 1 aus berichteten Quartalen und geschätztem Rest. Yahoo liefert seit Dezember 2026
keinen neuen Quartalsumsatz und nie eine verwässerte Aktienzahl je Quartal (22.12.: 0 von 1.082 Titeln). Messung über
roic-quartal-probe (Lauf 51059666336, 1.102 Titel): Umsatz im jüngsten Quartal bei 817 Titeln, 99 % der 4.174 Vergleichswerte
auf 1 % gleich mit Yahoo.

Erzeugt nur den Rohblock `quartal_guv` samt Gegenprobe. `quartal_ist` bleibt unverändert, ROIC überschreibt nie einen
Yahoo-Wert. Ob ein Wert eingesetzt wird, entscheidet die App beim Lesen nach eigener Prüfung.
Abruf nur, wenn ein neues Quartal zu erwarten ist und der letzte Versuch mehr als 7 Tage zurückliegt (2 Abrufe je Titel).
"""
import datetime as dt

import roic_quartale as R
import roic_quartalsfelder as F

METHODE = 'roic_quartal_guv_v1'
NAMEN = {'umsatz': 'revenue', 'ebit': 'ebit', 'gewinn': 'net_income', 'aktien': 'weighted_shares'}
WARTE_TAGE = 7             # Mindestabstand zweier Versuche
NEUES_QUARTAL_TAGE = 45    # so viel jünger muss ein anderswo gemeldetes Quartal sein, um als neu zu gelten
QUARTAL_ALT_TAGE = 120     # ab hier nach dem Stichtag sollte ein neueres Quartal berichtet sein
TOLERANZ = 0.02            # Gegenprobe: ein Quartal gilt bis zu dieser Abweichung als gleich
MIN_VERGLEICHE, MAX_AUSREISSER = 2, 1


def pruefung(quartale, ist):
    """Gegenprobe je Feld an überlappenden Yahoo-Quartalen: mindestens zwei Vergleiche, höchstens einer über 2 %.
    Ein einzelner Ausreißer ist meist ein anders zugeordneter Sonderposten (z. B. EBIT von ACN, HON, CMI in einem Quartal)."""
    roh = F.vergleich([{'quarter_end': q['quarter_end'], **{k: q[v] for k, v in NAMEN.items()}} for q in quartale], ist)
    return {NAMEN[k]: {'vergleiche': len(v), 'abweichend': sum(abs(x) > TOLERANZ for x in v),
                       'ok': len(v) >= MIN_VERGLEICHE and sum(abs(x) > TOLERANZ for x in v) <= MAX_AUSREISSER} for k, v in roh.items()}


def juengstes(block):
    """Jüngstes Quartal des Blocks mit Umsatz, EBIT und Gewinn, sonst None."""
    e = [R._datum(q.get('quarter_end')) for q in (block or {}).get('quartale') or [] if all(R._zahl(q.get(k)) for k in ('revenue', 'ebit', 'net_income'))]
    return max((x for x in e if x), default=None)


def bekannt(data):
    """Jüngstes anderswo gemeldetes Quartal: Gewinnmeldungen, Yahoo-Quartale, letztes Quartal des Konsenses."""
    e = [q.get('quarter_end') for q in (data.get('surprises') or {}).get('quarters') or [] if R._zahl(q.get('eps_actual'))]
    e += [q.get('quarter_end') for q in (data.get('quartal_ist') or {}).get('quartale') or []]
    e.append((data.get('quartal_konsens') or {}).get('last_quarter_end'))
    return max((x for x in map(R._datum, e) if x), default=None)


def faellig(data, alt, isin, jetzt):
    if not isinstance(alt, dict) or alt.get('method') != METHODE:
        return True
    i = alt.get('inputIdentity') or {}
    if i.get('listing_symbol') != data.get('symbol') or i.get('isin') != isin or i.get('currency') != data['annual']['currency']:
        return True
    v = R._datum(alt.get('letzter_versuch'))
    if v and (jetzt.date() - v).days <= WARTE_TAGE:
        return False
    j, b = juengstes(alt), bekannt(data)
    return j is None or (jetzt.date() - j).days > QUARTAL_ALT_TAGE or bool(b and (b - j).days > NEUES_QUARTAL_TAGE)


def einsetzen(data, alt, isin, aufloesen, abrufen, jetzt=None):
    """Setzt data['quartal_guv']. Ohne Fälligkeit oder bei Fehlern bleibt der gespeicherte Block (datiert) stehen."""
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    data.pop('quartal_guv', None)
    if isinstance(alt, dict) and alt.get('method') == METHODE and (alt.get('inputIdentity') or {}).get('listing_symbol') == data.get('symbol'):
        data['quartal_guv'] = alt
    if not F.bedarf(data) or not isin or not faellig(data, data.get('quartal_guv'), isin, jetzt):
        return data
    waehrung = data['annual']['currency']
    try:
        aufl = aufloesen(data['symbol'])
        zeilen = abrufen(aufl['symbol']) if aufl and aufl.get('symbol') and aufl.get('isin') == isin else None
    except Exception:  # noqa: BLE001 - Netzfehler: gespeicherter Stand bleibt, nächster Lauf versucht es erneut
        return data
    roh, grund = R.block_bauen(data['symbol'], isin, aufl, zeilen, waehrung, jetzt)
    versuch = jetzt.isoformat()
    qs = []
    for q in F.quartale(roh, zeilen) if roh else []:
        z = {'quarter_end': q['quarter_end'], 'period_label': q['period_label'], 'fiscal_year': q['fiscal_year'], **{v: q[k] for k, v in NAMEN.items()}}
        if z['revenue'] is not None and z['revenue'] <= 0:
            z['revenue'] = None
        if any(z[k] is not None for k in ('revenue', 'ebit', 'net_income')):
            qs.append(z)
    if roh and not qs:
        grund = 'ROIC: Quartalszeilen ohne Umsatz, EBIT und Gewinn (meist Halbjahresberichter)'
    if not qs:
        a = data.get('quartal_guv')
        gleich = a and a.get('usable') and (a.get('inputIdentity') or {}).get('isin') == isin and a.get('currency') == waehrung
        data['quartal_guv'] = {**a, 'letzter_versuch': versuch, 'letzter_grund': grund} if gleich else {
            'method': METHODE, 'usable': False, 'reason': grund, 'as_of': versuch, 'letzter_versuch': versuch, 'currency': waehrung, 'quartale': [],
            'inputIdentity': {'listing_symbol': data['symbol'], 'isin': isin, 'currency': waehrung}}
        return data
    ist = data.get('quartal_ist') or {}
    data['quartal_guv'] = {**{k: roh[k] for k in ('source', 'source_url', 'as_of', 'sha256', 'sha256_basis', 'currency', 'inputIdentity', 'verworfen')},
                           'method': METHODE, 'usable': True, 'reason': None, 'letzter_versuch': versuch, 'quartale': qs,
                           'pruefung': pruefung(qs, ist.get('quartale') if ist.get('currency') == waehrung else [])}
    return data
