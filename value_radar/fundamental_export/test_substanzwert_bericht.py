"""Substanzwert aus dem Bericht (substanzwert_bericht_v1, P84): Fall Porsche SE und Negativfälle."""
import datetime as dt
import unittest

import substanzwert_bericht as S

HEUTE, ISIN = dt.date(2026, 12, 27), 'DE000PAH0038'
E = S.liste_laden()['eintraege'][0]


def datei(symbol='XETR:PAH3', waehrung='EUR', aktien=306250000, splits=()):
    return {'symbol': symbol, 'splits': list(splits), 'market': {'currency': waehrung, 'fields': {'implied_shares_out': aktien}}}


def lauf(d=None, isin=ISIN, heute=HEUTE, dazu=(), **eintrag):
    return S.einsetzen(d or datei(), isin, {'method': S.METHODE, 'eintraege': [{**E, **eintrag}, *dazu]}, heute).get('substanzwert_bericht')


class Substanzwert(unittest.TestCase):
    def test_porsche_se(self):
        b = lauf()
        self.assertEqual((b['status'], b['stichtag'], b['isin'], b['derivation']), ('geprueft', '2026-09-30', ISIN, S.METHODE))
        self.assertAlmostEqual(b['substanzwert'] / b['aktienzahl'], 40.62, 2)
        for k in ('source_url', 'sha256', 'seite', 'beleg', 'reviewed_on', 'review_expires'):
            self.assertTrue(b[k], k)

    def test_offen_mit_grund(self):
        for grund, kw in (('ISIN', {'isin': 'DE0007664039'}), ('ISIN', {'isin': None}), ('abgelaufen', {'heute': dt.date(2027, 4, 19)}),
                          ('abgelaufen', {'reviewed_on': '2026-12-28'}), ('abgelaufen', {'stichtag': '2026-12-28'}), ('unvollständig', {'sha256': 'kurz'}),
                          ('unvollständig', {'source_url': 'http://x'}), ('unvollständig', {'aktien_beleg': ''}), ('unvollständig', {'nettoschulden': None}),
                          ('unvollständig', {'substanzwert': 14e9}), ('200 Tage', {'heute': dt.date(2027, 4, 30), 'review_expires': '2027-12-31'}),
                          ('Währung', {'d': datei(waehrung='USD')}), ('Aktienzahl', {'d': datei(aktien=153125000)}), ('Aktienzahl', {'d': datei(aktien=None)}),
                          ('split', {'d': datei(splits=[{'date': '2026-11-01', 'ratio': 2}])})):
            b = lauf(**kw)
            self.assertEqual(b['status'], 'offen', kw)
            self.assertIn(grund, b['grund'])
            self.assertNotIn('substanzwert', b)

    def test_juengster_gueltiger_stichtag(self):
        neu = {**E, 'stichtag': '2026-12-20', 'substanzwert': 13e9, 'marktwert_beteiligungen': 18.103e9}
        self.assertEqual(lauf(dazu=(neu,))['substanzwert'], 13e9)
        self.assertEqual(lauf(dazu=({**neu, 'sha256': ''},))['substanzwert'], 12440e6)

    def test_andere_titel_unberuehrt_und_alte_marke_entfernt(self):
        d = {**datei(symbol='XETR:VOW3'), 'substanzwert_bericht': {'status': 'geprueft'}}
        self.assertIsNone(lauf(d))


if __name__ == '__main__':
    unittest.main()
