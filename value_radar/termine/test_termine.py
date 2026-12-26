"""Terminkalender (termine_v1, P77): Firmenmeldung, Yahoo, Widerspruch, Erwartung, Reaktionen."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import termine as T  # noqa: E402

HEUTE = dt.date(2026, 12, 26)
JETZT = dt.datetime(2026, 12, 26, 12, tzinfo=T.UTC)
BW = 'https://www.businesswire.com/news/home/1/en/x'


def z(titel, symbol='NYSE:PLD', url=BW, pub='2026-12-09T12:00:00+00:00'):
    return {'symbol': symbol, 'title': titel, 'url': url, 'publishedAt': pub}


def lies(titel, name='Prologis, Inc.', **k):
    m = T.meldung_lesen(z(titel, **k), name)
    return m and (m['datum'], m['art'])


def yahoo(termin='2027-01-20', stand='2026-12-20', **k):
    return {'method': T.REAKTION_METHODE, 'as_of': stand + 'T00:00:00+00:00', 'naechster_termin': termin, 'quartale': [], **k}


class Meldung(unittest.TestCase):
    def test_echte_ueberschriften(self):
        self.assertEqual(lies('Prologis to Announce Fourth Quarter 2026 Results on January 21, 2027'), ('2027-01-21', 'bericht'))
        self.assertEqual(lies('AT&T to Release Fourth-Quarter 2026 Earnings on Jan. 27', 'AT&T Inc.'), ('2027-01-27', 'bericht'), 'Jahr ergänzt')
        self.assertEqual(lies('T-Mobile to Host Q4 and Full Year 2026 Earnings Call on January 28, 2027', 'T-Mobile US, Inc.'), ('2027-01-28', 'telefonkonferenz'))
        self.assertEqual(lies('P&G to Webcast Discussion of Second Quarter FY 26/27 Earnings Results on January 22', 'Procter & Gamble Company (The)', symbol='NYSE:PG'), ('2027-01-22', 'telefonkonferenz'))
        self.assertEqual(lies('Constellation Brands to Report Third Quarter Fiscal 2027 Financial Results on January 6, 2027, After Market Close and Host Conference Call on January 7, 2027', 'Constellation Brands, Inc.'), ('2027-01-06', 'bericht'), 'Bericht vor Telefonkonferenz')
        self.assertEqual(lies('Lion Finance Group PLC (BGEO) to Announce Q4 Financial Results on 16 February 2027', 'Lion Finance Group PLC'), ('2027-02-16', 'bericht'))

    def test_fremde_firma(self):
        self.assertIsNone(lies('FedEx Freight to Report Earnings on January 28, 2027', 'FedEx Corporation', symbol='NYSE:FDX'))
        self.assertEqual(lies('FedEx Freight to Report Earnings on January 28, 2027', 'FedEx Freight Holding Company, Inc.', symbol='NYSE:FDXF'), ('2027-01-28', 'bericht'))
        self.assertIsNone(lies('ADP to Announce Q4 Results on January 27, 2027', 'Prologis, Inc.'))

    def test_quelle_und_datum(self):
        t = 'Prologis to Announce Fourth Quarter 2026 Results on January 21, 2027'
        for url in ('https://www.fool.com/x', 'http://www.businesswire.com/x', 'https://businesswire.com.example.org/x', None):
            self.assertIsNone(lies(t, url=url), url)
        self.assertIsNone(lies('Prologis to Announce Fourth Quarter 2026 Results'), 'ohne Datum')
        self.assertIsNone(lies('Prologis to Announce Fourth Quarter Results on January 23, 2027'), 'Samstag')
        self.assertIsNone(lies('Prologis to Announce Fourth Quarter Results on June 21, 2027'), 'über 120 Tage')
        self.assertIsNone(lies('Prologis to Announce Q4 Results on December 1, 2026'), 'vor der Meldung')
        self.assertIsNone(lies('Prologis to Announce Q4 Results on February 30, 2027'), 'kein Kalendertag')
        self.assertIsNone(lies('Prologis to Present at Conference on January 12, 2027'), 'keine Zahlen')
        self.assertIsNone(lies('Prologis to Announce Results on January 12, 2027'), 'Art der Ergebnisse unklar')
        self.assertIsNone(lies('Prologis to Report Phase 3 Results in Fiscal Q4 on January 12, 2027'), 'Studie')
        self.assertEqual(lies('Prologis to Broadcast Its Fourth Quarter Earnings Call on January 21, 2027'), ('2027-01-21', 'telefonkonferenz'))
        self.assertEqual(lies('Prologis to Report Results for the Quarter Ended December 31, 2026 on January 21, 2027'), ('2027-01-21', 'bericht'), 'Stichtag zählt nicht')
        self.assertIsNone(lies('Prologis to Host Earnings Calls on January 21, 2027 and January 22, 2027'), 'zwei Tage, mehrdeutig')

    def test_neueste_meldung_gilt(self):
        a = [z('Prologis to Announce Q4 Results on January 22, 2027', pub='2026-12-15T00:00:00Z'), z('Prologis to Announce Q4 Results on January 21, 2027')]
        self.assertEqual(T.meldungen(a, {'NYSE:PLD': 'Prologis, Inc.'})['NYSE:PLD']['datum'], '2027-01-22')
        self.assertEqual(T.meldungen(a, {'NYSE:X': 'Prologis, Inc.'}), {})


class Termin(unittest.TestCase):
    def m(self, d):
        return {'datum': d, 'art': 'bericht', 'quelle': {'url': BW}}

    def test_vorrang_und_ersatz(self):
        t = T.termin(self.m('2027-01-21'), yahoo(), HEUTE)
        self.assertEqual((t['datum'], t['status'], t['yahoo']['datum']), ('2027-01-21', 'bestaetigt', '2027-01-20'))
        t = T.termin(None, yahoo(), HEUTE); self.assertEqual((t['datum'], t['status'], t['quelle']), ('2027-01-20', 'geschaetzt', None))
        self.assertEqual(T.termin(self.m('2027-01-21'), None, HEUTE)['status'], 'bestaetigt')

    def test_offen_mit_grund(self):
        for r, text in ((None, 'nicht gespeichert'), (yahoo(method='x'), 'nicht gespeichert'), (yahoo(stand='2026-11-01'), 'älter als 45'), (yahoo(termin=None), 'keinen nächsten'), (yahoo('2026-12-20'), 'vorbei')):
            t = T.termin(None, r, HEUTE); self.assertIsNone(t['datum']); self.assertIn(text, t['grund'])
        self.assertEqual(T.termin(None, yahoo('2026-12-26'), HEUTE)['datum'], '2026-12-26', 'heute zählt noch')

    def test_widerspruch(self):
        t = T.termin(self.m('2027-03-15'), yahoo(), HEUTE); self.assertEqual((t['datum'], t['status']), ('2027-01-20', 'geschaetzt'), 'über 30 Tage auseinander')
        t = T.termin(self.m('2026-12-22'), yahoo('2027-01-05'), HEUTE); self.assertIsNone(t['datum']); self.assertIn('22.12.2026', t['grund'])
        self.assertEqual(T.termin(self.m('2026-12-09'), yahoo('2027-03-10'), HEUTE)['datum'], '2027-03-10', 'nächstes Quartal')


class Werte(unittest.TestCase):
    def k(self, **o):
        return {'method': T.KONSENS_METHODE, 'usable': True, 'currency': 'USD', 'as_of': '2026-12-26T00:00:00Z', 'periods': {'0q': {'quarter_end': '2026-12-31', 'eps_avg': 0.76, 'year_ago_eps': 1.46}}, **o}

    def test_erwartung(self):
        e = T.erwartung(self.k(), '2027-01-21', HEUTE); self.assertEqual((e['eps'], e['vorjahr'], e['waehrung']), (0.76, 1.46, 'USD'))
        for k in (None, self.k(method='x'), self.k(usable=False), self.k(currency=None), self.k(as_of='2026-12-18T00:00:00Z'), self.k(periods={'0q': {'quarter_end': '2026-12-31', 'eps_avg': None}})):
            self.assertIsNone(T.erwartung(k, '2027-01-21', HEUTE))
        self.assertIsNone(T.erwartung(self.k(), '2026-12-30', HEUTE), 'Bericht vor Quartalsende'); self.assertIsNone(T.erwartung(self.k(), '2027-06-01', HEUTE), 'anderes Quartal')

    def test_reaktionen_mischen_die_basis_nicht(self):
        a, b = {'reaktion': .05, 'gegen_markt': .04}, {'reaktion': -.02, 'gegen_markt': None}
        self.assertEqual(T.reaktionen({'quartale': [a, a]}), {'basis': 'markt', 'werte': [.04, .04]})
        self.assertEqual(T.reaktionen({'quartale': [a, b, {'reaktion': None}]}), {'basis': 'roh', 'werte': [.05, -.02]})
        self.assertEqual(T.reaktionen(None), {'basis': 'roh', 'werte': []})


class Lauf(unittest.TestCase):
    def test_datei_und_identitaet(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t); (d / 'fundamentals').mkdir(); (d / 'nachrichten_archiv').mkdir()
            (d / 'cf_universum.json').write_text(json.dumps({'kandidaten': [{'listing_symbol': 'NYSE:PLD', 'isin': 'US74340W1036', 'name': 'Prologis, Inc.'}, {'listing_symbol': 'NYSE:FDX', 'isin': 'x', 'name': 'FedEx'}]}))
            (d / 'fundamentals/NYSE_PLD.json').write_text(json.dumps({'symbol': 'NYSE:PLD', 'marktreaktion': yahoo()}))
            (d / 'fundamentals/NYSE_FDX.json').write_text(json.dumps({'symbol': 'NYSE:ANDERE', 'marktreaktion': yahoo()}))
            doc = T.main(d, JETZT); self.assertEqual(doc, json.loads((d / 'cf_termine.json').read_text()))
            self.assertEqual((doc['method'], doc['scoreContribution'], doc['zahlen']), ('termine_v1', 0, {'titel': 2, 'bestaetigt': 0, 'geschaetzt': 1, 'offen': 1}))
            self.assertIsNone(next(x for x in doc['titel'] if x['symbol'] == 'NYSE:FDX')['datum'], 'fremde Datei zählt nicht')
            for f in (d / 'fundamentals').iterdir():
                f.unlink()
            with self.assertRaises(SystemExit):
                T.main(d, JETZT)


if __name__ == '__main__':
    unittest.main()
