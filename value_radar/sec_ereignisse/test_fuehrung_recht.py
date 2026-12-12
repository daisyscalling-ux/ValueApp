import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fuehrung_recht as F

JETZT = dt.datetime(2026, 12, 12, 8, tzinfo=dt.timezone.utc)
URL = 'https://www.sec.gov/Archives/edgar/data/1045810/{}/x.htm'


def m(datum, items, acc, form='8-K', **kw):
    return {'form': form, 'datum': datum, 'accession': acc, 'items': items, 'url': URL.format(acc.replace('-', '')), **kw}


ROW = {'listing_symbol': 'NASDAQ:NVDA', 'isin': 'US67066G1040', 'currency': 'USD', 'cik': '0001045810'}
IDENT = {'listing_symbol': 'NASDAQ:NVDA', 'isin': 'US67066G1040', 'currency': 'USD', 'cik': 1045810, 'sec_name': 'NVIDIA CORP'}


def sec(meldungen=(), frist=(), **kw):
    t = {'identity': IDENT, 'meldungen': list(meldungen), 'fristMeldungen': list(frist), 'erfasstAb': '2024-12-12'}
    return {'schema': 1, 'method': 'sec_8k_items_v1', 'textMethode': 'ceo_wechsel_text_v2',
            'generatedAt': '2026-12-12T06:00:00+00:00', 'titel': {'NASDAQ:NVDA': t}, **kw}


class Arten(unittest.TestCase):
    def test_punkte_je_art_juengstes_und_deckel(self):
        s = sec([m('2026-11-12', ['5.02'], '0001045810-26-000082', ceo=True, beleg='Mr. Huang resigned as Chief Executive Officer.'),
                 m('2026-07-02', ['5.02'], '0001045810-26-000060', ceo=True, beleg='Earlier CEO change.'),
                 m('2026-10-01', ['4.02', '9.01'], '0001045810-26-000070'),
                 m('2026-09-01', ['1.03'], '0001045810-26-000065'),
                 m('2026-08-01', ['4.01'], '0001045810-26-000062')],
                [{'form': 'NT 10-Q', 'datum': '2026-11-14', 'accession': '0001045810-26-000085', 'url': URL.format('000104581026000085')},
                 {'form': 'NT 10-K', 'datum': '2026-03-02', 'accession': '0001045810-26-000010', 'url': URL.format('000104581026000010')}])
        t = F.berechne([ROW], s, JETZT)['titel']['NASDAQ:NVDA']
        arten = [e['art'] for e in t['ereignisse']]
        self.assertEqual(sorted(arten), sorted(['ceo_wechsel', 'frist_quartalsbericht', 'bilanzkorrektur', 'insolvenz', 'pruefer_wechsel', 'frist_jahresbericht']))
        self.assertEqual(arten.count('ceo_wechsel'), 1, 'je Art nur das jüngste')
        self.assertEqual(next(e for e in t['ereignisse'] if e['art'] == 'ceo_wechsel')['datum'], '2026-11-12')
        self.assertEqual(t['punkte_ungedeckelt'], 3 + 6 + 10 + 10 + 3 + 8);self.assertEqual(t['punkte'], F.DECKEL)

    def test_ceo_nur_mit_beleg_und_offen_gezaehlt(self):
        s = sec([m('2026-11-12', ['5.02'], '0001045810-26-000082', ceo=True, beleg=' '),
                 m('2026-11-13', ['5.02'], '0001045810-26-000083', ceo=None),
                 m('2026-11-14', ['5.02'], '0001045810-26-000084', ceo=False)])
        t = F.berechne([ROW], s, JETZT)['titel']['NASDAQ:NVDA']
        self.assertEqual(t['ereignisse'], []);self.assertEqual(t['punkte'], 0);self.assertEqual(t['ceo_text_offen'], 1)

    def test_delisting_hinweis_zaehlt_nicht(self):
        t = F.berechne([ROW], sec([m('2026-11-01', ['3.01'], '0001045810-26-000080')]), JETZT)['titel']['NASDAQ:NVDA']
        self.assertEqual(t['ereignisse'][0]['punkte'], 0);self.assertIn('Börsenwechsel', t['ereignisse'][0]['hinweis']);self.assertEqual(t['punkte'], 0)

    def test_ablauf_zukunft_und_kaputte_meldungen(self):
        s = sec([m('2025-12-01', ['4.01'], '0001045810-25-000090'),                       # älter als 365 Tage
                 m('2025-01-10', ['4.02'], '0001045810-25-000005'),                       # innerhalb 730 Tage
                 m('2026-12-20', ['1.03'], '0001045810-26-000099'),                       # Zukunft
                 m('2026-11-01', ['1.03'], 'kaputt'),
                 {**m('2026-11-02', ['1.03'], '0001045810-26-000091'), 'url': 'https://example.com/x.htm'},
                 {**m('2026-11-03', ['1.03'], '0001045810-26-000092'), 'url': URL.replace('1045810', '999').format('000104581026000092')},
                 m('2026-11-04', ['1.03'], '0001045810-26-000093', form='10-Q')])
        t = F.berechne([ROW], s, JETZT)['titel']['NASDAQ:NVDA']
        self.assertEqual([(e['art'], e['bis']) for e in t['ereignisse']], [('bilanzkorrektur', '2027-01-10')])


class Quelle(unittest.TestCase):
    def test_ohne_quelle_offen_nicht_null(self):
        d = F.berechne([ROW, {'listing_symbol': 'XETR:SAP', 'isin': 'DE0007164600', 'currency': 'EUR'}], sec(), JETZT)
        self.assertEqual(d['titel']['XETR:SAP']['offen'], F.OHNE_QUELLE);self.assertNotIn('punkte', d['titel']['XETR:SAP'])
        self.assertEqual(d['lauf']['ohne_quelle'], 1);self.assertFalse(d['kalibriert']);self.assertEqual(d['deckel'], 25)

    def test_identitaet_isin_waehrung_cik(self):
        for feld, wert in (('isin', 'US0000000000'), ('currency', 'EUR'), ('cik', '999')):
            d = F.berechne([{**ROW, feld: wert}], sec(), JETZT)
            self.assertIn('Identität', d['titel']['NASDAQ:NVDA']['offen'], feld);self.assertEqual(d['lauf']['identitaet_verworfen'], 1)

    def test_quelle_alt_oder_falsche_methode(self):
        for kw in ({'generatedAt': '2026-12-08T00:00:00+00:00'}, {'method': 'sec_8k_items_v0'}, {'textMethode': 'ceo_wechsel_text_v1'}, {'generatedAt': 'x'}):
            d = F.berechne([ROW], sec(**kw), JETZT)
            self.assertIn('72 Stunden', d['titel']['NASDAQ:NVDA']['offen'], kw)

    def test_auslaendischer_emittent_grund_weitergegeben(self):
        s = sec();s['titel']['NASDAQ:NVDA'] = {'identity': IDENT, 'offen': 'Ausländischer Emittent (20-F/6-K): keine 8-K-Pflicht'}
        self.assertIn('Ausländischer', F.berechne([ROW], s, JETZT)['titel']['NASDAQ:NVDA']['offen'])


if __name__ == '__main__':
    unittest.main()
