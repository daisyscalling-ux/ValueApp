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

    def test_ceo_wechsel_text(self):
        doc = ('<html><p>Item 1.01 Something. The Chief Executive Officer signed it.</p><p>Item 5.02 Departure of Directors or Certain '
               'Officers.</p><p>On December 5, 2026, Mr. John Doe notified the Board of his decision to retire as Chief Executive Officer '
               'effective March 1, 2027.</p><p>Item 9.01 Financial Statements and Exhibits.</p></html>')
        ceo, beleg = S.ceo_wechsel(doc)
        self.assertTrue(ceo)
        self.assertIn('retire as Chief Executive Officer', beleg)
        verguetung = ('<p>Item 5.02 Compensatory Arrangements.</p><p>The Compensation Committee approved a base salary increase for the '
                      'Chief Executive Officer.</p><p>Mr. Smith was elected to the Board as an independent director.</p>')
        self.assertEqual(S.ceo_wechsel(verguetung), (False, None), 'Vergütung und Aufsichtsrat ohne CEO-Wechsel')
        self.assertEqual(S.ceo_wechsel('<p>Item 9.01 Exhibits</p>'), (None, None), 'Abschnitt fehlt: offen')
        self.assertEqual(S.ceo_wechsel('<p>Item 5.02 x.</p><p>In a separate agreement the CEO received shares.</p>'), (False, None))
        self.assertTrue(S.ceo_wechsel('<p>ITEM 5.02.</p><p>The Board appointed Jane Roe as interim CEO.</p>')[0])

    def test_texte_cache(self):
        out = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        geladen = []

        def laden(url):
            geladen.append(url)
            return '<p>Item 5.02</p><p>Julie Sweet will step down as CEO.</p><p>Item 9.01</p>'
        cache = {}
        o1 = S.texte_ergaenzen(out, cache, laden, JETZT)
        m = o1['titel']['NYSE:ACN']['meldungen'][0]
        self.assertEqual((m['ceo'], m['beleg']), (True, 'Julie Sweet will step down as CEO.'))
        self.assertNotIn('ceo', o1['titel']['NYSE:ACN']['meldungen'][1], 'nur 5.02-Meldungen')
        self.assertEqual(o1['messung']['titel_mit_ceo_wechsel'], 1)
        self.assertEqual(o1['textMethode'], 'ceo_wechsel_text_v1')
        out2 = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        S.texte_ergaenzen(out2, cache, laden, JETZT)
        self.assertEqual(len(geladen), 1, 'jede Meldung nur einmal laden')

    def test_text_fehler_offen(self):
        out = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        def laden(url):
            raise OSError('x')
        cache = {}
        o = S.texte_ergaenzen(out, cache, laden, JETZT)
        self.assertIsNone(o['titel']['NYSE:ACN']['meldungen'][0]['ceo'])
        self.assertEqual(cache, {}, 'Fehler nicht gespeichert, nächster Lauf versucht erneut')
        with self.assertRaises(ValueError):
            S.holen_text('https://evil.example/x', 'ua')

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
