"""Chancen und Risiken (chancen_risiken_v1): kuratierte Datei, Identität, Schlagzeilen-Zuordnung."""
import copy
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chancen_risiken as c

JETZT = dt.datetime(2026, 12, 24, 20, tzinfo=dt.timezone.utc)
IDEE = {'titel': 'KI macht Cyberangriffe stärker', 'these': 'Angreifer nutzen KI.', 'chance': 'Mehr Ausgaben.', 'risiko': 'Große Plattformen.', 'signale': ['Neuaufträge'], 'suche': 'cyber|AI'}
ROH = {'schema': 1, 'reviewed_on': '2026-12-24', 'review_expires': '2027-06-24', 'kennzeichnung': 'KI-Entwurf', 'scoreContribution': 0, 'ideen': {'cyber': IDEE},
       'titel': {'NASDAQ:PANW': {'isin': 'US6974351057', 'currency': 'USD', 'ideen': [['cyber', 'stark']]}}}
UNI = {'kandidaten': [{'listing_symbol': 'NASDAQ:PANW', 'isin': 'US6974351057', 'currency': 'USD', 'name': 'Palo Alto Networks, Inc.'}]}


def zeile(titel, symbol='NASDAQ:PANW', tage=1, **o):
    return {'art': 'u', 'symbol': symbol, 'title': titel, 'url': 'https://example.com/a', 'publisher': 'X', 'publishedAt': (JETZT - dt.timedelta(days=tage)).isoformat(), **o}


def treffer(*zeilen, uni=UNI, roh=ROH, stand=JETZT):
    d = c.baue(roh, uni, list(zeilen), stand, JETZT)
    return [n['title'] for n in d['titel'][uni['kandidaten'][0]['listing_symbol']]['ideen'][0]['nachrichten']]


class Datei(unittest.TestCase):
    def setUp(self):
        self.roh = json.loads(Path(__file__).with_name('ideen.json').read_text(encoding='utf8'))

    def test_echte_datei_gueltig(self):
        self.assertEqual(c.pruefe_ideen(self.roh), [])
        self.assertTrue(all(any(z[1] == 'stark' for z in t['ideen']) and len(t['ideen']) >= 2 for t in self.roh['titel'].values()))
        benutzt = {z[0] for t in self.roh['titel'].values() for z in t['ideen']}
        self.assertEqual(benutzt, set(self.roh['ideen']))

    def test_fehler_werden_gefunden(self):
        for pfad, wert, text in ((('ideen', 'cyber', 'risiko'), '', 'risiko'), (('ideen', 'cyber', 'signale'), [], 'signale'), (('ideen', 'cyber', 'suche'), 'cyber|(x)?', 'trifft alles'),
                                 (('ideen', 'cyber', 'suche'), '(', 'ungültig'), (('scoreContribution',), 1, 'Kopf'), (('review_expires',), None, 'review_expires'),
                                 (('titel', 'NASDAQ:PANW', 'ideen'), [['fehlt', 'stark']], 'Zuordnung'), (('titel', 'NASDAQ:PANW', 'ideen'), [['cyber', 'sehr']], 'Zuordnung'),
                                 (('titel', 'NASDAQ:PANW', 'ideen'), [['cyber', 'stark'], ['cyber', 'teilweise']], 'doppelte')):
            r = copy.deepcopy(ROH)
            o = r
            for p in pfad[:-1]:
                o = o[p]
            o[pfad[-1]] = wert
            self.assertTrue(any(text in f for f in c.pruefe_ideen(r)), (pfad, c.pruefe_ideen(r)))
            with self.assertRaises(SystemExit):
                c.baue(r, UNI, [], JETZT, JETZT)


class Identitaet(unittest.TestCase):
    def test_abweichung_bleibt_offen(self):
        for feld, wert, grund in (('isin', 'US0000000000', 'ISIN weicht ab'), ('isin', None, 'ISIN fehlt'), ('currency', 'EUR', 'Währung'), ('listing_symbol', 'NYSE:NEU', 'Noch keine Idee')):
            u = {'kandidaten': [{**UNI['kandidaten'][0], feld: wert}]}
            d = c.baue(ROH, u, [], JETZT, JETZT)
            t = d['titel'][u['kandidaten'][0]['listing_symbol']]
            self.assertIn(grund, t['offen'])
            self.assertEqual((t['ideen'], d['zahlen']['offen'], d['ideen']['cyber']['stark']), ([], 1, []))


class Nachrichten(unittest.TestCase):
    def test_treffer_braucht_firma_und_thema(self):
        self.assertEqual(treffer(zeile('Palo Alto Networks warns of cyber attacks')), ['Palo Alto Networks warns of cyber attacks'])
        for t in ('Cyber attacks rise worldwide', 'Palo Alto Networks names new CFO', 'A palo tree and cyber news'):
            self.assertEqual(treffer(zeile(t)), [], t)

    def test_kuerzel_nur_gross(self):
        self.assertEqual(treffer(zeile('PANW bets on AI')), ['PANW bets on AI'])
        self.assertEqual(treffer(zeile('Palo Alto Networks said ai')), [])

    def test_fremde_notierung_alt_zukunft_und_link(self):
        t = 'Palo Alto Networks cyber deal'
        self.assertEqual(treffer(zeile(t, 'NYSE:X')), [])
        self.assertEqual(treffer(zeile(t, tage=31)), [])
        self.assertEqual(treffer(zeile(t, tage=-1)), [])
        self.assertEqual(treffer(zeile(t, url='javascript:alert(1)')), [])
        self.assertEqual(treffer(zeile(t, art='m')), [])

    def test_kauftipps_und_routine_fallen_weg(self):
        for t in ('Should You Buy Palo Alto Networks for cyber growth?', 'Palo Alto Networks vs. Fortinet: cyber', 'Palo Alto Networks cyber: price target raised', 'Palo Alto Networks upgraded on cyber demand', 'Palo Alto Networks: Cyber Leader - Buy', 'Palo Alto Networks: cyber growth at a fair valuation',
                  'Shares Sold by Fund: Palo Alto Networks cyber', 'Palo Alto Networks plc (LSE:PANW) cyber demand'):
            self.assertEqual(treffer(zeile(t)), [], t)

    def test_eigener_name_zaehlt_nicht_als_thema(self):
        roh = copy.deepcopy(ROH); roh['ideen']['cyber']['suche'] = 'networks'
        self.assertEqual(treffer(zeile('Palo Alto Networks opens office'), roh=roh), [])

    def test_analyst_und_andere_firma(self):
        roh = copy.deepcopy(ROH); roh['titel'] = {'TSE:9984': {'isin': 'JP3436100006', 'currency': 'JPY', 'ideen': [['cyber', 'stark']]}}
        uni = {'kandidaten': [{'listing_symbol': 'TSE:9984', 'isin': 'JP3436100006', 'currency': 'JPY', 'name': 'SoftBank Group Corp.'}]}
        self.assertEqual(treffer(zeile('SoftBank Group invests in AI', 'TSE:9984'), roh=roh, uni=uni), ['SoftBank Group invests in AI'])
        self.assertEqual(treffer(zeile('SoftBank Corp. launches AI brand', 'TSE:9984'), roh=roh, uni=uni), [])
        self.assertEqual(treffer(zeile('Cyber spending rises, Palo Alto says')), [])

    def test_hoechstens_drei_neueste_ohne_doppelte(self):
        z = [zeile(f'Palo Alto Networks cyber {i}', tage=i) for i in range(1, 6)] + [zeile('PALO ALTO NETWORKS CYBER 1', tage=2)]
        self.assertEqual(treffer(*z), [f'Palo Alto Networks cyber {i}' for i in (1, 2, 3)])

    def test_altes_archiv_nur_ohne_schlagzeilen(self):
        z = zeile('Palo Alto Networks cyber deal')
        for stand in (None, JETZT - dt.timedelta(hours=73)):
            self.assertEqual(treffer(z, stand=stand), [])
            self.assertIn('Nachrichtenarchiv', c.baue(ROH, UNI, [z], stand, JETZT)['nachrichten']['offen'])



class Kuerzel(unittest.TestCase):
    def test_mehrdeutige_kuerzel(self):
        for k, name, titel, ok in (('NYSE:LNG', 'Cheniere Energy, Inc.', 'Venture Global and PTT Announce 20-Year LNG Agreement', False), ('NYSE:LNG', 'Cheniere Energy, Inc.', 'Cheniere signs LNG deal', True),
                                   ('NASDAQ:PTC', 'PTC Inc.', 'PTC Therapeutics wins approval', False), ('NASDAQ:PTC', 'PTC Inc.', 'PTC wins contract', True), ('NYSE:GE', 'GE Aerospace', 'GE HealthCare launches scanner', False)):
            self.assertEqual(c.brauchbar(zeile(titel, k), k, name), ok, titel)


if __name__ == '__main__':
    unittest.main()
