"""Regeln der Einstiegspunkte (einstiegspunkte_ki_v3, P111) ohne Netz und API."""
import contextlib
import datetime as dt
import io
import json
import shutil
import subprocess
import sys
import tempfile
import threading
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
    return {'art': 'geschaeft', 'titel': 'Azure-Wachstum', 'bedingung': 'Azure währungsbereinigt mindestens 49 % wächst',
            'warum': 'Die Firma erwartet 49 % bis 50 %.', 'zitat': Z1, 'zitat_warum': '', **o}


class Pruefung(unittest.TestCase):
    def grund(self, zeilen=(), **o):
        gut, weg = E.pruefen({'punkte': [punkt(**o)]}, TEXT, list(zeilen))
        self.assertEqual(len(gut) + len(weg), 1)
        return weg[0]['grund'] if weg else None

    def test_gueltig_mit_sprecher(self):
        gut, weg = E.pruefen({'punkte': [punkt(art='risiko', titel='Vertrag', bedingung='der Vertrag über die 120 Tage hinaus verlängert ist', warum='Er läuft sonst aus.', zitat=Z3), punkt()]}, TEXT, [])
        self.assertEqual([(p['art'], p['sprecher'], p['sprecherGeprueft']) for p in gut], [('geschaeft', 'Amy Hood', True), ('risiko', 'Satya Nadella', True)][::-1])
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
        gut, _ = E.pruefen({'punkte': [punkt(bedingung='sich der Foundry-Umsatz verdoppelt'), punkt()]}, TEXT, [])
        self.assertEqual([p['pruefbar'] for p in gut], ['ereignis', 'zahl'], 'bestimmt der Code')
        self.assertEqual(self.grund(bedingung='Azure weiterhin 49 % wächst'), 'Bedingung nicht eindeutig')
        self.assertIn('Kurs', self.grund(warum='Dann jetzt kaufen.'))
        self.assertEqual(self.grund(titel='x' * 61), 'zu lang')
        self.assertEqual(self.grund(art='sonst'), 'unvollständig')
        self.assertEqual(self.grund(warum=''), 'unvollständig')
        gut, weg = E.pruefen({'punkte': [punkt()] * 3}, TEXT, [])
        self.assertEqual((len(gut), weg[0]['grund']), (2, 'zu viele Kandidaten dieser Art'))
        self.assertEqual(self.grund(bedingung='Azure etwa 49 % wächst'), 'Bedingung nicht eindeutig')

    def test_vorsatz_entfaellt(self):
        gut, _ = E.pruefen({'punkte': [punkt(bedingung='Einsteigen, wenn Azure mindestens 49 % wächst.')]}, TEXT, [])
        self.assertEqual(gut[0]['bedingung'], 'Azure mindestens 49 % wächst')

    def test_satzzeichen_im_zitat(self):
        gut, _ = E.pruefen({'punkte': [punkt(zitat=Z1.replace('Azure, we', 'Azure we').rstrip('.'))]}, TEXT, [])
        self.assertEqual(gut[0]['zitat'], Z1, 'gezeigt wird der Wortlaut des Protokolls')
        self.assertIsNone(E.zitat_finden('we expect revenue growth of 4.9% to 50% in constant currency', E.bloecke(TEXT))[0])
        self.assertIsNone(E.zitat_finden('CapEx spend will be over 50 billion', E.bloecke(TEXT))[0], 'Währungszeichen fehlt')

    def test_zweites_zitat(self):
        w = 'Die Investitionen von über 50 Mrd. $ müssen sich lohnen.'
        self.assertIn('Begründung', self.grund(warum=w))
        self.assertIsNone(self.grund(warum=w, zitat_warum=Z2))
        self.assertIn('Begründung', self.grund(warum=w, zitat_warum=Z2.replace('over', 'around')), 'falsches zweites Zitat zählt nicht')
        self.assertIn('Bedingung', self.grund(bedingung='die Investitionen nicht über 50 Mrd. $ steigen', zitat_warum=Z2), 'Schwelle braucht das erste Zitat')

    def test_ausgeschriebene_betraege(self):
        q = E.zahlen('operating income JPY 3,900,000,000,000 and 1,000 million, 225,000 tons, 24% and 5', False)
        for t, ok in (('3,9 Billionen JPY', True), ('1 Mrd.', True), ('225.000 Tonnen', True), ('3,9 Mrd. JPY', False), ('24 Mio.', False), ('5 %', True)):
            self.assertEqual(E.zahlen_belegt(t, q), ok, t)

    def test_gegenpruefung(self):
        ja = {**{f: True for f in E.FRAGEN}, 'grund': ''}
        k = [{**punkt(), 'art': a, 'titel': t} for a, t in (('risiko', 'R'), ('geschaeft', 'A'), ('geschaeft', 'B'), ('ausblick', 'C'))]
        gut, weg = E.auswaehlen(k, {'urteile': [{**ja, 'nr': 1, 'richtung': False, 'grund': 'schlecht'}, {**ja, 'nr': 2}, {**ja, 'nr': 3}]})
        self.assertEqual([p['titel'] for p in gut], ['A'])
        self.assertEqual([w['grund'].split(':')[0] for w in weg], ['Gegenprüfung (richtung)', 'Reserve', 'Gegenprüfung (richtung, belegt, beantwortbar, offen, wichtig)'])
        self.assertEqual(E.auswaehlen(k, None)[0], [], 'ohne Urteil kein Punkt')
        self.assertEqual(E.auswaehlen(k[:1], {'urteile': [{**ja, 'nr': 1, 'offen': 'true'}]})[0], [])
        f = E.frage_pruefung('X', k[:1], [], 'LAGE')
        self.assertIn('LAGE', f)
        self.assertIn('nr="1"', f); self.assertNotIn('Operator', f)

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

    def test_stand(self):
        z = E.stand(CALL, JETZT.date())
        self.assertIn('Heute: 2026-12-30', z)
        self.assertIn('Nächster Bericht: 4. Quartal des Geschäftsjahres 2026, damit auch das ganze', z)
        self.assertIn('Nächster Bericht: 1. Quartal des Geschäftsjahres 2027, also noch nicht', E.stand({**CALL, 'quartal': 4}, JETZT.date()))
        self.assertIn(z, E.nachricht('X', 'T', [], z))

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
        self.punkte, self.tokens, self.stop, self.fragen, self.pruefungen, self.messages, self.schloss = punkte, tokens, stop, 0, 0, self, threading.Lock()

    def count_tokens(self, **_):
        return NS(input_tokens=self.tokens)

    def create(self, system, **_):
        with self.schloss:
            self.fragen += system == E.SYSTEM
            self.pruefungen += system == E.SYSTEM_PRUEFUNG
        d = {'punkte': self.punkte} if system == E.SYSTEM else {'urteile': [{'nr': i, **{f: True for f in E.FRAGEN}, 'grund': ''} for i in range(1, 7)]}
        return NS(stop_reason=self.stop, usage=NS(input_tokens=self.tokens, output_tokens=500), content=[NS(type='text', text=json.dumps(d))])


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
        n = len(P.FIRMEN) - 1
        self.assertEqual((c.fragen, c.pruefungen), (n, n))
        self.assertEqual((d['messung']['punkte'], d['messung']['ausgewertet'], d['messung']['ziel'], d['scoreContribution'], d['modell']), (n, n, False, 0, 'claude-sonnet-5-6'))
        self.assertAlmostEqual(d['usd'], n * 2 * 0.007, 5)
        self.assertIn('Keine Telefonkonferenz', d['titel'][-1]['offen'])
        self.assertEqual(sorted(p.name for p in self.d.rglob('*')), self.vorher)
        self.assertNotIn('word word', json.dumps(d), 'Protokolltext bleibt draußen')
        with contextlib.redirect_stdout(io.StringIO()):   # erfundene Testdaten nicht ins Protokoll des Laufs schreiben
            P.drucken(d)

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
        self.assertLess(c.fragen, len(P.FIRMEN) - 1)
        self.assertIn('Kostengrenze erreicht', {z['lauf']['stop'] for z in d['titel'] if z.get('lauf')})
        d = P.lauf(self.d, FakeClient([punkt()], stop='max_tokens'), self.roic(), JETZT)
        self.assertEqual(d['messung']['punkte'], 0)

    def test_ziel(self):
        x = {'kandidaten': 3, 'punkte': [{**punkt(), 'art': a} for a in E.ARTEN]}
        ohne = {**x, 'punkte': x['punkte'][:2]}
        t = [{'ticker': k, 'lauf': x} for k in P.FIRMEN]
        self.assertTrue(P.auswerten(t)['ziel'])
        self.assertTrue(P.auswerten(t[:8] + [{'lauf': ohne}, {}])['ziel'], '9 mit zwei Punkten, 8 mit Risiko')
        self.assertFalse(P.auswerten(t[:8] + [{}, {}])['ziel'])
        self.assertFalse(P.auswerten(t[:7] + [{'lauf': ohne}] * 3)['ziel'])
        self.assertEqual(len(set(P.FIRMEN)), 10)



class Name(unittest.TestCase):
    TAG = dt.date(2027, 1, 5)

    def test_falsche_firma_wird_erkannt(self):
        self.assertFalse(E.name_passt('CPT', 'Camden Property Trust', "Operator: Welcome to the Baytex Energy Corp Third Quarter 2026 Results Conference Call. Property values.", self.TAG))
        self.assertFalse(E.name_passt('X', 'American Energy Group', 'Welcome to the American Energy Group call.', self.TAG))   # nur allgemeine Wörter
        self.assertTrue(E.name_passt('CPT', 'Camden Property Trust', "Welcome to Camden's call.", self.TAG))
        self.assertTrue(E.name_passt('ORSTED.CO', 'Orsted', 'welcome to the Ørsted Q3 call', self.TAG))

    def test_spaete_nennung_zaehlt_erst_ab_drei(self):
        for n, soll in ((2, False), (3, True)):
            self.assertEqual(E.name_passt('X', 'Komatsu Ltd.', 'a ' * 2000 + 'Komatsu wins. ' * n, self.TAG), soll)

    def test_kurzname_laeuft_ab(self):
        t = "welcome to the Wabtec call"
        self.assertTrue(E.name_passt('WAB', 'Westinghouse Air Brake', t, self.TAG))
        self.assertFalse(E.name_passt('WAB', 'Westinghouse Air Brake', t, dt.date(2028, 1, 1)))
        self.assertFalse(E.name_passt('CPT', 'Camden Property Trust', t, self.TAG))


class Artefakt(unittest.TestCase):
    def test_weiterhin_mit_frist_ist_eindeutig(self):
        rein = lambda t: E.VAGE.search(E.WEITERHIN_FRIST.sub('', t))
        self.assertIsNone(rein('die Firma die Zulassung weiterhin spätestens im ersten Quartal erwartet'))
        self.assertIsNotNone(rein('die Firma die Zulassung weiterhin erwartet'))
        self.assertIsNotNone(rein('die Marge weiterhin spätestens dann deutlich steigt'))

    @unittest.skipUnless(shutil.which('node'), 'node fehlt')
    def test_nachpruefen_und_fragen(self):
        r = subprocess.run(['node', str(Path(__file__).resolve().parent / 'artefakt' / 'zusatz.test.mjs')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    @unittest.skipUnless(shutil.which('node'), 'node fehlt')
    def test_browser_prueft_wie_python(self):
        r = subprocess.run([sys.executable, '-B', str(Path(__file__).resolve().parent / 'artefakt' / 'vergleich.py')], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class Aktualisieren(unittest.TestCase):
    JETZT = dt.datetime(2027, 1, 30, 20, tzinfo=dt.timezone.utc)

    def lauf(self, antwort, stand='2027-01-30 06:00 UTC', calls=None, isin='I1'):
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'artefakt'))
        import aktualisieren as A
        with tempfile.TemporaryDirectory() as o:
            o = Path(o); d = o / 'daten'; (d / 'fundamentals').mkdir(parents=True)
            k = lambda t, i: {'ticker': t, 'listing_symbol': 'X:' + t, 'isin': i, 'currency': 'USD', 'name': 'Firma' + t.lower()}
            (d / 'cf_universum.json').write_text(json.dumps({'kandidaten': [k('AAA', isin), k('BBB', 'I2')]}))
            c = calls or {'AAA': ('2026-11-01', 2026, 3), 'BBB': ('2027-01-28', 2026, 4)}
            (d / 'cf_earnings.json').write_text(json.dumps({'stand': stand, 'calls': [{'ticker': t, 'datum': x, 'jahr': j, 'quartal': q} for t, (x, j, q) in c.items()]}))
            alt = {'titel': [{'t': 'AAA', 'l': 'X:AAA', 'i': 'I1', 'd': '2026-11-01', 'j': 2026, 'q': 3, 'p': 0, 's': 'alt'}, {'t': 'BBB', 'l': 'X:BBB', 'i': 'I2', 'd': '2026-10-28', 'j': 2026, 'q': 3, 'p': 1, 's': 'alt'}]}
            urls = []
            b = A.aktualisieren(d, alt, o / 'w', self.JETZT, lambda u: urls.append(u) or antwort(u), 0)
            f = o / 'w' / 'seite'
            return b, urls, {x.name: json.loads(x.read_text()) for x in f.iterdir()} if f.exists() else {}

    @staticmethod
    def gut(u):
        return json.dumps({'text': f"Willkommen bei Firma{u.split('%3A')[1][:3].lower()}. " * 900}), '200'

    def test_nur_neue_in_neues_paket(self):
        b, urls, f = self.lauf(self.gut)
        self.assertTrue(b['ok']); self.assertEqual(len(urls), 1); self.assertIn('BBB/2026/4', urls[0])
        self.assertEqual(sorted(f), ['protokolle-02.json', 'titel.json']); self.assertEqual(list(f['protokolle-02.json']), ['BBB'])
        t = {e['t']: e for e in f['titel.json']['titel']}
        self.assertEqual((t['AAA']['p'], t['AAA']['s'], t['BBB']['p']), (0, 'alt', 2)); self.assertEqual(b['entfernen'], ['protokolle-01.json'])

    def test_andere_isin_wird_neu_geladen(self):
        self.assertEqual(len(self.lauf(self.gut, isin='I9')[1]), 2)

    def test_abgelaufen_ohne_abruf(self):
        b, urls, f = self.lauf(self.gut, calls={'AAA': ('2026-10-01', 2026, 3), 'BBB': ('2026-10-28', 2026, 3)})
        self.assertEqual(urls, []); self.assertIn('älter als', f['titel.json']['titel'][0]['g']); self.assertTrue(b['ok'])

    def test_fehlendes_protokoll_und_falsche_firma(self):
        for a in (lambda u: ('{"error":"x"}', '404'), lambda u: (json.dumps({'text': 'Willkommen bei Anderswo. ' * 900}), '200')):
            b, _, f = self.lauf(a); t = f['titel.json']['titel'][1]
            self.assertIn('g', t); self.assertNotIn('p', t); self.assertFalse(b['ok'])   # 1 von 2 Titeln weg

    def test_abbruch(self):
        self.assertIn('abgebrochen', self.lauf(lambda u: ('', '403'))[0]['grund'])
        b, urls, _ = self.lauf(self.gut, stand='2027-01-20 06:00 UTC'); self.assertFalse(b['ok']); self.assertEqual(urls, [])


if __name__ == '__main__':
    unittest.main()
