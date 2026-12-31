"""Bestätigung eines gehaltenen Yahoo-Jahresabschlusses (yahoo_abschluss_bestaetigt_v1, seit 17.12.2026, P36).

Anlass: Seit Anfang Dezember 2026 liefert Yahoo im Timeseries-API die Zeilen „Total Revenue“ und „Diluted EPS“ nicht mehr,
die übrigen Zeilen aber schon (yfinance-Issues #3095 und #3083; die Korrektur #3086 ist bis 17.12. nicht veröffentlicht).
yahoo_annual() bildet ohne Umsatz keinen Block. preserve_annual() hält den vorigen Block; er verfiel nach 7 Tagen. Ab 15.12.
galt der Abschluss in der App deshalb bei rund 430 statt 1.234 Titeln, obwohl Yahoo kein neueres Geschäftsjahr zeigte.

Entscheidung des Nutzers (17.12.2026): Der gehaltene Block gilt weiter, wenn der heutige Abruf ihn bestätigt. Es entstehen
keine neuen Werte und kein Ersatz. annual_retrieved_at bleibt das Datum des Abrufs, aus dem die Werte stammen. Bestätigt wird
nur, wenn alles zutrifft:
- Diagnose dieses Abrufs: grund 'umsatz_fehlt'. Die Tabellen sind da, es fehlt nur die Umsatzzeile, also der Anbieterfehler.
- Der gehaltene Block stammt aus den Yahoo-Jahresabschlüssen (Quelle 'Yahoo annual statements') und ist ein Jahresabschluss.
- Die neueste Spalte der heutigen Erfolgsrechnung hat denselben Stichtag wie der Block. Kein neueres Geschäftsjahr laut Yahoo
  (lastFiscalYearEnd höchstens 35 Tage nach dem Stichtag, wie in yahoo_annual()).
- Gleiche Berichtswährung.
- Jahresüberschuss (Net Income) und operativer Cashflow (Operating Cash Flow) von heute stimmen mit dem Block auf
  TOLERANZ überein. Beide Werte müssen vorhanden und eigene Yahoo-Werte des Blocks sein (kein Eintrag in field_sources,
  also kein EDINET-Gewinn und kein Ersatzname).

Ergänzung 22.12.2026 (P47): Hat EDINET den Jahresgewinn ersetzt (gewinn_edinet_v1), wird der ersetzte Anbieterwert mit dem
heutigen verglichen. Vorher blieb der Block unbestätigt, und die App rechnete mit dem falschen Anbieterwert weiter (Mitsubishi
Heavy, JPX, Sompo). Fehlt der operative Cashflow im Block und im heutigen Abruf, zählt hier allein der Gewinn: Stichtag und
Gewinn sind durch EDINET belegt.

Ergänzung 26.12.2026 (P79, eigener Fehler): 61 Blöcke blieben unbestätigt, obwohl Yahoo denselben Abschluss zeigt.
- 21 Titel: Der Cashflow kam schon beim ersten Abruf unter dem zweiten Namen des Anbieters (CASHFLOW_ERSATZNAME, gemeldete
  Zeile, keine Ableitung). Die Prüfung wertete ihn als abgeleitet. Jetzt wird dieselbe Zeile von heute verglichen.
- 40 Titel: Gewinn oder Cashflow fehlt im Block und heute (39 Titel, dazu 1 Titel mit Gewinn aus EDINET ohne Vorwert). Jetzt
  müssen an seiner Stelle Eigenkapital UND Bilanzsumme übereinstimmen (ERSATZVERGLEICH). Fehlen beide Hauptwerte oder nennt
  nur eine Seite den Wert, bleibt der Block unbestätigt.

Grenzen: Eine Korrektur des Umsatzes oder des EPS bei unverändertem Gewinn und Cashflow wird nicht erkannt. Die Bestätigung
gilt wie ein Abruf 7 Tage (queue_policy.annual_supply_status, App fundamental-supplement.ts).
Verzerrung: Begünstigt werden nur Titel, deren gehaltener Block schon aus einem vollständigen Abruf stammt. Ein Titel, dessen
neues Geschäftsjahr Yahoo nach dem Ausfall erstmals zeigt, bleibt offen (Stichtag weicht ab). Er wird also nicht mit dem
Vorjahr schöngerechnet.
"""
import datetime as dt
import math

METHODE = 'yahoo_abschluss_bestaetigt_v1'
DIAGNOSE_METHODE = 'yahoo_abschluss_diagnose_v1'
QUELLE = 'Yahoo annual statements'
# 0,5 %: Yahoo liefert berichtete Jahreswerte unverändert. Probelauf 17.12.2026: alle 1.063 bestätigten Titel exakt gleich, 1 Titel
# außerhalb. Die Toleranz fängt nur Rundungen ab, keine Korrekturen.
TOLERANZ = 0.005
NEUERES_GJ_TAGE = 35
VERGLEICH = (('net_income', 'income', 'Net Income'), ('operating_cashflow', 'cashflow', 'Operating Cash Flow'))
# Seit 26.12.2026 (P79): zweiter Name derselben gemeldeten Zeile (yahoo_annual, reported_alternative_label) und die beiden
# Bilanzwerte, die einen auf beiden Seiten fehlenden Hauptwert vertreten.
CASHFLOW_ERSATZNAME = 'Cash Flowsfromusedin Operating Activities Direct'
CASHFLOW_ERSATZFELD = 'operating_cashflow_ersatzname'
ERSATZVERGLEICH = (('equity', 'balance', 'Stockholders Equity'), ('total_assets', 'balance', 'Total Assets'))
NAMEN = {'net_income': 'Jahresüberschuss', 'operating_cashflow': 'operativer Cashflow', 'equity': 'Eigenkapital', 'total_assets': 'Bilanzsumme'}
HINWEIS = ('Jahresabschluss {stichtag} aus dem Abruf vom {abruf}, am {datum} bestätigt: gleicher Stichtag, {felder} '
           'unverändert. Der Anbieter liefert die Umsatzzeile seit Anfang Dezember 2026 nicht mehr.')


def _zahl(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _datum(s):
    try:
        return dt.date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def vergleichswerte(frames, info):
    """Vergleichswerte der neuesten Spalte der heutigen Erfolgsrechnung (nur Messdaten, für die Bestätigung)."""
    inc = (frames or {}).get('income') or {}
    daten = sorted((d for d in inc if _datum(d)), reverse=True)
    if not daten:
        return None
    neu = daten[0]
    werte = {feld: _zahl(((frames.get(tab) or {}).get(neu) or {}).get(zeile)) for feld, tab, zeile in VERGLEICH + ERSATZVERGLEICH}
    werte[CASHFLOW_ERSATZFELD] = _zahl(((frames.get('cashflow') or {}).get(neu) or {}).get(CASHFLOW_ERSATZNAME))
    return {'stichtag': str(neu)[:10], 'waehrung': (info or {}).get('financialCurrency'), 'werte': werte}


def gleich(a, b, toleranz=TOLERANZ):
    if a is None or b is None or a == 0 or b == 0 or (a > 0) != (b > 0):
        return False
    return abs(a - b) <= toleranz * max(abs(a), abs(b))


def _edinet_vorwert(annual):
    """Vom EDINET-Gewinn ersetzter Anbieterwert (gewinn_edinet_v1), sonst None."""
    q = (annual.get('field_sources') or {}).get('net_income') or {}
    if q.get('derivation') != 'gewinn_edinet_v1' or q.get('end') != annual.get('end') or not q.get('docID'):
        return None
    return _zahl(q.get('ersetzter_wert'))


def _gewinn_bericht(annual):
    """Gewinn aus dem Geschäftsbericht, weil der Anbieter keinen nannte (eps_bericht.py, seit 31.12.2026, P115)."""
    q = (annual.get('field_sources') or {}).get('net_income') or {}
    return q.get('derivation') == 'eps_geschaeftsbericht_v1' and q.get('end') == annual.get('end') and 'ersetzter_wert' in q and q['ersetzter_wert'] is None


def _vergleichsplan(annual, anbieter_gewinn=False):
    """(Liste (feld, gehaltener Wert, Feld in den heutigen Werten), auf Blockseite fehlende Hauptwerte, Grund oder None).
    anbieter_gewinn: Der Anbieter nennt heute einen Gewinn; dann wird ein Gewinn aus dem Geschäftsbericht damit verglichen,
    sonst zählt er als fehlend (Ersatzvergleich über Eigenkapital und Bilanzsumme). So springt die Bestätigung nicht (Genmab)."""
    quellen, werte = annual.get('field_sources') or {}, annual.get('fields') or {}
    vorwert = _edinet_vorwert(annual)
    plan, fehlend = [], []
    for feld, _, _ in VERGLEICH:
        q, gehalten, heute = quellen.get(feld), _zahl(werte.get(feld)), feld
        if q is not None:
            if feld == 'net_income' and vorwert is not None:
                gehalten = vorwert
            elif feld == 'net_income' and q.get('derivation') == 'gewinn_edinet_v1' and q.get('end') == annual.get('end') and q.get('docID') \
                    and 'ersetzter_wert' in q and q['ersetzter_wert'] is None:
                gehalten = None  # Anbieter nannte keinen Gewinn
            elif feld == 'net_income' and _gewinn_bericht(annual):
                gehalten = gehalten if anbieter_gewinn else None
            elif feld == 'operating_cashflow' and q.get('derivation') == 'reported_alternative_label' and q.get('provider_field') == CASHFLOW_ERSATZNAME \
                    and q.get('end') == annual.get('end'):
                heute = CASHFLOW_ERSATZFELD
            else:
                return [], [], 'abgeleiteter_wert'
        if gehalten is None:
            fehlend.append(feld)
        else:
            plan.append((feld, gehalten, heute))
    if not plan:
        return [], fehlend, 'wert_fehlt'
    # P47: Mit EDINET-Beleg für den Gewinn genügt der Gewinn, wenn der Cashflow auf beiden Seiten fehlt.
    if fehlend and not (vorwert is not None and fehlend == ['operating_cashflow']):
        for feld, _, _ in ERSATZVERGLEICH:
            if feld in quellen:
                return [], fehlend, 'abgeleiteter_wert'
            if _zahl(werte.get(feld)) is None:
                return [], fehlend, 'wert_fehlt'
            plan.append((feld, _zahl(werte.get(feld)), feld))
    return plan, fehlend, None


def pruefen(data):
    """(Bestätigungseintrag oder None, Grund). Prüft nur, ändert nichts."""
    diag = data.get('yahoo_abschluss') or {}
    if diag.get('methode') != DIAGNOSE_METHODE or diag.get('grund') != 'umsatz_fehlt':
        return None, 'kein_umsatzausfall'
    a = data.get('annual') or {}
    if a.get('source') != QUELLE or a.get('period_type') != 'annual':
        return None, 'keine_yahoo_quelle'
    abruf, heute = data.get('annual_retrieved_at'), data.get('retrieved_at')
    if not abruf or not heute or abruf >= heute:
        return None, 'nicht_gehalten'
    v = diag.get('vergleich') or {}
    ende = _datum(a.get('end'))
    if not ende or v.get('stichtag') != str(ende):
        return None, 'stichtag_abweichend'
    letztes = _datum(data.get('latest_fiscal_end'))
    if letztes and letztes > ende + dt.timedelta(days=NEUERES_GJ_TAGE):
        return None, 'neueres_gj'
    if not v.get('waehrung') or v.get('waehrung') != a.get('currency'):
        return None, 'waehrung_abweichend'
    werte, verglichen = v.get('werte') or {}, {}
    plan, fehlend, grund = _vergleichsplan(a, _zahl(werte.get('net_income')) is not None)
    if grund:
        return None, grund
    if any(_zahl(werte.get(feld)) is not None for feld in fehlend):
        return None, 'wert_fehlt'  # nur eine Seite nennt den Wert
    for feld, gehalten, schluessel in plan:
        neu = _zahl(werte.get(schluessel))
        if neu is None:
            return None, 'wert_fehlt'
        if not gleich(gehalten, neu):
            return None, 'wert_abweichend'
        verglichen[feld] = {'gehalten': gehalten, 'heute': neu}
    felder = [NAMEN[f] for f in verglichen]
    return {'methode': METHODE, 'bestaetigt_am': heute, 'stichtag': str(ende), 'abgerufen_am': abruf,
            'waehrung': a.get('currency'), 'toleranz': TOLERANZ, 'verglichen': verglichen,
            'hinweis': HINWEIS.format(felder=' und '.join([', '.join(felder[:-1]), felder[-1]] if len(felder) > 1 else felder), stichtag=str(ende), abruf=abruf[:10], datum=heute[:10])}, 'bestaetigt'


def bestaetigen(data):
    """Setzt annual_bestaetigung (oder entfernt eine alte) und vermerkt das Ergebnis in der Diagnose."""
    data.pop('annual_bestaetigung', None)
    eintrag, grund = pruefen(data)
    if eintrag:
        data['annual_bestaetigung'] = eintrag
    if isinstance(data.get('yahoo_abschluss'), dict):
        data['yahoo_abschluss']['bestaetigung'] = grund
    return data


def gueltig(data, now=None):
    """Zeitpunkt der Bestätigung (datetime), wenn sie zum Block passt, sonst None. Für annual_supply_status."""
    b = data.get('annual_bestaetigung') or {}
    a = data.get('annual') or {}
    if b.get('methode') != METHODE or b.get('stichtag') != a.get('end') or a.get('source') != QUELLE:
        return None
    if b.get('abgerufen_am') != data.get('annual_retrieved_at'):
        return None
    plan, _, grund = _vergleichsplan(a, 'net_income' in (b.get('verglichen') or {}))
    if grund:
        return None
    for feld, gehalten, _ in plan:
        w = (b.get('verglichen') or {}).get(feld) or {}
        if gehalten != _zahl(w.get('gehalten')) or not gleich(_zahl(w.get('gehalten')), _zahl(w.get('heute'))):
            return None
    try:
        t = dt.datetime.fromisoformat(str(b.get('bestaetigt_am')).replace('Z', '+00:00'))
    except ValueError:
        return None
    if t.tzinfo is None:
        return None
    return t
