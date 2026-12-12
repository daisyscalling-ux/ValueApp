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


def klassen(eintraege, **kw):
    """Textklassen-Datei (item_text_v3); eintraege: accession -> Felder je Item."""
    me = {a: {'methode': 'item_text_v3', 'url': URL.format(a.replace('-', '')), **e} for a, e in eintraege.items()}
    return {'schema': 1, 'method': 'item_text_v3', 'generatedAt': '2026-12-12T06:30:00+00:00', 'scoreContribution': 0,
            'quelle': {'method': 'sec_8k_items_v1'}, 'meldungen': me, **kw}


class KlassenV2(unittest.TestCase):
    A1, A2, A3 = '0001045810-26-000080', '0001045810-26-000081', '0001045810-26-000082'

    def lauf(self, meld, kl):
        return F.berechne([ROW], sec(meld), JETZT, None, kl)

    def test_301_regelverstoss_6_sonst_0(self):
        t = self.lauf([m('2026-11-01', ['3.01'], self.A1)],
                      klassen({self.A1: {'3.01': {'klasse': 'regelverstoss', 'beleg': 'The Company is not in compliance with Rule 5250(c)(1).'}}}))
        e = t['titel']['NASDAQ:NVDA']['ereignisse'][0]
        self.assertEqual((e['art'], e['punkte'], e['klasse']), ('boersenregel_verstoss', 6, 'regelverstoss'))
        self.assertIn('not in compliance', e['klassenBeleg'])
        for kl, wort in (('boersenwechsel', 'freiwilliger'), ('uebernahme', 'Übernahme'), ('compliance_zurueck', 'wieder erfüllt'), (None, 'nicht eindeutig')):
            e = self.lauf([m('2026-11-01', ['3.01'], self.A1)], klassen({self.A1: {'3.01': {'klasse': kl, 'beleg': 'x'}}}))['titel']['NASDAQ:NVDA']['ereignisse'][0]
            self.assertEqual((e['art'], e['punkte']), ('delisting_hinweis', 0))
            self.assertIn(wort, e['hinweis'])

    def test_301_regelverstoss_ohne_beleg_zaehlt_nicht(self):
        e = self.lauf([m('2026-11-01', ['3.01'], self.A1)], klassen({self.A1: {'3.01': {'klasse': 'regelverstoss', 'beleg': None}}}))['titel']['NASDAQ:NVDA']['ereignisse'][0]
        self.assertEqual(e['punkte'], 0)

    def test_401_befund_ohne_unklar(self):
        f = lambda kl: self.lauf([m('2026-08-01', ['4.01'], self.A1)], klassen({self.A1: {'4.01': kl}}))['titel']['NASDAQ:NVDA']['ereignisse'][0]
        e = f({'klasse': 'mit_befund', 'befund': ['kontrollschwaeche'], 'beleg': 'disclosed a material weakness'})
        self.assertEqual((e['art'], e['punkte'], e['befund']), ('pruefer_befund', 6, ['kontrollschwaeche']))
        e = f({'klasse': 'ohne_befund', 'befund': [], 'beleg': 'there were no disagreements'})
        self.assertEqual((e['art'], e['punkte']), ('pruefer_ohne_befund', 1))
        self.assertEqual((f({'klasse': None, 'befund': []})['art'], f({'klasse': None})['punkte']), ('pruefer_wechsel', 3))
        self.assertEqual(f({'klasse': 'mit_befund', 'befund': ['erfunden'], 'beleg': 'x'})['punkte'], 3)

    def test_gruppe_nur_hoechste(self):
        meld = [m('2026-02-01', ['4.01'], self.A1), m('2026-06-01', ['4.01'], self.A2)]
        kl = klassen({self.A1: {'4.01': {'klasse': 'mit_befund', 'befund': ['kontrollschwaeche'], 'beleg': 'material weakness'}},
                      self.A2: {'4.01': {'klasse': 'ohne_befund', 'befund': [], 'beleg': 'no disagreements'}}})
        t = self.lauf(meld, kl)['titel']['NASDAQ:NVDA']
        self.assertEqual([e['art'] for e in t['ereignisse']], ['pruefer_befund'])
        self.assertEqual(t['punkte'], 6)

    def test_cfo_nur_hinweis(self):
        meld = [m('2026-11-01', ['5.02'], self.A1, ceo=False)]
        kl = klassen({self.A1: {'5.02': {'cfo': True, 'cfoBeleg': 'Jane Doe resigned as Chief Financial Officer.'}}})
        t = self.lauf(meld, kl)['titel']['NASDAQ:NVDA']
        self.assertEqual([(e['art'], e['punkte']) for e in t['ereignisse']], [('cfo_wechsel', 0)])
        self.assertIn('CFO', t['ereignisse'][0]['hinweis'])

    def test_klassen_veraltet_oder_fremde_url_v1_wertung(self):
        meld = [m('2026-11-01', ['3.01'], self.A1), m('2026-08-01', ['4.01'], self.A2)]
        inhalt = {self.A1: {'3.01': {'klasse': 'regelverstoss', 'beleg': 'not in compliance'}},
                  self.A2: {'4.01': {'klasse': 'mit_befund', 'befund': ['kontrollschwaeche'], 'beleg': 'material weakness'}}}
        for kl in (klassen(inhalt, generatedAt='2026-12-08T00:00:00+00:00'), klassen(inhalt, method='item_text_v2'),
                   klassen(inhalt, scoreContribution=1), None):
            r = self.lauf(meld, kl)
            self.assertFalse(r['klassen']['gueltig'])
            self.assertEqual(sorted((e['art'], e['punkte']) for e in r['titel']['NASDAQ:NVDA']['ereignisse']),
                             [('delisting_hinweis', 0), ('pruefer_wechsel', 3)])
        kl = klassen(inhalt)
        kl['meldungen'][self.A1]['url'] = 'https://www.sec.gov/Archives/edgar/data/999/x.htm'
        arten = {e['art'] for e in self.lauf(meld, kl)['titel']['NASDAQ:NVDA']['ereignisse']}
        self.assertEqual(arten, {'delisting_hinweis', 'pruefer_befund'})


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
        self.assertEqual(t['ereignisse'][0]['punkte'], 0);self.assertIn('Textklassen fehlen', t['ereignisse'][0]['hinweis']);self.assertEqual(t['punkte'], 0)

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
