import io
import json
import pathlib
import tempfile
import unittest
import zipfile

import ezb_jahreskurs as E

CSV = 'Date,USD,CHF,GBP,GEL,\n2025-12-31,1.1750,0.9314,0.8726,N/A,\n2025-12-30,1.1757,0.9293,0.8720,N/A,\n2025-12-24,1.1787,0.9287,0.8721,N/A,\n'


def archiv(text=CSV, name='eurofxref-hist.csv'):
    b = io.BytesIO()
    with zipfile.ZipFile(b, 'w') as z:
        z.writestr(name, text)
    return b.getvalue()


def jahr(von='USD', nach='CHF', tag='2025-12-30', **k):
    return {'end': '2025-12-31', 'currency': von, 'fields': {'eps_diluted': 7.15}, 'kurs': {'datum': tag, 'schluss': 109.6, 'waehrung': nach}, **k}


def datei(*jahre):
    return {'symbol': 'SIX:NOVN', 'per_share': {'method': 'x', 'jahre': list(jahre)}}


def kurse(*tage):
    return E.ergaenzen({}, set(tage), 'J', archiv)


class Umrechnung(unittest.TestCase):
    def setzen(self, *j, tage=('2025-12-30',)):
        return E.einsetzen(datei(*j), kurse(*tage))['per_share']['jahre']

    def test_kurs_vom_tag_des_aktienkurses(self):
        u = self.setzen(jahr())[0]['umrechnung']
        self.assertEqual((u['method'], u['von'], u['nach'], u['datum'], u['source_url']), (E.METHODE, 'USD', 'CHF', '2025-12-30', E.QUELLE))
        self.assertAlmostEqual(u['faktor'], 0.9293 / 1.1757, 7)
        self.assertEqual(len(u['sha256']), 64)

    def test_werte_bleiben_unveraendert(self):
        alt = jahr()
        neu = dict(self.setzen(alt)[0])
        neu.pop('umrechnung')
        self.assertEqual(neu, alt)
        self.assertNotIn('umrechnung', alt)

    def test_feiertag_nimmt_den_letzten_kurs_davor(self):
        self.assertEqual(self.setzen(jahr(tag='2025-12-28'), tage=('2025-12-28',))[0]['umrechnung']['datum'], '2025-12-24')

    def test_zu_alt_oder_nach_dem_juengsten_kurs_bleibt_offen(self):
        luecke = CSV.replace('2025-12-24', '2025-12-10')
        self.assertEqual(E.ergaenzen({}, {'2025-12-28'}, 'J', lambda: archiv(luecke)), {})
        self.assertEqual(kurse('2026-01-02'), {})
        self.assertEqual(kurse('2025-12-01'), {})

    def test_pence_zaehlen_als_pfund(self):
        self.assertEqual(self.setzen(jahr(nach='GBp'))[0]['umrechnung']['nach'], 'GBP')
        self.assertNotIn('umrechnung', self.setzen(jahr('GBP', 'GBp'))[0])

    def test_gleiche_oder_unbekannte_waehrung_bleibt_ohne_kurs(self):
        for j in (jahr('CHF'), jahr('GEL'), jahr(None), jahr(nach=None), jahr('usd')):
            self.assertNotIn('umrechnung', self.setzen(j)[0])

    def test_alter_block_faellt_weg(self):
        self.assertNotIn('umrechnung', self.setzen(jahr('CHF', umrechnung={'method': E.METHODE}))[0])

    def test_kein_abruf_wenn_alles_da_ist(self):
        a = kurse('2025-12-30')
        self.assertIs(E.ergaenzen(a, {'2025-12-30'}, 'J', lambda: self.fail('Abruf')), a)

    def test_unlesbares_archiv_wird_abgelehnt(self):
        for roh in (archiv('Date,USD,\n'), archiv(name='x.txt'), b'kein zip'):
            with self.assertRaises(Exception):
                E.csv_lesen(roh)

    def test_lauf_ueber_dateien(self):
        with tempfile.TemporaryDirectory() as t:
            o = pathlib.Path(t)
            sp = lambda p, d: pathlib.Path(p).write_text(json.dumps(d), encoding='utf-8')
            sp(o / 'a.json', datei(jahr()))
            sp(o / 'b.json', datei(jahr('CHF')))

            def kaputt():
                raise OSError('Netz')
            self.assertEqual(E.nachtragen(o, ['a.json', 'b.json', 'fehlt.json'], sp, 'J', kaputt), 0)
            self.assertFalse((o / E.DATEI).exists())
            self.assertEqual(E.nachtragen(o, ['a.json', 'b.json'], sp, 'J', archiv), 1)
            self.assertEqual(E.nachtragen(o, ['a.json', 'b.json'], sp, 'K', kaputt), 0)
            self.assertIn('umrechnung', json.loads((o / 'a.json').read_text())['per_share']['jahre'][0])


if __name__ == '__main__':
    unittest.main()
