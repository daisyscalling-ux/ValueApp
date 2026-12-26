"""Buchwert je Aktie aus dem Geschäftsbericht (buchwert_geschaeftsbericht_v1, P79): Fall Investec und Negativfälle."""
import datetime as dt
import unittest

import buchwert_bericht as B

HEUTE, ISIN = dt.date(2026, 12, 27), 'GB00B17BBQ50'
E = B.liste_laden()['eintraege'][0]


def datei(ende='2026-03-31', waehrung='GBP', splits=(), symbol='LSE:INVP', **felder):
    return {'symbol': symbol, 'splits': list(splits), 'annual': {'end': ende, 'currency': waehrung, 'fields': {
        'net_income': 724507000.0, 'equity': 6071728000.0, 'weighted_shares': 873789333.0, **felder}}}


def lauf(d=None, isin=ISIN, heute=HEUTE, **eintrag):
    return B.einsetzen(d or datei(), isin, {'method': B.METHODE, 'eintraege': [{**E, **eintrag}]}, heute)['annual'].get('buchwert_bericht')


class Buchwert(unittest.TestCase):
    def test_investec(self):
        b = lauf()
        self.assertEqual((b['status'], b['buchwert_je_aktie'], b['derivation'], b['end']), ('geprueft', 6.366, B.METHODE, '2026-03-31'))
        self.assertAlmostEqual(b['eigenkapital_stammaktionaere'] / b['buchwert_je_aktie'] / 1e6, 839.4, 1)

    def test_offen_mit_grund(self):
        for grund, kw in (('ISIN', {'isin': 'GB00B17BBQ51'}), ('ISIN', {'isin': None}), ('abgelaufen', {'heute': dt.date(2027, 7, 1)}),
                          ('abgelaufen', {'reviewed_on': '2026-12-28'}), ('unvollständig', {'sha256': 'kurz'}), ('unvollständig', {'source_url': 'http://x'}),
                          ('unvollständig', {'buchwert_je_aktie': None}), ('dieses Geschäftsjahr', {'d': datei(ende='2027-03-31')}),
                          ('Währung', {'d': datei(waehrung='ZAR')}), ('Jahresgewinn', {'d': datei(net_income=6e8)}),
                          ('größer', {'d': datei(equity=5e9)}), ('Aktienzahl', {'buchwert_je_aktie': 9.69}), ('fehlt', {'d': datei(weighted_shares=None)}),
                          ('split', {'d': datei(splits=[{'date': '2026-06-01', 'ratio': 2}])})):
            b = lauf(**kw)
            self.assertEqual(b['status'], 'offen', kw); self.assertIn(grund, b['grund']); self.assertNotIn('buchwert_je_aktie', b)

    def test_andere_titel_unberuehrt_und_alte_marke_entfernt(self):
        d = datei(symbol='LSE:REL'); d['annual']['buchwert_bericht'] = {'status': 'geprueft'}
        self.assertIsNone(lauf(d))
        self.assertEqual(B.einsetzen({'symbol': 'LSE:INVP', 'annual': None}, ISIN), {'symbol': 'LSE:INVP', 'annual': None})


if __name__ == '__main__':
    unittest.main()
