"""Regeln der ROIC-Quartals-GuV (roic_quartal_guv_v1, P28), ohne Netz."""
import copy
import datetime as dt
import unittest

import export_fundamentals as E
import roic_quartal_guv as G

ISIN = 'US0378331005'
AUFL = {'symbol': 'NASDAQ:AAPL', 'isin': ISIN, 'type': 'stock'}
JETZT = dt.datetime(2026, 12, 22, 7, tzinfo=dt.timezone.utc)
Q = ['2026-09-30', '2026-06-30', '2026-03-31', '2025-12-31']


def zeile(q, **k):
    return {'symbol': 'NASDAQ:AAPL', 'period_end_date': q, 'period_type': 'quarterly', 'currency': 'USD', 'diluted_eps': 2.0,
            'is_net_income': 200.0, 'is_sales_revenue_turnover': 1000.0, 'is_oper_income': 300.0, 'is_sh_for_diluted_eps': 100.0, **k}


def datei(**k):
    return {'symbol': 'NASDAQ:AAPL', 'annual': {'end': '2025-12-31', 'currency': 'USD', 'fields': {'revenue': 4000, 'ebit': 1000, 'net_income': 800}},
            'quartal_ist': {'currency': 'USD', 'quartale': [{'quarter_end': Q[0], 'revenue': None, 'ebit': 300.0, 'net_income_common': 200.0, 'eps_diluted': None}] +
                            [{'quarter_end': q, 'revenue': 1000.0, 'ebit': 300.0, 'net_income_common': 200.0, 'eps_diluted': 2.0} for q in Q[1:]]}, **k}


class Guv(unittest.TestCase):
    def lauf(self, data=None, alt=None, isin=ISIN, aufl=AUFL, zeilen=None, jetzt=JETZT):
        self.rufe = []
        z = [zeile(q) for q in Q] if zeilen is None else zeilen
        return G.einsetzen(data or datei(), alt, isin, lambda s: aufl, lambda s: self.rufe.append(s) or z, jetzt)

    def test_block_mit_herkunft_und_gegenprobe_ohne_yahoo_zu_aendern(self):
        vorher = datei(); d = self.lauf(copy.deepcopy(vorher)); b = d['quartal_guv']
        self.assertEqual(d['quartal_ist'], vorher['quartal_ist'])
        self.assertEqual({k: b['quartale'][0][k] for k in G.NAMEN.values()}, {'revenue': 1000.0, 'ebit': 300.0, 'net_income': 200.0, 'weighted_shares': 100.0})
        self.assertTrue(b['usable']); self.assertEqual(len(b['sha256']), 64); self.assertEqual(b['inputIdentity']['isin'], ISIN)
        self.assertEqual(b['pruefung']['revenue'], {'vergleiche': 3, 'abweichend': 0, 'ok': True}); self.assertEqual(b['pruefung']['ebit']['vergleiche'], 4)

    def test_gegenprobe_ein_ausreisser_erlaubt_zwei_nicht(self):
        z = [zeile(q) for q in Q]; z[1]['is_oper_income'] = 400.0
        self.assertTrue(self.lauf(zeilen=z)['quartal_guv']['pruefung']['ebit']['ok'])
        z[2]['is_oper_income'] = 400.0
        self.assertFalse(self.lauf(zeilen=z)['quartal_guv']['pruefung']['ebit']['ok'])
        d = datei(); d['quartal_ist']['quartale'] = d['quartal_ist']['quartale'][:2]
        self.assertFalse(self.lauf(d)['quartal_guv']['pruefung']['revenue']['ok'], 'nur ein Vergleich genügt nicht')
        d = datei(); d['quartal_ist']['currency'] = 'EUR'
        self.assertEqual(self.lauf(d)['quartal_guv']['pruefung']['ebit']['vergleiche'], 0)

    def test_identitaet_waehrung_und_zeilenart(self):
        self.assertNotIn('quartal_guv', self.lauf(isin=None)); self.assertEqual(self.rufe, [])
        b = self.lauf(aufl={**AUFL, 'isin': 'US0000000000'})['quartal_guv']
        self.assertFalse(b['usable']); self.assertIn('ISIN', b['reason']); self.assertEqual(self.rufe, [])
        for k in ({'currency': 'EUR'}, {'period_type': 'annual'}):
            self.assertFalse(self.lauf(zeilen=[zeile(q, **k) for q in Q])['quartal_guv']['usable'])

    def test_halbjahresberichter_und_ungueltige_werte(self):
        leer = {'is_sales_revenue_turnover': None, 'is_oper_income': None, 'is_net_income': None}
        b = self.lauf(zeilen=[zeile(q, **leer) for q in Q])['quartal_guv']
        self.assertFalse(b['usable']); self.assertIn('Halbjahresberichter', b['reason'])
        b = self.lauf(zeilen=[zeile(Q[0], is_sales_revenue_turnover=0, is_sh_for_diluted_eps=-5)])['quartal_guv']['quartale'][0]
        self.assertIsNone(b['revenue']); self.assertIsNone(b['weighted_shares'])

    def test_bank_ohne_ebit_wird_abgefragt_aber_nicht_jede_woche(self):
        d = datei(); d['annual']['fields'].pop('ebit')
        z = [zeile(q, is_oper_income=None) for q in Q]
        alt = self.lauf(copy.deepcopy(d), zeilen=z)['quartal_guv']
        self.assertTrue(alt['usable']); self.assertIsNone(alt['quartale'][0]['ebit']); self.assertEqual(len(self.rufe), 1)
        self.lauf(copy.deepcopy(d), alt, zeilen=z, jetzt=JETZT + dt.timedelta(days=20)); self.assertEqual(self.rufe, [], 'kein neues Quartal')

    def test_ohne_gewinn_oder_umsatz_kein_abruf(self):
        for k in ('net_income', 'revenue'):
            d = datei(); d['annual']['fields'].pop('ebit'); d['annual']['fields'].pop(k)
            self.assertNotIn('quartal_guv', self.lauf(d)); self.assertEqual(self.rufe, [])

    def test_quartals_eps_und_einmaliges_nachladen(self):
        alt = self.lauf()['quartal_guv']; self.assertEqual(alt['quartale'][0]['eps_diluted'], 2.0)
        spaeter = JETZT + dt.timedelta(days=20)
        for q in alt['quartale']:
            q.pop('eps_diluted')
        self.lauf(alt=alt, jetzt=spaeter); self.assertEqual(self.rufe, [], 'Gegenprobe besteht: kein Nachladen')
        alt['pruefung']['net_income']['ok'] = False
        neu = self.lauf(alt=alt, jetzt=spaeter)['quartal_guv']; self.assertEqual(len(self.rufe), 1)
        neu['pruefung']['net_income']['ok'] = False
        self.lauf(alt=neu, jetzt=spaeter + dt.timedelta(days=10)); self.assertEqual(self.rufe, [], 'nur einmal')

    def test_abruf_nur_bei_neuem_quartal(self):
        alt = self.lauf()['quartal_guv']
        spaeter = JETZT + dt.timedelta(days=20)
        self.assertEqual(self.lauf(alt=alt, jetzt=spaeter)['quartal_guv'], alt); self.assertEqual(self.rufe, [], 'kein neues Quartal')
        neu = datei(surprises={'quarters': [{'quarter_end': '2026-12-31', 'eps_actual': 2.1}]})
        self.lauf(neu, alt, jetzt=spaeter); self.assertEqual(len(self.rufe), 1, 'Gewinnmeldung zeigt neues Quartal')
        self.lauf(neu, alt, jetzt=JETZT + dt.timedelta(days=7)); self.assertEqual(self.rufe, [], 'höchstens ein Versuch je 7 Tage')
        geplant = datei(surprises={'quarters': [{'quarter_end': '2026-12-31', 'eps_actual': None}]})
        self.lauf(geplant, alt, jetzt=spaeter); self.assertEqual(self.rufe, [], 'nur gemeldete Quartale zählen')
        self.lauf(alt=alt, jetzt=JETZT + dt.timedelta(days=40)); self.assertEqual(len(self.rufe), 1, 'Quartal älter als 120 Tage')

    def test_fehler_behalten_den_guten_stand(self):
        alt = self.lauf()['quartal_guv']; spaeter = JETZT + dt.timedelta(days=60)
        b = self.lauf(alt=alt, zeilen=[], jetzt=spaeter)['quartal_guv']
        self.assertEqual((b['quartale'], b['as_of']), (alt['quartale'], alt['as_of'])); self.assertEqual(b['letzter_versuch'][:10], '2027-02-20')
        def kaputt(s): raise OSError
        self.assertEqual(G.einsetzen(datei(), alt, ISIN, kaputt, kaputt, spaeter)['quartal_guv'], alt)

    def test_fremder_block_wird_nie_uebernommen(self):
        alt = copy.deepcopy(self.lauf()['quartal_guv']); alt['inputIdentity']['listing_symbol'] = 'NASDAQ:MSFT'
        self.assertFalse(self.lauf(alt=alt, zeilen=[])['quartal_guv']['usable'])
        alt = copy.deepcopy(self.lauf()['quartal_guv']); alt['inputIdentity']['isin'] = 'US0000000000'
        self.assertFalse(self.lauf(alt=alt, zeilen=[])['quartal_guv']['usable'])

    def test_im_tageslauf_eingebunden(self):
        import inspect
        self.assertIn("ROIC_QUARTAL_GUV.einsetzen(data,(old or {}).get('quartal_guv')", inspect.getsource(E.main))


if __name__ == '__main__':
    unittest.main()
