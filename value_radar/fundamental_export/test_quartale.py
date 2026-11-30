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
       '2026-03-31T00:00:00.000Z': {'Total Revenue': None, 'Diluted EPS': 0.9}, 'kaputt': {'Total Revenue': 1.0}}


class Ist(unittest.TestCase):
    def test_quartale_neueste_zuerst_ohne_umsatz_entfaellt(self):
        i = quartal_ist(IST, INFO, 'KO', JETZT)
        self.assertEqual((i['method'], i['usable']), (QUARTAL_IST_METHOD, True))
        self.assertEqual([q['quarter_end'] for q in i['quartale']], ['2026-09-30', '2026-06-30'])
        self.assertEqual(quartal_ist({}, INFO, 'KO', JETZT)['reason'], 'Keine Quartalszahlen')

    def test_zusammenfuehren_behaelt_alte_quartale_gekennzeichnet(self):
        alt = quartal_ist({'2026-03-31T00:00:00.000Z': {'Total Revenue': 12e9, 'Diluted EPS': 0.9}, '2026-06-30T00:00:00.000Z': {'Total Revenue': 1.0}}, INFO, 'KO', JETZT)
        neu = quartal_ist(IST, INFO, 'KO', JETZT)
        m = quartale_zusammenfuehren(neu, alt)
        self.assertEqual([(q['quarter_end'], q.get('aus_vorstand')) for q in m['quartale']], [('2026-09-30', None), ('2026-06-30', None), ('2026-03-31', True)])
        self.assertEqual(m['quartale'][1]['revenue'], 12.5e9, 'neue Werte gehen vor')
        self.assertIs(quartale_zusammenfuehren(None, alt), alt)
        self.assertIsNone(quartale_zusammenfuehren(None, {'method': 'x'}))
        self.assertIs(quartale_zusammenfuehren(neu, {**alt, 'currency': 'EUR'}), neu, 'andere Währung: nichts übernommen')

    def test_halbjahresberichter_offen(self):
        k = quartal_konsens(EPS, UMS, INFO, 'X', JETZT)
        halb = quartal_ist({'2026-06-30T00:00:00.000Z': {'Total Revenue': 5e9}, '2025-12-31T00:00:00.000Z': {'Total Revenue': 5e9}}, INFO, 'X', JETZT)
        self.assertIn('Halbjahresberichter', halbjahr_pruefen(k, halb)['reason'])
        self.assertTrue(halbjahr_pruefen(k, quartal_ist(IST, INFO, 'X', JETZT))['usable'])

    def test_neuabruf(self):
        h = JETZT.date()
        alt = {'method': QUARTAL_IST_METHOD, 'usable': True, 'as_of': '2026-11-20T00:00:00+00:00'}
        self.assertFalse(quartale_abrufen(alt, False, h)); self.assertTrue(quartale_abrufen(alt, True, h), 'Termin vorbei')
        self.assertTrue(quartale_abrufen(None, False, h)); self.assertTrue(quartale_abrufen({**alt, 'as_of': '2026-10-01'}, False, h))
        self.assertTrue(quartale_abrufen({**alt, 'usable': False}, False, h))


if __name__ == '__main__':
    unittest.main()
