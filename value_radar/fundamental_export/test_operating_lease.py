import unittest
from operating_lease import operating_lease, einordnung, wert, METHOD, schulden_kandidaten
import datetime as dt


def f(val, end='2025-12-31', form='10-K', filed='2026-02-20', accn='0001-26-1', **x):
 return {'val': val, 'end': end, 'form': form, 'filed': filed, 'accn': accn, **x}


def cf(cik='789570', **tags):
 return {'cik': cik, 'facts': {'us-gaap': {t: {'units': {'USD': v}} for t, v in tags.items()}}}


ANNUAL = {'end': '2025-12-31', 'currency': 'USD', 'fields': {'total_debt': 31.4e9}}


class Lease(unittest.TestCase):
 def test_enthalten_mit_herkunft(self):
  b = operating_lease(cf(OperatingLeaseLiability=[f(25e9)], LongTermDebt=[f(6.4e9)]), ANNUAL, '789570', 'a' * 64, '2026-11-23T00:00:00+00:00')
  self.assertEqual((b['method'], b['einordnung'], b['grund']), (METHOD, 'enthalten', None))
  self.assertEqual(b['operating_lease_liability']['wert'], 25e9)
  self.assertTrue(b['source_url'].endswith('CIK0000789570.json'))
  self.assertEqual((b['sha256'], b['end'], b['total_debt']), ('a' * 64, '2025-12-31', 31.4e9))

 def test_nicht_enthalten_und_offen_mit_grund(self):
  b = operating_lease(cf(OperatingLeaseLiability=[f(1e9)], LongTermDebt=[f(30e9)]), {**ANNUAL, 'fields': {'total_debt': 30e9}}, '789570', 'x', 't')
  self.assertEqual(b['einordnung'], 'nicht_enthalten')
  b = operating_lease(cf(LongTermDebt=[f(30e9)]), ANNUAL, '789570', 'x', 't')
  self.assertEqual(b['einordnung'], 'offen'); self.assertIn('Keine Operating', b['grund'])
  b = operating_lease(cf(OperatingLeaseLiability=[f(1e9)]), ANNUAL, '789570', 'x', 't')
  self.assertIn('Finanzschulden', b['grund'])
  b = operating_lease(cf(OperatingLeaseLiability=[f(1e9)], LongTermDebt=[f(3e9)]), {**ANNUAL, 'fields': {}}, '789570', 'x', 't')
  self.assertIn('Total Debt', b['grund'])

 def test_falsche_identitaet_waehrung_stichtag(self):
  self.assertIsNone(operating_lease(cf(cik='1', OperatingLeaseLiability=[f(1e9)]), ANNUAL, '789570', 'x', 't'), 'andere CIK')
  self.assertIsNone(operating_lease(cf(OperatingLeaseLiability=[f(1e9)]), {**ANNUAL, 'currency': 'EUR'}, '789570', 'x', 't'))
  self.assertIsNone(operating_lease(cf(OperatingLeaseLiability=[f(1e9)]), None, '789570', 'x', 't'))
  e = dt.date(2025, 12, 31)
  self.assertIsNone(wert(cf(OperatingLeaseLiability=[f(1e9, end='2024-12-31')])['facts']['us-gaap'], 'OperatingLeaseLiability', e), 'Vorjahr')
  self.assertIsNone(wert(cf(OperatingLeaseLiability=[f(1e9, form='10-Q')])['facts']['us-gaap'], 'OperatingLeaseLiability', e), 'nur 10-K')
  self.assertEqual(wert(cf(OperatingLeaseLiability=[f(1e9, filed='2026-01-01'), f(2e9, filed='2026-03-01', form='10-K/A')])['facts']['us-gaap'], 'OperatingLeaseLiability', e)['wert'], 2e9)

 def test_teile_und_kurzfristige_schulden(self):
  b = operating_lease(cf(OperatingLeaseLiabilityCurrent=[f(1e9)], OperatingLeaseLiabilityNoncurrent=[f(4e9)], LongTermDebtNoncurrent=[f(5e9)], CommercialPaper=[f(1e9)]),
                      {**ANNUAL, 'fields': {'total_debt': 11e9}}, '789570', 'x', 't')
  self.assertEqual((b['operating_lease_liability']['wert'], b['finanzschulden_sec']['wert'], b['einordnung']), (5e9, 6e9, 'enthalten'))
  self.assertEqual(einordnung(None, {'wert': 1}, {'wert': 1}), 'offen')


class Erklaert(unittest.TestCase):
 """Seit 28.11.2026: Die Einordnung muss die Gesamtschulden erklären (Rest höchstens halbes Leasing)."""
 def test_invesco_bleibt_offen(self):
  b = operating_lease(cf(OperatingLeaseLiability=[f(0.4067e9)], LongTermDebt=[f(1.8251e9)]), {**ANNUAL, 'fields': {'total_debt': 9.7845e9}}, '789570', 'x', 't')
  self.assertEqual(b['einordnung'], 'offen'); self.assertIn('nicht erklärt', b['grund'])

 def test_grenze_halbes_leasing(self):
  self.assertEqual(einordnung(10.5, {'wert': 8}, {'wert': 2}), 'enthalten', 'Rest 0,5 = 1/4 Leasing')
  self.assertEqual(einordnung(11.0, {'wert': 8}, {'wert': 2}), 'enthalten', 'Rest 1,0 = genau halbes Leasing')
  self.assertEqual(einordnung(11.01, {'wert': 8}, {'wert': 2}), 'offen', 'Rest knapp über halbem Leasing')
  self.assertEqual(einordnung(8.9, {'wert': 8}, {'wert': 2}), 'nicht_enthalten', 'Rest 0,9 ohne Leasing')
  self.assertEqual(einordnung(9.0, {'wert': 8}, {'wert': 2}), 'nicht_enthalten', 'gleich weit: näher an ohne Leasing bleibt Regel')


class Diagnose(unittest.TestCase):
 """Seit 01.12.2026: Schulden-Tags zum Stichtag werden mitgeschrieben, ohne die Einordnung zu ändern."""
 def test_kandidaten_mit_mehrdeutigkeit(self):
  facts = cf(LongTermDebt=[f(23e6, accn='a'), f(15e9, accn='b', filed='2026-02-19'), f(9e9, end='2024-12-31')],
             LongTermDebtNoncurrent=[f(14e9)], OperatingLeaseLiability=[f(1e9)])['facts']['us-gaap']
  k = schulden_kandidaten(facts, dt.date(2025, 12, 31))
  self.assertEqual(k['LongTermDebt'], {'wert': 23e6, 'ende': '2025-12-31', 'werte_10k': 2, 'min': 23e6, 'max': 15e9})
  self.assertEqual(k['LongTermDebtNoncurrent']['werte_10k'], 1)
  self.assertNotIn('OperatingLeaseLiability', k, 'Leasing ist kein Schulden-Kandidat')

 def test_nur_10k_und_stichtag(self):
  facts = cf(DebtCurrent=[f(1e9, form='10-Q'), f(2e9, end='2025-06-30')], SeniorNotes=[f(3e9, start='2025-01-01')])['facts']['us-gaap']
  self.assertEqual(schulden_kandidaten(facts, dt.date(2025, 12, 31)), {})

 def test_einordnung_unveraendert(self):
  b = operating_lease(cf(OperatingLeaseLiability=[f(0.4067e9)], LongTermDebt=[f(1.8251e9)], SeniorNotes=[f(7e9)]),
                      {**ANNUAL, 'fields': {'total_debt': 9.7845e9}}, '789570', 'x', 't')
  self.assertEqual((b['einordnung'], b['finanzschulden_sec']['tag']), ('offen', 'LongTermDebt'))
  self.assertEqual(b['schulden_kandidaten']['SeniorNotes']['wert'], 7e9)


if __name__ == '__main__':
 unittest.main()
