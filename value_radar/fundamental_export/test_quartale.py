"""Quartalskonsens und Ist-Quartale (consensus_quarter_0q_1q_v1, yahoo_quarterly_actuals_v1, seit 30.11.2026)."""
import datetime as dt
import unittest
from export_fundamentals import (quartal_konsens, quartal_ist, quartale_zusammenfuehren, halbjahr_pruefen, quartale_abrufen,
                                 QUARTAL_KONSENS_METHOD, QUARTAL_IST_METHOD)

JETZT = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc)
INFO = {'financialCurrency': 'USD', 'mostRecentQuarter': int(dt.datetime(2026, 9, 30, tzinfo=dt.timezone.utc).timestamp())}
EPS = {'0q': {'avg': 0.61, 'low': 0.59, 'high': 0.74, 'numberOfAnalysts': 19, 'yearAgoEps': 0.58}, '+1q': {'avg': 0.8, 'low': 0.7, 'high': 0.9, 'numberOfAnalysts': 18}}
UMS = {'0q': {'avg': 11.3e9, 'low': 11.0e9, 'high': 11.5e9, 'numberOfAnalysts': 14, 'yearAgoRevenue': 11.8e9}}


class Konsens(unittest.TestCase):
    def test_laufendes_und_naechstes_quartal_mit_abgeleitetem_ende(self):
        k = quartal_konsens(EPS, UMS, INFO, 'KO', JETZT)
        self.assertEqual((k['method'], k['usable'], k['quarter_end_derived']), (QUARTAL_KONSENS_METHOD, True, True))
        self.assertEqual(k['last_quarter_end'], '2026-09-30')
        self.assertEqual((k['periods']['0q']['quarter_end'], k['periods']['+1q']['quarter_end']), ('2026-12-30', '2027-03-31'))
        self.assertEqual((k['periods']['0q']['eps_avg'], k['periods']['0q']['revenue_avg'], k['periods']['+1q']['revenue_avg']), (0.61, 11.3e9, None))

    def test_offen_mit_grund(self):
        f = lambda **kw: quartal_konsens(kw.get('eps', EPS), kw.get('ums', UMS), kw.get('info', INFO), 'X', JETZT)['reason']
        self.assertEqual(f(info={'mostRecentQuarter': INFO['mostRecentQuarter']}), 'Waehrung der Schaetzung fehlt')
        self.assertEqual(f(info={'financialCurrency': 'USD'}), 'Letztes berichtetes Quartal unbekannt')
        alt = int(dt.datetime(2026, 5, 31, tzinfo=dt.timezone.utc).timestamp())
        self.assertIn('aelter als 151 Tage', f(info={**INFO, 'mostRecentQuarter': alt}))
        self.assertEqual(f(eps={}, ums={}), 'Kein Konsens fuer das laufende Quartal')
        null = {'0q': {'avg': 0.0, 'low': 0.0, 'high': 0.0, 'numberOfAnalysts': 0}}
        self.assertEqual(f(eps=null, ums=null), 'Kein Konsens fuer das laufende Quartal', 'Nullen ohne Analysten = fehlt (Tesco)')
        self.assertEqual(f(ums={'0q': {'avg': -1.0, 'numberOfAnalysts': 3}}), 'Umsatzkonsens nicht positiv')
        self.assertIn('ausserhalb', f(eps={'0q': {'avg': 1.0, 'low': 1.1, 'high': 1.2, 'numberOfAnalysts': 3}}))


IST = {'2026-09-30T00:00:00.000Z': {'Total Revenue': 13.38e9, 'Diluted EPS': 0.93}, '2026-06-30T00:00:00.000Z': {'Total Revenue': 12.5e9, 'Diluted EPS': 1.03},
       '2026-03-31T00:00:00.000Z': {'Total Revenue': None, 'Diluted EPS': 0.9}, '2025-12-31T00:00:00.000Z': {'Total Revenue': None, 'Diluted EPS': None},
       'kaputt': {'Total Revenue': 1.0}}


class Ist(unittest.TestCase):
    def test_quartal_bleibt_mit_einem_wert(self):
        i = quartal_ist(IST, INFO, 'KO', JETZT)
        self.assertEqual((i['method'], i['usable']), (QUARTAL_IST_METHOD, True))
        self.assertEqual([(q['quarter_end'], q['revenue']) for q in i['quartale']], [('2026-09-30', 13.38e9), ('2026-06-30', 12.5e9), ('2026-03-31', None)],
                         'ohne Umsatz bleibt das Quartal (EPS da), ohne beide Werte entfällt es')
        self.assertEqual(quartal_ist({}, INFO, 'KO', JETZT)['reason'], 'Keine Quartalszahlen')

    def test_zusammenfuehren_behaelt_alte_quartale_gekennzeichnet(self):
        alt = quartal_ist({'2026-03-31T00:00:00.000Z': {'Total Revenue': 12e9, 'Diluted EPS': 0.9}, '2026-06-30T00:00:00.000Z': {'Total Revenue': 1.0}}, INFO, 'KO', JETZT)
        neu = quartal_ist(IST, INFO, 'KO', JETZT)
        m = quartale_zusammenfuehren(neu, alt)
        self.assertEqual([(q['quarter_end'], q.get('aus_vorstand'), q.get('ergaenzt_aus_vorstand')) for q in m['quartale']],
                         [('2026-09-30', None, None), ('2026-06-30', None, None), ('2026-03-31', None, ['revenue'])])
        self.assertEqual((m['quartale'][2]['revenue'], m['quartale'][2]['eps_diluted']), (12e9, 0.9), 'leerer Umsatz aus dem alten Stand ergänzt')
        nur_alt = quartale_zusammenfuehren(quartal_ist({'2026-09-30T00:00:00.000Z': {'Total Revenue': 13e9}}, INFO, 'KO', JETZT), alt)
        self.assertEqual([(q['quarter_end'], q.get('aus_vorstand')) for q in nur_alt['quartale']], [('2026-09-30', None), ('2026-06-30', True), ('2026-03-31', True)])
        self.assertEqual(m['quartale'][1]['revenue'], 12.5e9, 'neue Werte gehen vor')
        self.assertIs(quartale_zusammenfuehren(None, alt), alt)
        self.assertIsNone(quartale_zusammenfuehren(None, {'method': 'x'}))
        self.assertIs(quartale_zusammenfuehren(neu, {**alt, 'currency': 'EUR'}), neu, 'andere Währung: nichts übernommen')

    def test_gewinn_je_quartal(self):
        """Seit 15.12.2026 (quartal_eps_aus_gewinn_v1): Gewinn der Stammaktionaere je Quartal, auch ohne EPS."""
        nur_gewinn = quartal_ist({'2026-09-30T00:00:00.000Z': {'Total Revenue': 5e9, 'Net Income Common Stockholders': 2.6e10},
                                  '2026-06-30T00:00:00.000Z': {'Net Income Common Stockholders': 6.4e9},
                                  '2026-03-31T00:00:00.000Z': {'Net Income Common Stockholders': 'NaN'}}, INFO, 'X', JETZT)
        self.assertEqual([(q['quarter_end'], q['eps_diluted'], q['net_income_common']) for q in nur_gewinn['quartale']],
                         [('2026-09-30', None, 2.6e10), ('2026-06-30', None, 6.4e9)], 'nur Gewinn reicht, ungueltiger Wert faellt weg')
        alt = quartal_ist({'2026-06-30T00:00:00.000Z': {'Total Revenue': 4e9, 'Net Income Common Stockholders': 7e9}}, INFO, 'X', JETZT)
        neu = quartal_ist({'2026-06-30T00:00:00.000Z': {'Total Revenue': 4e9}}, INFO, 'X', JETZT)
        m = quartale_zusammenfuehren(neu, alt)
        self.assertEqual((m['quartale'][0]['net_income_common'], m['quartale'][0]['ergaenzt_aus_vorstand']), (7e9, ['net_income_common']))

    def test_ebit_und_aktien_je_quartal(self):
        """Seit 21.12.2026 (P28): EBIT und verwaesserte Aktienzahl aus derselben Quartals-GuV; ungueltige Aktienzahl bleibt offen."""
        q = quartal_ist({'2026-09-30T00:00:00.000Z': {'Total Revenue': 5e9, 'Diluted EPS': 1.0, 'Operating Income': -2e8, 'Diluted Average Shares': 4.3e9},
                         '2026-06-30T00:00:00.000Z': {'Total Revenue': 4e9, 'Diluted Average Shares': 0},
                         '2026-03-31T00:00:00.000Z': {'Total Revenue': 4e9, 'Operating Income': 'NaN', 'Diluted Average Shares': -5}}, INFO, 'X', JETZT)
        self.assertEqual([(x['ebit'], x['weighted_shares']) for x in q['quartale']], [(-2e8, 4.3e9), (None, None), (None, None)],
                         'Verlust-EBIT bleibt, Aktienzahl <= 0 und NaN offen')
        alt = quartal_ist({'2026-09-30T00:00:00.000Z': {'Total Revenue': 5e9, 'Operating Income': 7e8, 'Diluted Average Shares': 4.3e9}}, INFO, 'X', JETZT)
        neu = quartal_ist({'2026-09-30T00:00:00.000Z': {'Total Revenue': 5e9}}, INFO, 'X', JETZT)
        m = quartale_zusammenfuehren(neu, alt)['quartale'][0]
        self.assertEqual((m['ebit'], m['weighted_shares'], m['ergaenzt_aus_vorstand']), (7e8, 4.3e9, ['ebit', 'weighted_shares']))

    def test_halbjahresberichter_offen(self):
        k = quartal_konsens(EPS, UMS, INFO, 'X', JETZT)
        halb = quartal_ist({'2026-06-30T00:00:00.000Z': {'Total Revenue': 5e9}, '2025-12-31T00:00:00.000Z': {'Total Revenue': 5e9}}, INFO, 'X', JETZT)
        self.assertIn('Halbjahresberichter', halbjahr_pruefen(k, halb)['reason'])
        self.assertTrue(halbjahr_pruefen(k, quartal_ist(IST, INFO, 'X', JETZT))['usable'])

    def test_einzelne_luecke_sperrt_quartalsberichter_nicht(self):
        # Amazon 30.11.2026: Yahoo ohne Q2-Spalte; Gewinnüberraschungen kennen Q2
        k = quartal_konsens(EPS, UMS, INFO, 'X', JETZT)
        ist = quartal_ist({f'{d}T00:00:00.000Z': {'Total Revenue': 1e9} for d in ('2026-09-30', '2026-03-31', '2025-12-31', '2025-09-30')}, INFO, 'X', JETZT)
        self.assertTrue(halbjahr_pruefen(k, ist)['usable'], 'eine Lücke: andere Abstände 91 Tage')
        self.assertTrue(halbjahr_pruefen(k, ist, {'quarters': [{'quarter_end': '2026-06-30'}]})['usable'])
        nur_zwei = quartal_ist({f'{d}T00:00:00.000Z': {'Total Revenue': 1e9} for d in ('2026-09-30', '2026-03-31')}, INFO, 'X', JETZT)
        self.assertTrue(halbjahr_pruefen(k, nur_zwei, {'quarters': [{'quarter_end': '2026-06-30'}]})['usable'], 'Überraschungen füllen die Lücke')
        duenn = quartal_ist({f'{d}T00:00:00.000Z': {'Total Revenue': 1e9} for d in ('2026-09-30', '2025-12-31', '2025-09-30')}, INFO, 'X', JETZT)
        self.assertTrue(halbjahr_pruefen(k, duenn)['usable'], 'Neuemission mit wenigen Spalten: ein Quartalsabstand genügt (ANT, KPN)')
        halb = quartal_ist({f'{d}T00:00:00.000Z': {'Total Revenue': 1e9} for d in ('2026-09-30', '2026-03-31', '2025-09-30', '2025-03-31')}, INFO, 'X', JETZT)
        self.assertIn('mindestens 182 Tage', halbjahr_pruefen(k, halb, {'quarters': [{'quarter_end': '2026-09-30'}]})['reason'])

    def test_neuabruf(self):
        h = JETZT.date()
        alt = {'method': QUARTAL_IST_METHOD, 'usable': True, 'as_of': '2026-11-20T00:00:00+00:00',
               'quartale': [{'quarter_end': '2026-09-30', 'eps_diluted': 1.0, 'net_income_common': None, 'ebit': None}]}
        self.assertFalse(quartale_abrufen(alt, False, h)); self.assertTrue(quartale_abrufen(alt, True, h), 'Termin vorbei')
        # Seit 15.12.2026: Stand ohne das Feld net_income_common (vor quartal_eps_aus_gewinn_v1) einmalig neu abfragen;
        # ein Feld mit Wert None zaehlt als neuer Stand (Yahoo liefert den Gewinn nicht), sonst wuerde taeglich neu gefragt.
        self.assertTrue(quartale_abrufen({**alt, 'quartale': [{'quarter_end': '2026-09-30', 'eps_diluted': 1.0}]}, False, h))
        self.assertTrue(quartale_abrufen({**alt, 'quartale': []}, False, h))
        # Seit 21.12.2026 (P28): Stand ohne EBIT-Feld einmalig neu abfragen; ebit=None zaehlt als neuer Stand.
        self.assertTrue(quartale_abrufen({**alt, 'quartale': [{'quarter_end': '2026-09-30', 'eps_diluted': 1.0, 'net_income_common': None}]}, False, h))
        self.assertTrue(quartale_abrufen(None, False, h)); self.assertTrue(quartale_abrufen({**alt, 'as_of': '2026-10-01'}, False, h))
        self.assertTrue(quartale_abrufen({**alt, 'usable': False}, False, h))


if __name__ == '__main__':
    unittest.main()
