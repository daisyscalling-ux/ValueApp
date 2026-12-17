"""Long/Short nach Gewinnrendite (long_short_ep_sector_v1): gleiche Fälle wie tests/long-short.test.mjs der App."""
import datetime as dt
import gzip
import json
import pathlib
import tempfile
import unittest

import long_short as ls


def z(i, ep, sektor='Tech', region='USA', kind='schluss', **o):
    return {'s': f'NYSE:T{i:02d}', 'sektor': sektor, 'region': region, 'ep': ep, 'kind': kind, 'price': 100.0, 'currency': 'USD', 'isin': f'US{i:010d}', **o}


class Auswahl(unittest.TestCase):
    def test_mittelrang(self):
        self.assertEqual(ls.mittelrang([1, 2, 2, 3], 2), 0.5)
        self.assertEqual(ls.mittelrang([1, 2, 3], 3), 1)
        self.assertEqual(ls.mittelrang([5], 5), 0.5)

    def test_fuenftel_long_nur_gewinner(self):
        a = ls.auswahl([z(i, (i - 2) / 100) for i in range(10)])
        self.assertEqual([x['s'] for x in a['long_fuenftel']], ['NYSE:T09', 'NYSE:T08'])
        self.assertEqual([x['s'] for x in a['short_fuenftel']], ['NYSE:T00', 'NYSE:T01'])
        b = ls.auswahl([z(i, -0.01 - i / 1000) for i in range(10)])
        self.assertEqual((len(b['long_fuenftel']), len(b['short_fuenftel'])), (0, 2))

    def test_offen_mit_grund_und_handelskurs_genuegt(self):
        rows = [z(i, 0.05 + i / 1000) for i in range(10)] + [z(20, 0.05, price=0), z(21, None), z(22, 0.05, kind='handel'), z(23, 0.05, fx_offen=True),
                                                             z(24, 0.3), z(25, -0.3), z(26, 0.05, sektor='Klein')]
        a = ls.auswahl(rows)
        self.assertEqual(a['bewertet'], 11, 'Kurs aus dem laufenden Handel genügt für den Rang')
        G = ls.GRUENDE
        self.assertEqual(a['offen'], {G['kurs']: 1, G['eps']: 1, G['waehrung']: 1, G['einmal']: 2, G['sektor']: 1})

    def test_sektor_und_region(self):
        us = [z(i, 0.02 + i / 1000) for i in range(10)]
        jp = [z(50 + i, 0.06 + i / 1000, region='Japan') for i in range(10)]
        a = ls.auswahl(us + jp)
        self.assertEqual(sorted(x['region'] for x in a['long_fuenftel']), ['Japan', 'Japan', 'USA', 'USA'])
        self.assertEqual(ls.auswahl(us[:9] + jp)['offen'][ls.GRUENDE['sektor']], 9)

    def test_liste_kappe_und_reihenfolge(self):
        rows = []
        for k, s in enumerate('ABCDEFGH'):
            rows += [z(k * 100 + i, (i + 1) / 1000, sektor=s) for i in range(10 + k * 5)]
        a = ls.auswahl(rows)
        self.assertLessEqual(len(a['long']), ls.LISTE)
        n = {}
        for x in a['long']:
            n[x['sektor']] = n.get(x['sektor'], 0) + 1
        self.assertTrue(all(v <= ls.JE_SEKTOR for v in n.values()))
        self.assertEqual(a['long'][0]['sektor'], 'H', 'gleicher Rang: größte Gruppe zuerst')
        self.assertFalse({x['s'] for x in a['long']} & {x['s'] for x in a['short']})


def schreibe(o, tag, zeilen, stand=None):
    (o / f'{tag}.json.gz').write_bytes(gzip.compress(json.dumps({'method': 'signal_comparison_v1', 'stand': stand or f'{tag} 05:00 UTC', 'zeilen': zeilen}).encode()))


class Messung(unittest.TestCase):
    def test_long_gegen_short_marktbereinigt(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            t0 = [z(i, (i + 1) / 1000) for i in range(25)]
            # Long-Titel (hohe Gewinnrendite) steigen, Short-Titel fallen, der Rest bleibt
            t1 = [{**x, 'price': 110.0 if i >= 20 else 90.0 if i < 5 else 100.0} for i, x in enumerate(t0)]
            schreibe(o, '2026-12-01', t0)
            schreibe(o, '2026-12-31', t1)
            m = ls.messen(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertEqual((m['starttage'], m['unabhaengige_zeitraeume'], m['vorlaeufig']), (1, 1, True))
            f = m['fuenftel']
            self.assertEqual((f['n_long'], f['n_short'], f['ohne_rendite']), (5, 5, 0))
            self.assertAlmostEqual(f['abstand_pp'], 20.0)
            self.assertGreater(f['long_pct'], 0); self.assertLess(f['short_pct'], 0)

    def test_ohne_schlusskurs_keine_rendite_aber_gezaehlt(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            t0 = [z(i, (i + 1) / 1000, kind='handel' if i >= 20 else 'schluss') for i in range(25)]
            schreibe(o, '2026-12-01', t0)
            schreibe(o, '2026-12-31', [{**x, 'kind': 'schluss'} for x in t0])
            f = ls.messen(o, splits_von=lambda s: [])['horizonte']['1M']['fuenftel']
            self.assertEqual((f['n_long'], f['ohne_rendite']), (0, 5), 'Startkurs aus dem Handel: in der Auswahl, aber ohne Rendite')

    def test_stand_ganz_ohne_schlusskurs_kein_start(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            t0 = [z(i, (i + 1) / 1000, kind='unbekannt') for i in range(25)]
            schreibe(o, '2026-11-01', t0)
            schreibe(o, '2026-12-01', [{**x, 'kind': 'schluss'} for x in t0])
            m = ls.messen(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertEqual((m['starttage'], m['fuenftel']['ohne_rendite']), (0, 0))

    def test_dokument(self):
        with tempfile.TemporaryDirectory() as d:
            doc = ls.dokument({'stand': '2026-12-01 05:00 UTC', 'kandidaten': []}, pathlib.Path(d), jetzt=dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc))
            self.assertEqual((doc['method'], doc['scoreContribution'], doc['regeln']['liste'], doc['regeln']['ep_grenze']), (ls.METHOD, 0, 20, 0.25))
            self.assertEqual(doc['heute']['long'], [])

    def test_regelstand_aus_zeilen(self):
        # P37: Kennung aus den Zeilen, nicht aus der Uhrzeit des Stands.
        heute = lambda stand, kennungen: ls.liste_aus_universum({'stand': stand, 'kandidaten': [{'listing_symbol': f'NYSE:T{i}', 'fv_regeln': k} for i, k in enumerate(kennungen)]},
                                                                jetzt=dt.datetime(2026, 12, 17, tzinfo=dt.timezone.utc))
        h = heute('2026-12-17 20:05 UTC', ['bewertung_14_12_2026'] * 3)
        self.assertEqual((h['fv_regeln'], h['fv_regeln_quelle']), ('bewertung_14_12_2026', 'zeile'), 'Uhrzeit sagt 15.12., die Zeilen 14.12.')
        h = heute('2026-12-17 20:05 UTC', ['bewertung_14_12_2026', 'bewertung_15_12_2026'])
        self.assertEqual((h['fv_regeln'], h['fv_regeln_quelle']), ('unbekannt', 'zeile'), 'gemischter Stand nie einer Regel zugeordnet')
        h = heute('2026-12-17 20:05 UTC', ['erfunden_v9'])
        self.assertEqual(h['fv_regeln'], 'unbekannt', 'unbekannte Kennung')
        h = heute('2026-12-01 05:00 UTC', [None, None])
        self.assertEqual((h['fv_regeln'], h['fv_regeln_quelle']), ('stetig_ausreisser_v1', 'zeit'), 'ohne Kennung nach der Zeit (ältere Stände)')


JETZT = dt.datetime(2026, 11, 30, 12, tzinfo=dt.timezone.utc)
R = lambda vol=0.3, abst=0.0, abruf='2026-11-30T06:00:00Z': {'retrievedAt': abruf, 'statistics': {'vol': vol, 'sma200Abstand': abst}}


class Umsetzbarkeit(unittest.TestCase):
    def test_ampel(self):
        u = lambda seite, risiko=R(), termin=None, row=None: ls.umsetzbarkeit(seite, row or {'market_cap': 5e9, 'currency': 'USD'}, risiko, termin, {'USD': 1.05}, JETZT)
        g = u('long')
        self.assertEqual((g['ampel'], g['gruende'], g['groesse']), ('gruen', [], 1.0))
        self.assertEqual(u('long', R(abst=-0.2))['ampel'], 'gelb')
        self.assertIn('fallendes Messer', u('long', R(abst=-0.2))['gruende'][0])
        self.assertEqual(u('short', R(abst=-0.2))['ampel'], 'gruen', 'Short unter dem Schnitt ist kein Problem')
        self.assertEqual(u('short', R(abst=0.35))['ampel'], 'rot')
        self.assertEqual(u('long', R(vol=0.6))['ampel'], 'gelb'); self.assertEqual(u('long', R(vol=0.9))['ampel'], 'rot')
        self.assertEqual(u('long', R(vol=0.9))['groesse'], 0.33)
        self.assertEqual(u('long', R(vol=0.1))['groesse'], 2.0, 'begrenzt')
        self.assertEqual(u('long', termin='2026-12-10')['gruende'], ['Zahlen in 10 Tagen'])
        self.assertEqual(u('long', termin='2027-01-30')['ampel'], 'gruen')
        self.assertEqual(u('long', row={'market_cap': 1e9, 'currency': 'USD'})['gruende'], ['Börsenwert unter 2 Mrd EUR'])
        self.assertIsNone(u('long', row={'market_cap': 1e9, 'currency': 'XXX'})['eingaben']['boersenwert_eur'], 'ohne Kurs kein Euro-Wert, kein Ersatz')
        self.assertEqual(u('long', R(vol=0.6, abst=-0.4))['ampel'], 'rot', 'rot schlägt gelb')

    def test_offen_ohne_frische_statistik(self):
        u = lambda risiko: ls.umsetzbarkeit('long', {}, risiko, None, {}, JETZT)['ampel']
        self.assertEqual(u(None), 'offen'); self.assertEqual(u(R(abruf='2026-11-28T00:00:00Z')), 'offen')
        self.assertEqual(u({'retrievedAt': '2026-11-30T06:00:00Z', 'statistics': {'vol': None, 'sma200Abstand': 0.1}}), 'offen')

    def test_paare_gleiche_gruppe_nicht_rot(self):
        L = [z(1, 0.09, sektor='A'), z(2, 0.09, sektor='B'), z(3, 0.09, sektor='C')]
        S = [z(11, -0.01, sektor='A'), z(12, -0.01, sektor='A'), z(13, -0.01, sektor='B', region='Japan'), z(14, -0.01, sektor='C')]
        amp = {'NYSE:T11': {'ampel': 'rot'}, 'NYSE:T12': {'ampel': 'gelb'}, 'NYSE:T13': {'ampel': 'gruen'}, 'NYSE:T14': {'ampel': 'gruen'}, 'NYSE:T03': {'ampel': 'rot'}}
        self.assertEqual([(p['long'], p['short']) for p in ls.paare(L, S, amp)], [('NYSE:T01', 'NYSE:T12')], 'B: andere Region; C: Long rot')

    def test_messung_nach_ampel(self):
        with tempfile.TemporaryDirectory() as d:
            o, a = pathlib.Path(d) / 's', pathlib.Path(d) / 'a'
            o.mkdir()
            t0 = [z(i, (i + 1) / 1000) for i in range(25)]
            schreibe(o, '2026-12-01', t0)
            schreibe(o, '2026-12-31', [{**x, 'price': 110.0 if i >= 20 else 100.0} for i, x in enumerate(t0)])
            self.assertTrue(ls.ampel_schreiben({'stand': '2026-12-01 05:00 UTC', 'ampel_fuenftel': {'long': {f'NYSE:T{i}': 'gruen' if i < 23 else 'gelb' for i in range(20, 25)}, 'short': {}}}, a))
            self.assertIsNone(ls.ampel_schreiben({'stand': '2026-12-01 21:00 UTC', 'ampel_fuenftel': {}}, a), 'ein Stand je Tag')
            na = ls.messen(o, splits_von=lambda s: [], ampel_ordner=a)['horizonte']['1M']['nach_ampel']['long']
            self.assertEqual((na['gruen']['n'], na['gelb']['n'], na['rot']['n']), (3, 2, 0))


if __name__ == '__main__':
    unittest.main()
