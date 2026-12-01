"""Operating-Leasing je US-Abschluss für die Bewertung (us_operating_lease_v1, seit 23.11.2026, Entscheidung des Nutzers).

Unter US-GAAP mindert die Miete aus Operating-Leasing bereits den operativen Cashflow und das EBITDA. „Total Debt“ (Yahoo)
enthält die Leasingverbindlichkeit aber bei vielen Firmen zusätzlich (Messung 23.11.2026: 195 von 416 US-Titeln, 77 nicht,
144 nicht prüfbar). Dann zählt die Miete in DCF, EPV und EV/EBITDA doppelt. Dieses Modul liest aus denselben SEC-companyfacts,
die der Export ohnehin abruft, für den Bilanzstichtag des Jahresabschlusses (±5 Tage, nur 10-K):
- OperatingLeaseLiability (sonst Summe aus ...Current und ...Noncurrent),
- Finanzschulden ohne Leasing (LongTermDebt bzw. DebtLongtermAndShorttermCombinedAmount bzw. Teile, dazu
  ShortTermBorrowings und CommercialPaper),
und ordnet ein: enthalten, wenn „Total Debt“ näher an Finanzschulden + Leasing liegt als an den Finanzschulden allein und der
Rest höchstens das halbe Leasing beträgt (seit 28.11.2026, ERKLAER_ANTEIL); sonst offen.
Die App (fundamental-supplement.ts) prüft beim Lesen erneut und nimmt das Leasing nur bei „enthalten“ aus den Nettoschulden
der Bewertung; der Risikoscore behält es. Herkunft: Quell-URL, Prüfsumme der SEC-Antwort, Accession, Stichtag.
"""
import datetime as dt
import math

METHOD = 'us_operating_lease_v2'
# v2 seit 01.12.2026 (Entscheidung des Nutzers nach Messung): Finanzschulden zuerst aus den Bilanzposten inklusive
# Finanzierungsleasing (DEBT_FL_TOTAL bzw. DEBT_FL_TEILE), sonst wie v1. Ordnen beide Abgrenzungen verschieden ein, bleibt
# die Einordnung offen (WIDERSPRUCH). Messung am Lauf vom 01.12.2026 (507 Blöcke): offen 263 -> 217, 59 neu eingeordnet
# (41 enthalten, 18 nicht enthalten), 13 bisher eingeordnete werden offen, keiner wechselt die Richtung.
STICHTAG_TOLERANZ = 5
LEASE_TOTAL = 'OperatingLeaseLiability'
LEASE_TEILE = ('OperatingLeaseLiabilityCurrent', 'OperatingLeaseLiabilityNoncurrent')
DEBT_TOTAL = ('LongTermDebt', 'DebtLongtermAndShorttermCombinedAmount')
DEBT_TEILE = ('LongTermDebtNoncurrent', 'LongTermDebtCurrent')
DEBT_KURZ = ('ShortTermBorrowings', 'CommercialPaper')
DEBT_FL_TOTAL = ('DebtAndCapitalLeaseObligations', 'LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities')
DEBT_FL_LANG = 'LongTermDebtAndCapitalLeaseObligations'
DEBT_FL_KURZ = 'LongTermDebtAndCapitalLeaseObligationsCurrent'
WIDERSPRUCH = 'Finanzschulden mit und ohne Finanzierungsleasing führen zu verschiedenen Einordnungen'


def _zahl(v):
 return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def wert(facts, tag, ende):
 treffer = []
 for f in ((facts or {}).get(tag) or {}).get('units', {}).get('USD', []):
  try:
   if f.get('form') not in ('10-K', '10-K/A') or not _zahl(f.get('val')) or 'start' in f:
    continue
   if abs((dt.date.fromisoformat(f['end']) - ende).days) > STICHTAG_TOLERANZ:
    continue
   treffer.append((f.get('filed', ''), f))
  except (KeyError, TypeError, ValueError):
   continue
 if not treffer:
  return None
 f = max(treffer, key=lambda x: x[0])[1]
 return {'wert': float(f['val']), 'tag': tag, 'ende': f['end'], 'accession': f.get('accn')}


def summe(facts, tags, ende):
 teile = [t for t in (wert(facts, x, ende) for x in tags) if t]
 if not teile:
  return None
 return {'wert': sum(t['wert'] for t in teile), 'tag': '+'.join(t['tag'] for t in teile), 'ende': teile[0]['ende'], 'accession': teile[0]['accession']}


def _mit_kurz(lang, facts, ende):
 kurz = summe(facts, DEBT_KURZ, ende)
 return {**lang, 'wert': lang['wert'] + (kurz['wert'] if kurz else 0.0), 'tag': lang['tag'] + ('+' + kurz['tag'] if kurz else '')}


def finanzschulden(facts, ende):
 """Finanzschulden ohne Finanzierungsleasing (v1-Abgrenzung)."""
 lang = next((w for w in (wert(facts, t, ende) for t in DEBT_TOTAL) if w), None) or summe(facts, DEBT_TEILE, ende)
 return _mit_kurz(lang, facts, ende) if lang else None


def finanzschulden_mit_finanzleasing(facts, ende):
 """Bilanzposten inklusive Finanzierungsleasing (seit v2): Gesamtposten zuerst, sonst langfristiger Teil plus kurzfristiger."""
 lang = next((w for w in (wert(facts, t, ende) for t in DEBT_FL_TOTAL) if w), None)
 if not lang:
  teil = wert(facts, DEBT_FL_LANG, ende)
  lang = summe(facts, (DEBT_FL_LANG, DEBT_FL_KURZ), ende) if teil else None
 return _mit_kurz(lang, facts, ende) if lang else None


# Diagnose seit 01.12.2026 (ohne Wirkung auf die Einordnung): Bei 53 Nicht-Finanzwerten erklären Finanzschulden und Leasing
# die Gesamtschulden nicht, oft weil der gewählte Tag nur einen Bruchteil trägt (Marriott LongTermDebt 0,02 Mrd bei 17,1 Mrd
# Total Debt, Ball 0,002 Mrd bei 7,0 Mrd, Nucor 0,19 Mrd bei 7,1 Mrd); bei 87 weiteren fehlt jeder der Tags. Die Rohdaten
# (companyfacts) liegen nur im Lauf mit SEC_USER_AGENT vor. Deshalb hält der Block je Schulden-Tag den Wert zum Stichtag und die
# Zahl der verschiedenen 10-K-Werte zum selben Stichtag fest. Erst nach dieser Messung wird die Methode festgelegt.
DIAGNOSE_TAGS = ('LongTermDebt', 'LongTermDebtNoncurrent', 'LongTermDebtCurrent', 'DebtLongtermAndShorttermCombinedAmount',
                 'DebtCurrent', 'ShortTermBorrowings', 'CommercialPaper', 'LongTermDebtAndCapitalLeaseObligations',
                 'LongTermDebtAndCapitalLeaseObligationsCurrent', 'LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities',
                 'DebtAndCapitalLeaseObligations', 'FinanceLeaseLiability', 'FinanceLeaseLiabilityCurrent',
                 'FinanceLeaseLiabilityNoncurrent', 'SeniorNotes', 'SeniorLongTermNotes', 'UnsecuredDebt', 'SecuredDebt',
                 'NotesPayable', 'LongTermNotesPayable', 'OtherLongTermDebtNoncurrent', 'ConvertibleNotesPayable',
                 'LinesOfCreditCurrent', 'LongTermLineOfCredit', 'DebtInstrumentCarryingAmount', 'LongTermDebtFairValue')


def schulden_kandidaten(facts, ende):
 out = {}
 for tag in DIAGNOSE_TAGS:
  w = wert(facts, tag, ende)
  if not w:
   continue
  werte = {float(f['val']) for f in ((facts.get(tag) or {}).get('units', {}).get('USD', []))
           if f.get('form') in ('10-K', '10-K/A') and 'start' not in f and _zahl(f.get('val'))
           and _stichtag_passt(f.get('end'), ende)}
  out[tag] = {'wert': w['wert'], 'ende': w['ende'], 'werte_10k': len(werte), 'min': min(werte), 'max': max(werte)}
 return out


def _stichtag_passt(end, ende):
 try:
  return abs((dt.date.fromisoformat(end) - ende).days) <= STICHTAG_TOLERANZ
 except (TypeError, ValueError):
  return False


# Seit 28.11.2026 (Entscheidung des Nutzers nach Messung): Die gewählte Einordnung muss die Gesamtschulden auch erklären.
# Der ungeklärte Rest darf höchstens halb so groß sein wie das Leasing; sonst bleibt die Einordnung offen. Vorher genügte
# „näher an“: Invesco wurde „enthalten“ (Total Debt 9,78 Mrd, Finanzschulden 1,83, Leasing 0,41, Rest 7,55 Mrd $).
# Gemessen 28.11.2026: 53 von 228 „enthalten“ hatten einen Rest über dem halben Leasing (41 ohne Finanzmodell).
ERKLAER_ANTEIL = 0.5


def einordnung(total_debt, schulden, lease):
 if not _zahl(total_debt) or not schulden or not lease or lease['wert'] <= 0:
  return 'offen'
 mit = abs(total_debt - schulden['wert'] - lease['wert'])
 ohne = abs(total_debt - schulden['wert'])
 if min(mit, ohne) > ERKLAER_ANTEIL * lease['wert']:
  return 'offen'
 return 'enthalten' if mit < ohne else 'nicht_enthalten'


def operating_lease(companyfacts, annual, cik, sha256, retrieved_at):
 """Block für die Ergänzungsdatei oder None (kein US-Abschluss, keine Fakten). Immer mit Grund, wenn offen."""
 if not annual or annual.get('currency') != 'USD' or not annual.get('end'):
  return None
 facts = ((companyfacts or {}).get('facts') or {}).get('us-gaap') or {}
 if not facts or str((companyfacts or {}).get('cik', '')).lstrip('0') != str(cik).lstrip('0'):
  return None
 ende = dt.date.fromisoformat(str(annual['end'])[:10])
 lease = wert(facts, LEASE_TOTAL, ende) or summe(facts, LEASE_TEILE, ende)
 alt = finanzschulden(facts, ende)
 neu = finanzschulden_mit_finanzleasing(facts, ende)
 schulden = neu or alt
 td = (annual.get('fields') or {}).get('total_debt')
 e = einordnung(td, schulden, lease)
 grund = None
 vergleich = einordnung(td, alt, lease) if neu and alt else 'offen'
 if e != 'offen' and vergleich != 'offen' and vergleich != e:
  e, grund = 'offen', WIDERSPRUCH
 elif e == 'offen':
  grund = ('Keine Operating-Leasingverbindlichkeit im 10-K zum Stichtag' if not lease or lease['wert'] <= 0
           else 'Finanzschulden im 10-K zum Stichtag nicht gefunden' if not schulden else 'Total Debt fehlt im Jahresabschluss' if not _zahl(td)
           else 'Gesamtschulden durch Finanzschulden und Leasing nicht erklärt (Rest größer als das halbe Leasing)')
 return {'method': METHOD, 'end': annual['end'], 'currency': 'USD', 'total_debt': td if _zahl(td) else None,
         'operating_lease_liability': lease, 'finanzschulden_sec': schulden,
         'finanzschulden_ohne_finanzleasing': alt if neu else None, 'einordnung': e, 'grund': grund,
         'schulden_kandidaten': schulden_kandidaten(facts, ende),
         'source': 'SEC companyfacts / US-GAAP', 'source_url': f'https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json',
         'sha256': sha256, 'retrieved_at': retrieved_at}
