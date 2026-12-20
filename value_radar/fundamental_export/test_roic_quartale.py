import datetime as dt
import unittest

import roic_quartale as R

JETZT = dt.datetime(2026, 12, 20, 12, tzinfo=dt.timezone.utc)
Q = ['2026-10-31', '2026-07-31', '2026-04-30', '2026-01-31']
AUFL = {'symbol': 'NASDAQ:ADSK', 'isin': 'US0527691069', 'type': 'stock'}


def datei(luecken=(0,), bereinigt=True):
    return {'symbol': 'NASDAQ:ADSK',
            'surprises': {'usable': True, 'quarters': [{'quarter_end': q, 'eps_actual': 2.0 if bereinigt or i else None} for i, q in enumerate(Q)]},
            'quartal_ist': {'usable': True, 'currency': 'USD',
                            'quartale': [{'quarter_end': q, 'eps_diluted': None if i in luecken else 1.5, 'net_income_common': None} for i, q in enumerate(Q)]}}


def zeile(q, eps=1.5, **k):
    return {'symbol': 'NASDAQ:ADSK', 'period_end_date': q, 'period_type': 'quarterly', 'currency': 'USD', 'diluted_eps': eps, 'is_net_income': 300.0, **k}


class Fenster(unittest.TestCase):
    def test_genau_eine_luecke(self):
        self.assertEqual(R.fenster(datei()), (Q, [Q[0]]))
        self.assertTrue(R.benoetigt(datei()))

    def test_keine_oder_zwei_luecken_kein_bedarf(self):
        self.assertFalse(R.benoetigt(datei(luecken=())))
        self.assertFalse(R.benoetigt(datei(luecken=(0, 2))))

    def test_quartalsgewinn_schliesst_luecke(self):
        d = datei()
        d['quartal_ist']['quartale'][0]['net_income_common'] = 300.0
        self.assertFalse(R.benoetigt(d))

    def test_ohne_bereinigtes_eps_kein_bedarf(self):
        self.assertFalse(R.benoetigt(datei(bereinigt=False)))


class Block(unittest.TestCase):
    def test_gueltiger_block(self):
        b, g = R.block_bauen('NASDAQ:ADSK', 'US0527691069', AUFL, [zeile(q) for q in Q], 'USD', JETZT)
        self.assertIsNone(g)
        self.assertEqual(b['method'], R.METHODE)
        self.assertEqual(b['inputIdentity']['isin'], b['inputIdentity']['roic_isin'])
        self.assertEqual([q['quarter_end'] for q in b['quartale']], Q)
        self.assertEqual(len(b['sha256']), 64)

    def test_falsche_isin(self):
        b, g = R.block_bauen('NASDAQ:ADSK', 'US0000000000', AUFL, [zeile(q) for q in Q], 'USD', JETZT)
        self.assertIsNone(b)
        self.assertIn('ISIN', g)

    def test_isin_fehlt(self):
        self.assertEqual(R.block_bauen('NASDAQ:ADSK', None, AUFL, [zeile(Q[0])], 'USD', JETZT), (None, 'ISIN der Notierung fehlt'))

    def test_fremde_waehrung_jahreszeile_und_anderes_symbol_verworfen(self):
        zeilen = [zeile(Q[0], currency='EUR'), zeile(Q[1], period_type='annual'), zeile(Q[2], symbol='NYSE:X'), zeile(Q[3])]
        b, g = R.block_bauen('NASDAQ:ADSK', 'US0527691069', AUFL, zeilen, 'USD', JETZT)
        self.assertEqual([q['quarter_end'] for q in b['quartale']], [Q[3]])
        self.assertEqual(sum(b['verworfen'].values()), 3)

    def test_nichts_verwendbar(self):
        b, g = R.block_bauen('NASDAQ:ADSK', 'US0527691069', AUFL, [zeile(Q[0], currency='EUR')], 'USD', JETZT)
        self.assertIsNone(b)
        self.assertIn('Währung EUR statt USD', g)


class Einsetzen(unittest.TestCase):
    def setUp(self):
        self.abrufe = []

    def abrufen(self, s):
        self.abrufe.append(s)
        return [zeile(q) for q in Q]

    def test_abruf_bei_luecke(self):
        d = R.einsetzen(datei(), 'US0527691069', lambda s: AUFL, self.abrufen, JETZT)
        self.assertEqual(self.abrufe, ['NASDAQ:ADSK'])
        self.assertEqual(d['quartal_roic']['inputIdentity']['listing_symbol'], 'NASDAQ:ADSK')
        self.assertIn('eps_diluted', d['quartal_ist']['quartale'][0])
        self.assertIsNone(d['quartal_ist']['quartale'][0]['eps_diluted'], 'Yahoo-Block bleibt unverändert')

    def test_kein_abruf_ohne_luecke_und_alter_block_faellt_weg(self):
        d = datei(luecken=())
        d['quartal_roic'] = {'method': R.METHODE}
        d = R.einsetzen(d, 'US0527691069', lambda s: AUFL, self.abrufen, JETZT)
        self.assertEqual(self.abrufe, [])
        self.assertNotIn('quartal_roic', d)

    def test_frischer_block_mit_lueckenquartal_wird_wiederverwendet(self):
        d = R.einsetzen(datei(), 'US0527691069', lambda s: AUFL, self.abrufen, JETZT - dt.timedelta(days=3))
        d = R.einsetzen(d, 'US0527691069', lambda s: AUFL, self.abrufen, JETZT)
        self.assertEqual(len(self.abrufe), 1)

    def test_alter_block_wird_neu_abgefragt(self):
        d = R.einsetzen(datei(), 'US0527691069', lambda s: AUFL, self.abrufen, JETZT - dt.timedelta(days=R.MAX_ALTER_TAGE + 1))
        R.einsetzen(d, 'US0527691069', lambda s: AUFL, self.abrufen, JETZT)
        self.assertEqual(len(self.abrufe), 2)

    def test_isin_abweichung_kein_datenabruf(self):
        d = R.einsetzen(datei(), 'US0527691069', lambda s: {**AUFL, 'isin': 'US9999999999'}, self.abrufen, JETZT)
        self.assertEqual(self.abrufe, [])
        self.assertNotIn('quartal_roic', d)
        self.assertTrue(any('ROIC-Quartale nicht übernommen' in i for i in d['issues']))

    def test_fehler_beim_abruf_laesst_alten_block(self):
        d = datei()
        d['quartal_roic'] = {'method': R.METHODE, 'as_of': '2026-11-01T00:00:00+00:00', 'inputIdentity': {'listing_symbol': 'NASDAQ:ADSK'}, 'quartale': []}
        d = R.einsetzen(d, 'US0527691069', lambda s: AUFL, lambda s: 1 / 0, JETZT)
        self.assertEqual(d['quartal_roic']['as_of'], '2026-11-01T00:00:00+00:00')


if __name__ == '__main__':
    unittest.main()
