"""Messung der ROIC-Quartalsfelder (roic_quartalsfelder_probe_v1, P28), ohne Netz."""
import json
import pathlib
import tempfile
import unittest

import roic_quartalsfelder as F

ISIN = 'US0378331005'
AUFL = {'symbol': 'NASDAQ:AAPL', 'isin': ISIN, 'type': 'stock'}


def zeile(q, **k):
    return {'symbol': 'NASDAQ:AAPL', 'period_end_date': q, 'period_type': 'quarterly', 'currency': 'USD', 'diluted_eps': 2.0,
            'is_net_income': 200.0, 'is_sales_revenue_turnover': 1000.0, 'is_oper_income': 300.0, 'is_sh_for_diluted_eps': 100.0, **k}


def datei(s='NASDAQ:AAPL', **annual):
    return {'symbol': s, 'annual': {'end': '2026-06-30', 'currency': 'USD', 'fields': {'revenue': 4000, 'ebit': 1000, 'net_income': 800}, **annual},
            'quartal_ist': {'currency': 'USD', 'quartale': [{'quarter_end': '2026-06-28', 'revenue': 1010.0, 'ebit': 300.0, 'net_income_common': 200.0, 'eps_diluted': 2.0}]}}


def messen(dateien, isin=ISIN, aufl=AUFL, zeilen=None):
    rufe = []
    with tempfile.TemporaryDirectory() as o:
        for i, d in enumerate(dateien):
            (pathlib.Path(o) / f'{i:03}.json').write_text(json.dumps(d))
        uni = {'kandidaten': [{'listing_symbol': d['symbol'], 'isin': isin} for d in dateien]}
        e = F.messen(o, uni, lambda s: aufl, lambda s: rufe.append(s) or zeilen)
    return e, rufe


class Messung(unittest.TestCase):
    def test_felder_abweichung_und_neueres_quartal(self):
        e, rufe = messen([datei()], zeilen=[zeile('2026-09-30'), zeile('2026-06-30')])
        t = e['titel']['NASDAQ:AAPL']; z = e['zaehlung']
        self.assertEqual(rufe, ['NASDAQ:AAPL'])
        self.assertEqual([t['quartale'][0][k] for k in ('umsatz', 'ebit', 'gewinn', 'aktien')], [1000.0, 300.0, 200.0, 100.0])
        self.assertEqual(t['abweichung'], {'umsatz': [-0.0099], 'ebit': [0.0], 'gewinn': [0.0], 'aktien': [0.0]})
        self.assertTrue(t['neuer_als_yahoo']); self.assertEqual(len(t['sha256']), 64)
        self.assertEqual((z['mit_quartalen'], z['umsatz']['im_juengsten_quartal'], z['umsatz']['bis_1_prozent'], z['aktien']['in_4_quartalen']), (1, 1, 1, 0))

    def test_ohne_isin_kein_abruf_und_falsche_isin_verworfen(self):
        e, rufe = messen([datei()], isin=None, zeilen=[zeile('2026-09-30')])
        self.assertEqual((rufe, e['titel']['NASDAQ:AAPL']['grund']), ([], 'ISIN der Notierung fehlt'))
        e, rufe = messen([datei()], aufl={**AUFL, 'isin': 'US0000000000'}, zeilen=[zeile('2026-09-30')])
        self.assertEqual((rufe, e['titel']['NASDAQ:AAPL']['grund']), ([], 'ROIC: ISIN abweichend'))

    def test_fehlende_felder_bleiben_leer(self):
        e, _ = messen([datei()], zeilen=[zeile('2026-06-30', is_oper_income=None, is_sh_for_diluted_eps=0)])
        q = e['titel']['NASDAQ:AAPL']['quartale'][0]
        self.assertIsNone(q['ebit']); self.assertIsNone(q['aktien']); self.assertEqual(e['titel']['NASDAQ:AAPL']['abweichung']['ebit'], [])

    def test_waehrung_jahreszeile_und_doppelter_stichtag(self):
        for z in ([zeile('2026-06-30', currency='EUR')], [zeile('2026-06-30', period_type='annual')], [zeile('2026-06-30'), zeile('2026-06-30', is_oper_income=1.0)]):
            e, _ = messen([datei()], zeilen=z)
            self.assertEqual(e['zaehlung']['mit_quartalen'], 0); self.assertTrue(e['titel']['NASDAQ:AAPL']['grund'])

    def test_nur_titel_mit_jahresschaetzung(self):
        bank = datei(); bank['annual']['fields'].pop('ebit')
        e, rufe = messen([bank], zeilen=[zeile('2026-06-30')])
        self.assertEqual((rufe, e['titel']), ([], {}))

    def test_auswahl_heute_nur_ohne_ebit(self):
        bank = datei(); bank['annual']['fields'].pop('ebit')
        verlustlos = datei('NYSE:X'); verlustlos['annual']['fields'] = {'revenue': 4000}
        self.assertEqual([F.ohne_ebit(x) for x in (bank, datei(), verlustlos, {}, datei(currency=None))], [True, False, False, False, False])
        self.assertFalse(any(F.bedarf(x) and F.ohne_ebit(x) for x in (bank, datei())), 'keine doppelten Abrufe')
        self.assertEqual(F.AUSWAHL['heute'], F.ohne_ebit)

    def test_abbruch_ohne_antwort(self):
        viele = [datei(f'NYSE:T{i:03}') for i in range(40)]
        e, _ = messen(viele, aufl=None)
        self.assertEqual(len(e['titel']), F.MAX_FEHLER_IN_FOLGE); self.assertIn('ohne Antwort', e['abbruch'])
        e, _ = messen(viele, zeilen=None)
        self.assertEqual((len(e['titel']), e['abbruch']), (40, None), 'Notierung gefunden, nur keine Quartale: kein Abbruch')


if __name__ == '__main__':
    unittest.main()
