"""Tests Story Baustein 1 (story_beschreibung_v1, story_ki_v1). Ohne Netz und ohne API."""
import datetime as dt
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import beschreibung as B

JETZT = dt.datetime(2026, 12, 9, 12, tzinfo=dt.timezone.utc)
TEXT = ('Tapestry, Inc. provides luxury accessories and branded lifestyle products in the United States, Greater China, Japan and '
        'internationally. It operates in two segments, Coach and Kate Spade. The company sells through 1,350 directly operated stores, '
        'e-commerce sites and wholesale customers. Tapestry, Inc. was founded in 1941 and is headquartered in New York, New York.')
KAND = {'listing_symbol': 'NYSE:TPR', 'ticker': 'TPR', 'isin': 'US8760301072', 'currency': 'USD', 'name': 'Tapestry, Inc.', 'kauf_urteil': 'kauf', 'composite': 75}


def aufl(sym='NYSE:TPR', isin='US8760301072'):
    return lambda t: {'symbol': sym, 'isin': isin}


def prof(text=TEXT):
    return lambda t: {'description': text, 'website': 'https://www.tapestry.com', 'ceo': 'Joanne Crevoiserat', 'number_of_employees': 18600}


GUT = {'kurz': 'Tapestry verkauft Luxus-Accessoires und Lifestyle-Produkte unter den Marken Coach und Kate Spade.',
       'geschaeft': 'Zwei Segmente, Coach und Kate Spade. Verkauf über rund 1.350 eigene Läden, Online-Shops und Großhandel.',
       'angebot': ['Coach', 'Kate Spade'], 'kunden_regionen': 'USA, Greater China, Japan und international.',
       'besonderheiten': ['Laut Firma 1941 gegründet, Sitz in New York.']}


class Quelle(unittest.TestCase):
    def test_gueltig(self):
        e = B.quelle_holen(KAND, aufl(), prof(), JETZT)
        self.assertEqual(e['original'], TEXT)
        self.assertEqual(e['quelle']['sha256'], B.sha(TEXT))
        self.assertEqual(e['quelle']['endpunkt'], 'company/profile/NYSE:TPR')
        self.assertEqual(e['profil']['mitarbeiter'], 18600)

    def test_identitaet(self):
        self.assertIn('ROIC-Notierung', B.quelle_holen(KAND, aufl(sym='LSE:TPR'), prof(), JETZT)['offen'])
        e = B.quelle_holen(KAND, aufl(isin='US0000000000'), prof(), JETZT)
        self.assertIn('ISIN', e['offen'])
        self.assertEqual(e['roic_isin'], 'US0000000000')
        self.assertNotIn('original', e)
        self.assertIn('nicht eindeutig', B.quelle_holen(KAND, lambda t: None, prof(), JETZT)['offen'])

    def test_hinterlegungsschein(self):
        bp = {'listing_symbol': 'NYSE:BP', 'ticker': 'BP', 'isin': 'GB0007980591', 'currency': 'USD', 'name': 'BP PLC', 'security_type': 'dr'}
        tag = dt.datetime(2026, 12, 24, tzinfo=dt.timezone.utc)
        gut = aufl('NYSE:BP', 'US0556221044')
        e = B.quelle_holen(bp, gut, prof(), tag)
        self.assertEqual((e['original'], e['identity']['isin'], e['hinterlegungsschein']['isin'], e['hinterlegungsschein']['art']), (TEXT, 'GB0007980591', 'US0556221044', 'ADR'))
        self.assertNotIn('hinterlegungsschein', B.quelle_holen(KAND, aufl(), prof(), JETZT))
        for k, a, t in [(bp, aufl('NYSE:BP', 'US37733W2044'), tag), ({**bp, 'security_type': 'stock'}, gut, tag), ({**bp, 'currency': 'EUR'}, gut, tag),
                        ({**bp, 'isin': 'GB00BN7SWP63'}, gut, tag), (bp, gut, dt.datetime(2027, 6, 24, tzinfo=dt.timezone.utc))]:
            self.assertIn('ISIN weicht ab', B.quelle_holen(k, a, prof(), t)['offen'])

    def test_kurz_oder_fehlend(self):
        self.assertIn('Keine Firmenbeschreibung', B.quelle_holen(KAND, aufl(), prof('Tapestry makes bags.'), JETZT)['offen'])
        self.assertEqual(len(B.quelle_holen(KAND, aufl(), prof(TEXT * 20), JETZT)['original']), B.ORIGINAL_MAX)

    def test_website_nur_http(self):
        e = B.quelle_holen(KAND, aufl(), lambda t: {'description': TEXT, 'website': 'javascript:alert(1)'}, JETZT)
        self.assertIsNone(e['profil']['website'])

    def test_alte_zusammenfassung_nur_bei_gleicher_pruefsumme(self):
        alt = {'NYSE:TPR': {'zusammenfassung': GUT, 'ki': {'method': B.KI_METHOD, 'quelle_sha256': B.sha(TEXT)}}}
        t, _ = B.quellen([KAND], aufl(), prof(), JETZT, alt)
        self.assertEqual(t['NYSE:TPR']['zusammenfassung'], GUT)
        t, _ = B.quellen([KAND], aufl(), prof(TEXT + ' New sentence here.'), JETZT, alt)
        self.assertNotIn('zusammenfassung', t['NYSE:TPR'], 'geänderter Text: neu zusammenfassen')

    def test_abruffehler_behaelt_letzte_fassung(self):
        alt = {'NYSE:TPR': {'identity': {'listing_symbol': 'NYSE:TPR'}, 'original': TEXT, 'quelle': {'sha256': B.sha(TEXT)}}}

        def kaputt(t):
            raise OSError('x')
        t, z = B.quellen([KAND], aufl(), kaputt, JETZT, alt)
        self.assertEqual(t['NYSE:TPR']['original'], TEXT)
        self.assertEqual(z['fehler'], 1)
        t, _ = B.quellen([KAND], aufl(), kaputt, JETZT, {})
        self.assertEqual(t['NYSE:TPR']['offen'], 'ROIC-Abruf fehlgeschlagen')

    def test_reihenfolge(self):
        k = [{'listing_symbol': 'A', 'kauf_urteil': 'meiden', 'composite': 90}, {'listing_symbol': 'B', 'kauf_urteil': 'kauf', 'composite': 10},
             {'listing_symbol': 'C', 'kauf_urteil': 'beobachten', 'composite': 50}]
        self.assertEqual([x['listing_symbol'] for x in B.reihenfolge(k)], ['B', 'C', 'A'])


class Pruefung(unittest.TestCase):
    def test_zahlen(self):
        self.assertEqual(B.zahlen('1,350 und 1.350 und 2,5'), ['1350', '1350', '25'])
        self.assertTrue(B.zahlen_belegt('rund 1.350 Läden seit 1941', TEXT))
        self.assertFalse(B.zahlen_belegt('rund 1.400 Läden', TEXT), 'erfundene Zahl')

    def test_gut(self):
        z, v = B.pruefe_zusammenfassung(GUT, TEXT)
        self.assertEqual(v, 0)
        self.assertEqual(z['angebot'], ['Coach', 'Kate Spade'])

    def test_felder_verworfen(self):
        schlecht = {**GUT, 'geschaeft': 'Umsatz 6,7 Mrd. Dollar.', 'angebot': ['Coach', 'Michael Kors', 'coach'],
                    'besonderheiten': ['Laut Firma Marktführer mit 40 % Anteil.', 'Laut Firma seit 1941.']}
        z, v = B.pruefe_zusammenfassung(schlecht, TEXT)
        self.assertEqual(z['geschaeft'], '', 'erfundener Umsatz')
        self.assertEqual(z['angebot'], ['Coach'], 'fremde Marke und Doppel verworfen')
        self.assertEqual(z['besonderheiten'], ['Laut Firma seit 1941.'])
        self.assertEqual(v, 4)

    def test_kurz_pflicht(self):
        self.assertIsNone(B.pruefe_zusammenfassung({**GUT, 'kurz': ''}, TEXT)[0])
        self.assertIsNone(B.pruefe_zusammenfassung({**GUT, 'kurz': 'Seit 1999 Marktführer.'}, TEXT)[0])

    def test_laengen(self):
        z, _ = B.pruefe_zusammenfassung({**GUT, 'geschaeft': 'x' * 5000}, TEXT)
        self.assertEqual(len(z['geschaeft']), B.LAENGEN['geschaeft'])


class Client:
    def __init__(self, antworten, tokens=3000, stop='end_turn'):
        self.antworten, self.aufrufe, self.tokens, self.stop = list(antworten), [], tokens, stop
        self.messages = types.SimpleNamespace(count_tokens=self._count, create=self._create)

    def _count(self, **k):
        return types.SimpleNamespace(input_tokens=self.tokens)

    def _create(self, **k):
        self.aufrufe.append(k)
        text = json.dumps(self.antworten.pop(0))
        return types.SimpleNamespace(stop_reason=self.stop, usage=types.SimpleNamespace(input_tokens=self.tokens, output_tokens=2000),
                                     content=[types.SimpleNamespace(type='text', text=text)])


class Ki(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.kosten = Path(self.tmp.name) / 'ki_kosten.json'
        self.titel, _ = B.quellen([KAND, {**KAND, 'listing_symbol': 'NYSE:X', 'ticker': 'X'}], lambda t: {'symbol': 'NYSE:' + t, 'isin': None},
                                  prof(), JETZT, {})

    def tearDown(self):
        self.tmp.cleanup()

    def test_zusammenfassen_und_fremde_id(self):
        c = Client([{'firmen': [{'id': 'f1', **GUT}, {'id': 'f9', **GUT}]}])
        z = B.ki_ergaenzen(self.titel, ['NYSE:TPR', 'NYSE:X'], c, self.kosten, JETZT)
        self.assertEqual(z['zusammengefasst'], 1)
        self.assertEqual(z['verworfen_firmen'], 1)
        self.assertEqual(z['ausstehend'], 1, 'f2 fehlt in der Antwort')
        e = self.titel['NYSE:TPR']
        self.assertEqual(e['ki']['quelle_sha256'], e['quelle']['sha256'])
        self.assertIn('Tapestry, Inc.', c.aufrufe[0]['messages'][0]['content'])
        self.assertGreater(json.loads(self.kosten.read_text())['monate']['2026-12']['funktionen']['story_beschreibung']['usd'], 0)

    def test_budget(self):
        c = Client([], tokens=10_000_000)
        z = B.ki_ergaenzen(self.titel, ['NYSE:TPR', 'NYSE:X'], c, self.kosten, JETZT)
        self.assertIn('Monatsbudget', z['grund'])
        self.assertEqual(c.aufrufe, [])

    def test_zeitgrenze(self):
        zeiten = iter([0, B.KI_ZEIT_MAX_S + 1])
        c = Client([])
        z = B.ki_ergaenzen(self.titel, ['NYSE:TPR', 'NYSE:X'], c, self.kosten, JETZT, uhr=lambda: next(zeiten))
        self.assertIn('Zeitgrenze', z['grund'])
        self.assertEqual(c.aufrufe, [])

    def test_unvollstaendig(self):
        c = Client([{'firmen': [{'id': 'f1', **GUT}]}], stop='max_tokens')
        z = B.ki_ergaenzen(self.titel, ['NYSE:TPR', 'NYSE:X'], c, self.kosten, JETZT)
        self.assertEqual(z['zusammengefasst'], 0)
        self.assertIn('unvollständig', z['grund'])

    def test_dokument(self):
        d = B.dokument({**self.titel, 'NYSE:Y': {'identity': {}, 'offen': 'Identität verworfen: ROIC-Notierung LSE:Y statt NYSE:Y'}}, {}, JETZT)
        self.assertEqual(d['scoreContribution'], 0)
        self.assertEqual(d['messung']['mit_beschreibung'], 2)
        self.assertEqual(d['messung']['offen_gruende'], {'Identität verworfen: ROIC-Notierung weicht ab': 1})


if __name__ == '__main__':
    unittest.main()
