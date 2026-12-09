import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sec_8k as S

JETZT = dt.datetime(2026, 12, 9, tzinfo=dt.timezone.utc)


def sub(rows, tickers=('ACN',)):
    cols = ('form', 'filingDate', 'accessionNumber', 'items', 'primaryDocument')
    return {'tickers': list(tickers), 'filings': {'recent': {c: [r[i] for r in rows] for i, c in enumerate(cols)}}}


ROWS = [
    ('8-K', '2026-12-08', '0001467373-26-000050', '5.02,9.01', 'acn8k.htm'),
    ('8-K', '2026-09-20', '0001467373-26-000040', '2.02,9.01', 'q.htm'),
    ('8-K/A', '2026-03-01', '0001467373-26-000010', '2.01', 'deal.htm'),
    ('4', '2026-11-01', '0001467373-26-000045', '', 'f4.xml'),
    ('8-K', '2024-11-01', '0001467373-24-000099', '4.02', 'alt.htm'),
]


class Auswertung(unittest.TestCase):
    def test_items_und_link(self):
        e = S.auswerten(sub(ROWS), '1467373', 'ACN', JETZT)
        self.assertEqual([(m['datum'], m['items']) for m in e['meldungen']], [('2026-12-08', ['5.02']), ('2026-03-01', ['2.01'])])
        self.assertEqual(e['meldungen'][0]['url'], 'https://www.sec.gov/Archives/edgar/data/1467373/000146737326000050/acn8k.htm')
        self.assertEqual(e['erfasstAb'], '2024-12-09', 'Liste reicht weiter zurück als 730 Tage')

    def test_erfasst_ab_bei_kurzer_liste(self):
        e = S.auswerten(sub(ROWS[:3]), '1', 'ACN', JETZT)
        self.assertEqual(e['erfasstAb'], '2026-03-01')

    def test_identitaet(self):
        e = S.auswerten(sub(ROWS, tickers=('XYZ',)), '1', 'ACN', JETZT)
        self.assertTrue(e['verworfen'])
        self.assertIn('Identität', e['offen'])

    def test_ausland(self):
        e = S.auswerten(sub([('6-K', '2026-11-01', '0000000001-26-000001', '', 'x.htm'), ('20-F', '2026-03-01', '0000000001-26-000002', '', 'y.htm')]),
                        '1', 'ACN', JETZT)
        self.assertIn('Ausländischer', e['offen'])

    def test_unvollstaendig(self):
        s = sub(ROWS)
        s['filings']['recent']['items'] = s['filings']['recent']['items'][:-1]
        self.assertIn('unvollständig', S.auswerten(s, '1', 'ACN', JETZT)['offen'])

    def test_lauf_und_messung(self):
        uni = [{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373', 'isin': 'IE00B4BNMY34', 'currency': 'USD'},
               {'listing_symbol': 'NYSE:FAIL', 'ticker': 'FAIL', 'cik': '2'}, {'listing_symbol': 'NYSE:NONE', 'ticker': 'NONE', 'cik': '3'},
               {'listing_symbol': 'XETRA:SAP', 'ticker': 'SAP'}]

        def abruf(cik):
            if cik == 2:
                raise OSError('x')
            return None if cik == 3 else sub(ROWS)
        out = S.berechne(uni, abruf, JETZT)
        self.assertEqual(out['scoreContribution'], 0)
        self.assertEqual(out['lauf'], {'abgerufen': 2, 'fehler': 1, 'verworfen': 0, 'ausland': 0, 'ohne_meldungsliste': 1})
        self.assertEqual(out['messung']['meldungen_je_item']['5.02'], 1)
        self.assertEqual(out['messung']['titel_je_item']['2.01'], 1)
        self.assertEqual(out['titel']['NYSE:FAIL']['offen'], 'SEC-Abruf fehlgeschlagen')
        self.assertNotIn('XETRA:SAP', out['titel'])
        self.assertEqual(out['titel']['NYSE:ACN']['identity']['cik'], 1467373)

    def test_ohne_user_agent(self):
        import os
        alt = os.environ.pop('SEC_USER_AGENT', None)
        try:
            with self.assertRaises(SystemExit):
                S.main('egal')
        finally:
            if alt is not None:
                os.environ['SEC_USER_AGENT'] = alt


if __name__ == '__main__':
    unittest.main()
