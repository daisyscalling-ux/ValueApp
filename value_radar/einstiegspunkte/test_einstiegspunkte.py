"""Regeln der Einstiegspunkte (einstiegspunkte_ki_v1, P111) ohne Netz und API."""
import copy
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parent))
import einstiegspunkte as E  # noqa: E402
import probelauf as P  # noqa: E402

JETZT = dt.datetime(2026, 12, 30, 22, 0, tzinfo=dt.timezone.utc)
Z1 = 'In Azure, we expect revenue growth of 49% to 50% in constant currency with continued efficiency gains.'
Z2 = 'Next, capital expenditures. In Q2, we expect CapEx spend will be over $50 billion.'
Z3 = 'Our partnership was extended by 120 days while we continue to negotiate a new agreement.'
TEXT = '\n\n'.join(['Operator: Welcome to the call.', f'Amy Hood: Thank you. {Z1} {Z2}', f'Satya Nadella: {Z3}',
                    'Operator: The first question comes from the line of Karl.', 'Karl Keirstead: I think that your margin will fall to 40% over the next two years for sure.', 'Amy Hood: No.'])
KONSENS = {'method': 'consensus_quarter_0q_1q_v1', 'usable': True, 'currency': 'USD', 'as_of': '2026-12-30T19:00:00+00:00', 'last_quarter_end': '2026-09-30',
           'periods': {'0q': {'quarter_end': '2026-12-30', 'revenue_avg': 1021933090.0, 'year_ago_revenue': 725607000.0, 'eps_avg': 1.82994}, '+1q': {'quarter_end': '2027-03-31', 'revenue_avg': 867170230.0}}}
CALL = {'ticker': 'X', 'datum': '2026-10-29', 'jahr': 2026, 'quartal': 3}


def punkt(**o):
    return {'art': 'geschaeft', 'titel': 'Azure-Wachstum', 'bedingung': 'Azure währungsbereinigt mindestens 49 % wächst', 'pruefbar': 'zahl',
            'warum': 'Die Firma erwartet 49 % bis 50 %.', 'zitat': Z1, **o}


class Pruefung(unittest.TestCase):
    def grund(self, zeilen=(), **o):
        gut, weg = E.pruefen({'punkte': [punkt(**o)]}, TEXT, list(zeilen))
        self.assertEqual(len(gut) + len(weg), 1)
        return weg[0]['grund'] if weg else None

    def test_gueltig_mit_sprecher(self):
        gut, weg = E.pruefen({'punkte': [punkt(art='risiko', titel='Vertrag', bedingung='der Vertrag über die 120 Tage hinaus verlängert ist', pruefbar='ereignis', warum='Er läuft sonst aus.', zitat=Z3), punkt()]}, TEXT, [])
        self.assertEqual([(p['art'], p['sprecher'], p['sprecherGeprueft']) for p in gut], [('geschaeft', 'Amy Hood', True), ('risiko', 'Satya Nadella', True)])
        self.assertEqual(weg, [])

    def test_zitat(self):
        self.assertIn('nicht im Protokoll', self.grund(zitat=Z1.replace('49%', '48%')))
        self.assertIn('nicht im Protokoll', self.grund(zitat=Z1 + ' ... ' + Z3), 'zusammengesetzt')
        self.assertIn('nicht von der Firma', self.grund(bedingung='die Marge über 40 % bleibt', warum='Sie zählt.', zitat='I think that your margin will fall to 40% over the next two years for sure.'))
        self.assertIn('zu kurz', self.grund(zitat='In Azure, we expect'))
        ohne = 'Amy Hood: Hello.\n\nHans: Will your margin really fall to 40% over the next two years?'
        gut, weg = E.pruefen({'punkte': [punkt(bedingung='die Marge über 40 % bleibt', warum='Sie zählt.', zitat='Will your margin really fall to 40% over the next two years?')]}, ohne, [])
        self.assertEqual((gut, weg[0]['grund']), ([], 'Zitat ist eine Frage'))
        gut, _ = E.pruefen({'punkte': [punkt()]}, f'Amy Hood: {Z1}', [])
        self.assertFalse(gut[0]['sprecherGeprueft'], 'ohne Telefonist nicht bestimmbar und so markiert')

    def test_typografie_im_zitat(self):
        self.assertIsNone(self.grund(zitat=Z1.replace(' to ', '  to ').upper()))

    def test_zahlen(self):
        self.assertIn('nicht belegt', self.grund(bedingung='Azure mindestens 48 % wächst'))
        self.assertIn('nicht belegt', self.grund(warum='Zuletzt waren es 45 %.'))
        self.assertIn('nicht belegt', self.grund(bedingung='die Investitionen unter 50 Mio. $ bleiben', warum='Sie zählen.', zitat=Z2), 'falsche Einheit')
        self.assertIsNone(self.grund(bedingung='die Investitionen im 2. Quartal 2027 nicht über 50 Mrd. $ steigen', warum='Sie zählen.', zitat=Z2))
        z = E.schaetzungen(KONSENS, JETZT)
        self.assertIsNone(self.grund(z, art='ausblick', bedingung='der Umsatz mindestens 1,02 Mrd. $ laut Analysten erreicht', warum='Das Vorjahr lag bei 726 Mio. $.'))
        self.assertIn('nicht belegt', self.grund([], art='ausblick', bedingung='der Umsatz mindestens 1,02 Mrd. $ erreicht'))
        self.assertIn('nicht belegt', self.grund(z, bedingung='mindestens 30 Verträge kommen'), 'Tag im Quartalsende ist keine Zahl der Schätzung')

    def test_schwelle_wortlaut_laenge_art(self):
        self.assertEqual(self.grund(bedingung='Azure schneller wächst'), 'Schwelle fehlt')
        self.assertEqual(self.grund(bedingung='Azure weiterhin 49 % wächst'), 'Bedingung nicht eindeutig')
        self.assertIn('Kurs', self.grund(warum='Dann jetzt kaufen.'))
        self.assertEqual(self.grund(titel='x' * 61), 'zu lang')
        self.assertEqual(self.grund(art='sonst'), 'unvollständig')
        self.assertEqual(self.grund(warum=''), 'unvollständig')
        gut, weg = E.pruefen({'punkte': [punkt(), punkt()]}, TEXT, [])
        self.assertEqual((len(gut), weg[0]['grund']), (1, 'doppelte Art'))

    def test_zahlen_lesen(self):
        self.assertEqual(E.zahlen('$1.03 billion, up 38% to 1,200 and 20 basis points in Q4 FY27', False), [(1.03, 'G'), (38.0, '%'), (1200.0, ''), (20.0, 'bp')])
        self.assertEqual(E.zahlen('1,03 Mrd. $, 1.200 und 2027 im 4. Quartal, 40,8 %', True), [(1.03, 'G'), (1200.0, ''), (40.8, '%')])


class Quellen(unittest.TestCase):
    def test_schaetzungen(self):
        z = E.schaetzungen(KONSENS, JETZT)
        self.assertEqual(z[0], 'nächstes Quartal (Ende 2026-12-30): Umsatz 1,02 Mrd. USD, Vorjahr 726 Mio. USD, Gewinn je Aktie 1,83 USD')
        self.assertEqual(len(z), 2)
        for o in ({'as_of': '2026-12-20T00:00:00+00:00'}, {'as_of': '2027-01-02T00:00:00+00:00'}, {'usable': False}, {'method': 'x'}, {'currency': None}):
            self.assertEqual(E.schaetzungen({**KONSENS, **o}, JETZT), [])

    def test_call_grund(self):
        g = lambda c=CALL, p={'text': 'x' * 6000, 'datum': '2026-10-29'}, q=KONSENS: E.call_grund(c, p, q, JETZT.date())  # noqa: E731
        self.assertIsNone(g())
        self.assertIn('Keine Telefonkonferenz', g(None))
        self.assertIn('älter als 100', g({**CALL, 'datum': '2026-09-20'}))
        self.assertIn('Zukunft', g({**CALL, 'datum': '2027-01-20'}))
        self.assertIn('neueres Quartal', g(q={**KONSENS, 'last_quarter_end': '2026-11-30'}))
        self.assertIn('unvollständig', g(p={'text': 'kurz'}))
        self.assertIn('passt nicht', g(p={'text': 'x' * 6000, 'datum': '2026-07-29'}))


class FakeClient:
    def __init__(self, punkte, tokens=1000, stop='end_turn'):
        self.punkte, self.tokens, self.stop, self.fragen, self.messages = punkte, tokens, stop, 0, self

    def count_tokens(self, **_):
        return NS(input_tokens=self.tokens)

    def create(self, **_):
        self.fragen += 1
        return NS(stop_reason=self.stop, usage=NS(input_tokens=self.tokens, output_tokens=500), content=[NS(type='text', text=json.dumps({'punkte': self.punkte}))])


class Probe(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        (self.d / 'fundamentals').mkdir()
        (self.d / 'cf_universum.json').write_text(json.dumps({'kandidaten': [{'ticker': t, 'listing_symbol': f'B:{t}', 'isin': 'US1', 'currency': 'USD', 'name': t} for t in P.FIRMEN]}))
        (self.d / 'cf_earnings.json').write_text(json.dumps({'calls': [{**CALL, 'ticker': t} for t in P.FIRMEN[:-1]]}))
        self.vorher = sorted(p.name for p in self.d.rglob('*'))

    def roic(self, symbol='B:{}', isin='US1'):
        text = TEXT + '\n\nAmy Hood: ' + 'word ' * 1200
        return NS(aufloesen=lambda t: {'symbol': symbol.format(t), 'isin': isin}, transcript=lambda t, j, q: {'text': text, 'datum': CALL['datum']})

    def test_lauf_schreibt_nichts_und_zaehlt(self):
        c = FakeClient([punkt()])
        d = P.lauf(self.d, c, self.roic(), JETZT)
        self.assertEqual(c.fragen, 19 + len(P.ZWEIMAL))
        self.assertEqual((d['messung']['ausgewertet'], d['messung']['punkte'], d['messung']['ziel'], d['scoreContribution']), (19, 19, False, 0))
        self.assertIn('Keine Telefonkonferenz', d['titel'][-1]['offen'])
        self.assertEqual(sorted(p.name for p in self.d.rglob('*')), self.vorher)
        self.assertNotIn('word word', json.dumps(d), 'Protokolltext bleibt draußen')
        P.drucken(copy.deepcopy(d))

    def test_identitaet(self):
        for r in (self.roic(symbol='C:{}'), self.roic(isin='US2')):
            c = FakeClient([punkt()])
            d = P.lauf(self.d, c, r, JETZT)
            self.assertEqual((c.fragen, d['messung']['ausgewertet'], d['messung']['ziel']), (0, 0, False))
            self.assertIn('Identität verworfen', d['titel'][0]['offen'])

    def test_kostengrenze_und_abbruch(self):
        c = FakeClient([punkt()], tokens=80000)
        d = P.lauf(self.d, c, self.roic(), JETZT)
        self.assertLessEqual(d['usd'], P.PROBE_MAX_USD)
        self.assertLess(c.fragen, 19)
        self.assertEqual(FakeClient([]).fragen, 0)
        d = P.lauf(self.d, FakeClient([punkt()], stop='max_tokens'), self.roic(), JETZT)
        self.assertEqual(d['messung']['punkte'], 0)

    def test_ziel(self):
        p = [{**punkt(), 'art': a, 'titel': 'Nutzer Google Azure Investition China Marge'} for a in E.ARTEN]
        t = [{'ticker': k, 'laeufe': [{'punkte': p, 'verworfen': []}]} for k in P.FIRMEN]
        self.assertTrue(P.auswerten(t)['ziel'])
        self.assertFalse(P.auswerten(t[:17] + [{'ticker': k} for k in P.FIRMEN[17:]])['ziel'])


if __name__ == '__main__':
    unittest.main()
