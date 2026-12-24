"""Tests Vorwärtstest des Risikoscores (risiko_vorwaerts_v1): Prüfung der Zeilen, Stand, Schreiben, Lesen."""
import datetime as dt
import gzip
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import risiko_vorwaerts as R  # noqa: E402

JETZT = dt.datetime(2026, 12, 21, 22, 0, tzinfo=dt.timezone.utc)


def row(**kw):
    return {'ticker': 'MU', 'listing_symbol': 'NASDAQ:MU', 'isin': 'US5951121038', 'currency': 'USD', 'security_type': 'stock',
            'share_class': None, 'price': 806.37, **kw}


def rv(**kw):
    b = {k: {'score': 20, 'filled': 15} for k in R.BLOECKE}
    return {'method': R.METHOD, 'listing': 'NASDAQ:MU', 'version':'0.18', 'profile': 'corporate', 'score': 40, 'baseScore': 40,
            'surcharge': 0, 'coverage': 90, 'blocks': b, 'eventPoints': 0, 'governancePoints': 0, 'vol': 89.5, 'observations': 1253,
            'historyRetrievedAt': '2026-12-20T22:39:14.910Z', 'marketProxy': 'SPY', 'peerHistories': 5, 'peerRows': 5,
            'coverageGeneratedAt': '2026-12-21T04:24:01.872Z', 'offen': [], **kw}


class Zeile(unittest.TestCase):
    def test_gueltig(self):
        z, g = R.zeile_pruefen(row(), rv())
        self.assertIsNone(g)
        self.assertEqual(z['score'], 40)
        self.assertEqual(z['inputIdentity'], {'listing_symbol': 'NASDAQ:MU', 'isin': 'US5951121038', 'currency': 'USD',
                                              'security_type': 'stock', 'share_class': None})
        self.assertEqual(set(z['bloecke']), set(R.BLOECKE))

    def test_offener_score_bleibt_offen(self):
        z, g = R.zeile_pruefen(row(), rv(score=None, baseScore=None, coverage=0, offen=['Kurshistorie nicht vorbereitet']))
        self.assertIsNone(g)
        self.assertIsNone(z['score'])
        self.assertEqual(z['offen'], ['Kurshistorie nicht vorbereitet'])

    def test_abgelehnt(self):
        b = rv()['blocks']
        faelle = [
            (row(listing_symbol=None), rv(), 'Notierung ungültig'),
            (row(listing_symbol='MU'), rv(), 'Notierung ungültig'),
            (row(), None, 'Kein Ergebnis des Risikoscores'),
            (row(), {'error': 'kaputt'}, 'Fehler: kaputt'),
            (row(), rv(method='risiko_vorwaerts_v0'), 'Methode unbekannt'),
            (row(), rv(listing='NYSE:MU'), 'Notierung des Ergebnisses weicht ab'),
            (row(), rv(score=101), 'Score außerhalb 0–100'),
            (row(), rv(score=-1), 'Score außerhalb 0–100'),
            (row(), rv(score=float('nan')), 'Score außerhalb 0–100'),
            (row(), rv(score=True), 'Score außerhalb 0–100'),
            (row(), rv(coverage=None), 'Befüllung außerhalb 0–100'),
            (row(), rv(coverage=120), 'Befüllung außerhalb 0–100'),
            (row(), rv(blocks={k: v for k, v in b.items() if k != 'Umfeldstress'}), 'Blöcke unvollständig'),
            (row(), rv(blocks={**b, 'Umfeldstress': {'score': 150, 'filled': 15}}), 'Blockwert außerhalb des Bereichs'),
            (row(), rv(blocks={**b, 'Umfeldstress': {'score': 10, 'filled': None}}), 'Blockwert außerhalb des Bereichs'),
        ]
        for r, x, grund in faelle:
            with self.subTest(grund=grund, x=str(x)[:60]):
                self.assertEqual(R.zeile_pruefen(r, x), (None, grund))

    def test_ungueltiger_kurs_bleibt_offen(self):
        for kurs in (None, 0, -3, float('inf'), 'x'):
            z, _ = R.zeile_pruefen(row(price=kurs), rv())
            self.assertIsNone(z['kurs'])


class Stand(unittest.TestCase):
    def test_stand_und_doppelte_notierung(self):
        rows = [row(), row(ticker='B', listing_symbol='NYSE:B'), row(ticker='C', listing_symbol='NYSE:B'), row(ticker='D', listing_symbol=None),
                row(ticker='E', listing_symbol='NYSE:E')]
        erg = {'MU': {'risiko_vorwaerts': rv()}, 'B': {'risiko_vorwaerts': rv(listing='NYSE:B')}, 'C': {'risiko_vorwaerts': rv(listing='NYSE:B')},
               'D': {'risiko_vorwaerts': rv()}, 'E': {'scanner_method': 'x'}}
        s = R.stand_bauen(rows, erg, JETZT, 'abc')
        self.assertEqual(list(s['zeilen']), ['NASDAQ:MU'])   # NYSE:B doppelt: beide verworfen, nicht eine gewählt
        self.assertEqual(s['zusammenfassung']['abgelehnt'], {'Notierung doppelt': 1, 'Notierung ungültig': 1})
        self.assertEqual((s['kalibriert'], s['scoreContribution'], s['ziel']['horizont_handelstage'], s['ziel']['schwelle']), (False, 0, 63, 0.20))
        self.assertEqual(s['erstellt'], JETZT.isoformat())

    def test_kein_ergebnis(self):
        s = R.stand_bauen([row()], None, JETZT)
        self.assertEqual((s['zusammenfassung']['titel'], s['zusammenfassung']['befuellung_median']), (0, None))

    def test_schreiben_behaelt_ersten_tagesstand_und_lesen_prueft(self):
        with tempfile.TemporaryDirectory() as d:
            s = R.stand_bauen([row()], {'MU': {'risiko_vorwaerts': rv()}}, JETZT)
            a = R.schreiben(d, s)
            self.assertEqual((a['zustand'], a['datei'], a['mit_score']), ('geschrieben', '2026-12-21.json.gz', 1))
            s2 = R.stand_bauen([row()], {'MU': {'risiko_vorwaerts': rv(score=99)}}, JETZT + dt.timedelta(hours=1))
            self.assertEqual(R.schreiben(d, s2)['zustand'], 'erster_tagesstand_behalten')
            gelesen = R.lesen(Path(d) / '2026-12-21.json.gz')
            self.assertEqual(gelesen['zeilen']['NASDAQ:MU']['score'], 40)
            # gleicher Inhalt ergibt dieselbe Datei (mtime 0, sortierte Schlüssel)
            with tempfile.TemporaryDirectory() as d2:
                self.assertEqual(R.schreiben(d2, s)['sha256'], a['sha256'])
            falsch = Path(d) / 'falsch.json.gz'
            falsch.write_bytes(gzip.compress(json.dumps({**s, 'method': 'anders'}).encode()))
            self.assertIsNone(R.lesen(falsch))
            (Path(d) / 'kaputt.json.gz').write_bytes(b'kein gzip')
            self.assertIsNone(R.lesen(Path(d) / 'kaputt.json.gz'))


class Messreihe(unittest.TestCase):
    """P54 (23.12.2026): Stände vor Konstrukt 0.18 zählen nicht, bleiben aber lesbar."""
    def stand(self, *versionen):
        return {'erstellt': '2026-12-25T04:00:00+00:00', 'zeilen': {f'X:{i}': {'version': v} for i, v in enumerate(versionen)}}

    def test_ab_0_18(self):
        for v in ('0.18', '0.19', '0.100', '1.0'):
            self.assertEqual(R.auswertbar(self.stand(v)), (True, None), v)

    def test_alte_oder_gemischte_staende_zaehlen_nicht(self):
        for v in (['0.16'], ['0.17'], ['0.9'], ['0.18', '0.17']):
            ok, grund = R.auswertbar(self.stand(*v))
            self.assertFalse(ok, v)
            self.assertIn('Messreihe beginnt mit 0.18', grund)

    def test_ohne_version_oder_zeilen(self):
        for v in (None, '', 'x', 0.18, '0.18b'):
            erwartet = v == 0.18
            self.assertEqual(R.auswertbar(self.stand(v))[0], erwartet, v)
        for s in (None, {}, {'zeilen': {}}, {'zeilen': None}):
            self.assertFalse(R.auswertbar(s)[0])

    def test_gespeicherte_staende(self):
        ordner = Path(__file__).resolve().parents[1] / 'daten' / 'risiko_vorwaerts'
        for tag in ('2026-12-21', '2026-12-22', '2026-12-23'):
            f = ordner / (tag + '.json.gz')
            if f.exists():
                s = R.lesen(f)
                self.assertIsNotNone(s, tag)
                self.assertFalse(R.auswertbar(s)[0], tag)

    def test_ausgeschlossener_tag(self):
        """P22 (24.12.2026): Der Stand ohne Marktvergleich zählt nicht, Nachbartage schon."""
        def am(erstellt):
            return R.auswertbar({**self.stand('0.19'), 'erstellt': erstellt})
        ok, grund = am('2026-12-24T04:15:56+00:00')
        self.assertFalse(ok)
        self.assertIn('Marktvergleich fehlte', grund)
        self.assertEqual(am('2026-12-23T23:59:59+00:00'), (True, None))
        self.assertEqual(am('2026-12-25T00:00:00+00:00'), (True, None))
        for falsch in (None, '', '24.12.2026'):
            self.assertEqual(am(falsch), (False, 'Datum des Stands fehlt'), falsch)

    def test_ausschluss_belegt_und_datei_unveraendert(self):
        ordner = Path(__file__).resolve().parents[1] / 'daten' / 'risiko_vorwaerts'
        for tag, a in R.AUSGESCHLOSSEN.items():
            self.assertTrue(a['grund'], tag)
            self.assertGreaterEqual(a['entschieden_am'], tag)
            f = ordner / (tag + '.json.gz')
            if f.exists():
                self.assertEqual(hashlib.sha256(f.read_bytes()).hexdigest(), a['sha256'], tag)
                s = R.lesen(f)
                self.assertEqual(s['erstellt'][:10], tag)
                self.assertFalse(R.auswertbar(s)[0], tag)


if __name__ == '__main__':
    unittest.main()
