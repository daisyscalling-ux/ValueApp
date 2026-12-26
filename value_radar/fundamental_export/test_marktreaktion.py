"""Marktreaktion auf Zahlen (earnings_reaction_2d_local_index_v1, seit 29.11.2026): Zwei-Tage-Fenster, Leitindex, Neuabruf."""
import datetime as dt
import json
import unittest
from export_fundamentals import (fehlende_pakete, termin_tabelle, termin_nah, termine_abrufen, reaktion_zusammenfuehren, reaktionen_aktie, leitindex, index_einrechnen, REAKTION_METHOD, LEITINDIZES_PATH)

HEUTE = dt.date(2026, 11, 29)
# Schlusskurse (Ortszeit), Dividende am 2026-11-25
KURSE = [('2026-11-20', 100.0, 0), ('2026-11-21', 101.0, 0), ('2026-11-24', 102.0, 0), ('2026-11-25', 98.0, 1.0), ('2026-11-26', 99.0, 0), ('2026-11-27', 100.0, 0)]
T = lambda zeit, ist=4.06, erw=3.88, s=4.56: {'zeit': zeit, 'eps_erwartet': erw, 'eps_ist': ist, 'ueberraschung_pct': s}


class Fenster(unittest.TestCase):
    def test_zwei_tage_mit_dividende_und_naechstem_termin(self):
        b = reaktionen_aktie([T('2026-11-24T07:00:00-05:00'), T('2027-02-17T08:00:00-05:00', ist=None)], KURSE, 'America/New_York', 'ADI', HEUTE)
        q = b['quartale'][0]
        self.assertEqual((q['datum'], q['vor']['datum'], q['nach']['datum']), ('2026-11-24', '2026-11-21', '2026-11-25'))
        self.assertAlmostEqual(q['reaktion'], (98 + 1) / 101 - 1, places=6)
        self.assertEqual((q['dividende'], b['naechster_termin'], b['usable'], b['method']), (1.0, '2027-02-17', True, REAKTION_METHOD))

    def test_zeitzone_und_unbekannte_uhrzeit(self):
        # SAP 20.10. 20:00 New York = 21.10. 02:00 Berlin -> Bekanntgabetag 21.10.
        kurse = [('2026-10-20', 100.0, 0), ('2026-10-21', 95.0, 0), ('2026-10-22', 96.0, 0)]
        q = reaktionen_aktie([T('2026-10-20T20:00:00-04:00')], kurse, 'Europe/Berlin', 'SAP.DE', HEUTE)['quartale'][0]
        self.assertEqual((q['datum'], q['vor']['datum'], q['nach']['datum'], q['uhrzeit_unbekannt']), ('2026-10-21', '2026-10-20', '2026-10-22', False))
        q = reaktionen_aktie([T('2026-10-21T00:00:00-04:00')], kurse, 'Asia/Tokyo', 'X', HEUTE)['quartale'][0]
        self.assertEqual((q['datum'], q['uhrzeit_unbekannt']), ('2026-10-21', True), '00:00 = Uhrzeit unbekannt, Datum ohne Umrechnung')

    def test_offen_mit_grund(self):
        f = lambda kurse, zeit='2026-11-24T07:00:00-05:00': reaktionen_aktie([T(zeit)], kurse, 'America/New_York', 'X', HEUTE)['quartale'][0]
        self.assertEqual(f(KURSE[:3])['grund'], 'Kurs nach der Bekanntgabe fehlt noch')
        self.assertEqual(f(KURSE[2:])['grund'], 'Kurs vor der Bekanntgabe fehlt')
        self.assertIn('Kursluecke', f([('2026-11-10', 100.0, 0), ('2026-11-26', 100.0, 0)])['grund'])
        self.assertIn('ueber 80 %', f([('2026-11-21', 100.0, 0), ('2026-11-25', 300.0, 0)])['grund'])
        self.assertIsNone(f([('2026-11-21', 100.0, 0), ('2026-11-25', 300.0, 0)])['reaktion'], 'kein Wert, nicht gekappt')
        b = reaktionen_aktie(None, KURSE, 'America/New_York', 'X', HEUTE)
        self.assertEqual((b['usable'], b['reason']), (False, 'Bekanntgabetage nicht abrufbar'))

    def test_hoechstens_acht_quartale_neueste_zuerst(self):
        termine = [T(f'20{24 + i // 4}-{3 * (i % 4) + 1:02d}-15T07:00:00-05:00') for i in range(11)]
        kurse = [(f'20{24 + i // 4}-{3 * (i % 4) + 1:02d}-{d:02d}', 100.0, 0) for i in range(11) for d in (14, 16)]
        b = reaktionen_aktie(termine, kurse, 'America/New_York', 'X', HEUTE)
        self.assertEqual(len(b['quartale']), 8); self.assertEqual(b['quartale'][0]['datum'], '2026-07-15')


class Index(unittest.TestCase):
    LISTE = json.loads(LEITINDIZES_PATH.read_text(encoding='utf-8'))

    def test_zuordnung(self):
        self.assertEqual(leitindex({'country': 'DE', 'listing_symbol': 'XETR:SAP', 'currency': 'EUR'}, HEUTE)[0]['symbol'], '^GDAXI')
        self.assertEqual(leitindex({'country': 'NL', 'listing_symbol': 'EURONEXT:ASML', 'currency': 'EUR'}, HEUTE)[0]['symbol'], '^AEX')
        self.assertEqual(leitindex({'country': 'GB', 'listing_symbol': 'LSE:TSCO', 'currency': 'GBp'}, HEUTE)[0]['symbol'], '^FTSE', 'Pence wie Pfund')
        self.assertIn('Waehrung', leitindex({'country': 'GB', 'listing_symbol': 'LSE:X', 'currency': 'USD'}, HEUTE)[1])
        self.assertIn('Polen', leitindex({'country': 'PL', 'listing_symbol': 'GPW:PKN', 'currency': 'PLN'}, HEUTE)[1])
        self.assertIn('Kein Leitindex', leitindex({'country': 'US', 'listing_symbol': 'OTC:X', 'currency': 'USD'}, HEUTE)[1])
        self.assertIn('abgelaufen', leitindex({'country': 'US', 'listing_symbol': 'NYSE:A', 'currency': 'USD'}, dt.date(2027, 6, 1))[1])
        self.assertIn('unbekanntem Format', leitindex({}, HEUTE, {'method': 'x'})[1])

    def test_index_im_selben_fenster(self):
        b = reaktionen_aktie([T('2026-11-24T07:00:00-05:00')], KURSE, 'America/New_York', 'ADI', HEUTE)
        e = self.LISTE['indizes'][0]
        b = index_einrechnen(b, e, None, {'2026-11-21': 5000.0, '2026-11-25': 5050.0})
        q = b['quartale'][0]
        self.assertAlmostEqual(q['index'], 0.01); self.assertAlmostEqual(q['gegen_markt'], q['reaktion'] - 0.01, places=6)
        self.assertEqual(b['leitindex']['symbol'], '^GSPC')
        q = index_einrechnen(b, e, None, {'2026-11-21': 5000.0})['quartale'][0]
        self.assertEqual((q['gegen_markt'], q['index_grund']), (None, 'Indexkurs an einem der beiden Tage fehlt'))
        b = index_einrechnen(b, None, 'Kein Leitindex mit Tageskursen bei Yahoo', {})
        self.assertEqual((b['leitindex'], b['quartale'][0]['gegen_markt'], b['quartale'][0]['reaktion'] is not None), (None, None, True), 'rohe Reaktion bleibt')


class Zusammenfuehren(unittest.TestCase):
    def test_fehlendes_quartal_bleibt_gekennzeichnet(self):
        alt = reaktionen_aktie([T('2026-11-24T07:00:00-05:00'), T('2026-11-20T07:00:00-05:00')], KURSE + [('2026-11-19', 100.0, 0)], 'America/New_York', 'X', HEUTE)
        neu = reaktionen_aktie([T('2026-11-24T07:00:00-05:00', s=9.9)], KURSE, 'America/New_York', 'X', HEUTE)
        m = reaktion_zusammenfuehren(neu, alt)
        self.assertEqual([q['datum'] for q in m['quartale']], ['2026-11-24', '2026-11-20'])
        self.assertEqual((m['quartale'][0]['ueberraschung_pct'], m['quartale'][0].get('aus_vorstand'), m['quartale'][1]['aus_vorstand']), (9.9, None, True), 'neue Werte gehen vor')
        self.assertIs(reaktion_zusammenfuehren(neu, {'method': 'x', 'quartale': alt['quartale']}), neu)


class Neuabruf(unittest.TestCase):
    def test_regeln(self):
        alt = {'method': REAKTION_METHOD, 'usable': True, 'as_of': '2026-11-20T00:00:00+00:00', 'naechster_termin': '2027-02-17', 'quartale': [{'grund': None}]}
        self.assertFalse(termine_abrufen(alt, HEUTE))
        self.assertTrue(termine_abrufen({**alt, 'usable': False}, HEUTE), 'gescheiterter Abruf wird am nächsten Tag wiederholt')
        self.assertTrue(termine_abrufen(None, HEUTE)); self.assertTrue(termine_abrufen({**alt, 'method': 'x'}, HEUTE))
        self.assertTrue(termine_abrufen({**alt, 'as_of': '2026-10-01T00:00:00+00:00'}, HEUTE), 'älter als 30 Tage')
        self.assertTrue(termine_abrufen({**alt, 'naechster_termin': '2026-11-28'}, HEUTE), 'Termin vorbei')
        self.assertTrue(termine_abrufen({**alt, 'quartale': [{'grund': 'Kurs nach der Bekanntgabe fehlt noch'}]}, HEUTE))


    def test_kurz_vor_dem_termin_oefter(self):
        def f(termin, stand): return termin_nah({'as_of': stand + 'T00:00:00+00:00', 'naechster_termin': termin}, HEUTE)
        h = HEUTE.isoformat(); tage = lambda n: (HEUTE + dt.timedelta(days=n)).isoformat()
        self.assertTrue(f(tage(21), tage(-3))); self.assertTrue(f(h, tage(-3)))
        self.assertFalse(f(tage(22), tage(-3)), 'noch zu weit weg'); self.assertFalse(f(tage(5), tage(-2)), 'Stand noch frisch')
        self.assertFalse(f(tage(-1), tage(-3)), 'vergangene Termine regelt termine_abrufen')
        self.assertTrue(f(None, tage(-7))); self.assertFalse(f(None, tage(-6)))
        self.assertFalse(termin_nah(None, HEUTE)); self.assertFalse(f(tage(5), 'kaputt'))


class Abruf(unittest.TestCase):
    def test_importfehler_wird_nicht_verschluckt(self):
        class T:
            def __init__(self, e): self.e = e
            def get_earnings_dates(self, limit): raise self.e
        with self.assertRaises(ImportError):
            termin_tabelle(T(ImportError('Import lxml failed')))
        self.assertIsNone(termin_tabelle(T(RuntimeError('Yahoo 429'))), 'Quellenausfall bleibt offen mit Grund')

    def test_fehlendes_paket_erkannt(self):
        import importlib.util
        from unittest import mock
        with mock.patch.object(importlib.util, 'find_spec', return_value=None):
            self.assertEqual(fehlende_pakete(), ['lxml'])


if __name__ == '__main__':
    unittest.main()
