"""Signalvergleich (signal_comparison_v1): Tagesstand, Rang je Sektor, Rendite mit Identitätsprüfung, Auswertung."""
import gzip
import json
import math
import pathlib
import tempfile
import unittest
from unittest import mock

import signalvergleich as sv


def zeile(i, sektor='Tech', land='US', price=100.0, eps=5.0, fv=120.0, **extra):
    return {'listing_symbol': f'NYSE:T{i}', 'isin': f'US{i:010d}', 'currency': 'USD', 'country': land, 'sector': sektor,
            'price': price, 'eps_trailing': eps, 'fair_value': fv, 'composite': 50, 'quantum': 50, **extra}


SCHLUSS = ('schluss', '2026-11-28', None)


class Stand(unittest.TestCase):
    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_rang_je_sektor_und_bereiche(self, _):
        rows = [zeile(i, eps=i) for i in range(10)] + [zeile(100 + i, sektor='Klein') for i in range(3)]
        rows.append(zeile(200, composite=140, quantum=-1, fair_value=0, eps=float('nan')))
        z = {r['s']: r for r in sv.stand_aus_universum({'stand': '2026-11-28 04:00 UTC', 'kandidaten': rows})['zeilen']}
        self.assertEqual((z['NYSE:T0']['ep_rang'], z['NYSE:T9']['ep_rang']), (0.0, 1.0))
        self.assertIsNone(z['NYSE:T100']['ep_rang'], 'Sektor unter 10 Titeln bleibt offen')
        self.assertEqual((z['NYSE:T200']['composite'], z['NYSE:T200']['quantum'], z['NYSE:T200']['fv_abstand'], z['NYSE:T200']['ep']), (None, None, None, None))
        self.assertAlmostEqual(z['NYSE:T1']['fv_abstand'], 0.2)

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_ohne_notierung_oder_kurs_kein_eintrag(self, _):
        rows = [zeile(1, listing_symbol=None), zeile(2, price=0), zeile(3, price=None), zeile(4)]
        self.assertEqual([z['s'] for z in sv.stand_aus_universum({'kandidaten': rows})['zeilen']], ['NYSE:T4'])

    def test_kursart_wird_nachgeprueft(self):
        z = sv.stand_aus_universum({'kandidaten': [zeile(1, price_kind='schluss')]})['zeilen'][0]
        self.assertEqual(z['kind'], 'unbekannt', 'price_kind ohne Prüfmethode zählt nicht')

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_ein_stand_je_tag_nie_ueberschrieben(self, _):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            self.assertIsNotNone(sv.stand_schreiben({'stand': '2026-11-28 04:00 UTC', 'kandidaten': [zeile(1)]}, o))
            self.assertIsNone(sv.stand_schreiben({'stand': '2026-11-28 18:00 UTC', 'kandidaten': [zeile(1, price=1)]}, o))
            self.assertEqual(json.loads(gzip.decompress((o / '2026-11-28.json.gz').read_bytes()))['zeilen'][0]['price'], 100.0)
            self.assertIsNone(sv.stand_schreiben({'stand': '2026-11-27 04:00 UTC', 'kandidaten': []}, o), 'leerer Stand wird nicht geschrieben')
            with self.assertRaises(ValueError):
                sv.stand_schreiben({'stand': 'kaputt', 'kandidaten': [zeile(1)]}, o)


def schreibe(o, tag, zeilen):
    (o / f'{tag}.json.gz').write_bytes(gzip.compress(json.dumps({'method': sv.METHOD, 'zeilen': zeilen}).encode()))


def z(i, price, sig, kind='schluss', **extra):
    return {'s': f'X{i}', 'isin': f'I{i}', 'currency': 'USD', 'region': 'USA', 'price': price, 'kind': kind,
            'fv_abstand': sig, 'ep_rang': sig, 'composite': sig, 'quantum': -sig, **extra}


class Auswertung(unittest.TestCase):
    def lauf(self, spaeter, kind='schluss', **kw):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i, kind) for i in range(250)])
            schreibe(o, spaeter, [z(i, 100.0 + i / 10, i, kind, **kw) for i in range(250)])
            with mock.patch.object(sv, 'MIN_PAARE', 200):
                return sv.auswerten(o, splits_von=lambda s: [])

    def test_richtung_und_fuenftel(self):
        h = self.lauf('2026-02-01')['horizonte']['1M']
        self.assertEqual((h['paare'], h['starttage'], h['unabhaengige_zeitraeume'], h['vorlaeufig']), (250, 1, 1, True))
        self.assertAlmostEqual(h['fv_abstand']['rangkorrelation'], 1.0)
        self.assertAlmostEqual(h['quantum']['rangkorrelation'], -1.0)
        self.assertGreater(h['fv_abstand']['oberes_fuenftel'], 0); self.assertLess(h['fv_abstand']['unteres_fuenftel'], 0)

    def test_ausserhalb_toleranz_kein_paar(self):
        self.assertEqual(self.lauf('2026-02-15')['horizonte']['1M']['paare'], 0)

    def test_identitaet_und_kursart(self):
        self.assertEqual(self.lauf('2026-02-01', currency='EUR')['horizonte']['1M']['paare'], 0, 'Währung verschieden')
        self.assertEqual(self.lauf('2026-02-01', isin='ANDERS')['horizonte']['1M']['paare'], 0, 'ISIN verschieden')
        r = self.lauf('2026-02-01', kind='unbekannt')
        self.assertEqual(r['horizonte']['1M']['paare'], 0, 'ohne geprüften Schlusskurs nicht im Hauptergebnis')
        self.assertEqual(r['horizonte_kursart_ungeprueft']['1M']['paare'], 250, 'nur im gekennzeichneten Nebenblock')
        self.assertTrue(r['kursart_ungeprueft']); self.assertEqual(r['scoreContribution'], 0)

    def test_kurssprung_ohne_split_offen_mit_split_bereinigt(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i) for i in range(250)])
            schreibe(o, '2026-02-01', [z(i, 40.0 if i == 0 else 100.0, i) for i in range(250)])
            self.assertEqual(sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']['paare'], 249, '-60 % ohne Splitnachweis offen')
            split = lambda s: [{'date': '2026-01-15', 'ratio': 2.0}] if s == 'X0' else []
            self.assertEqual(sv.auswerten(o, splits_von=split)['horizonte']['1M']['paare'], 250, 'mit Split 2:1 bereinigt (-20 %)')

    def test_region_unter_mindestzahl_offen(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i, region='Japan' if i < 5 else 'USA') for i in range(250)])
            schreibe(o, '2026-02-01', [z(i, 101.0, i, region='Japan' if i < 5 else 'USA') for i in range(250)])
            self.assertEqual(sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']['paare'], 245)

    def test_zu_wenige_daten(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i) for i in range(30)])
            schreibe(o, '2026-02-01', [z(i, 101.0, i) for i in range(30)])
            h = sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertIn('zu wenige Daten', h['grund']); self.assertNotIn('fv_abstand', h)


class FairValueRegeln(unittest.TestCase):
    def _lauf(self, starts):
        """starts: [(tag, kopf)] je 250 Titel; spätere Stände 31 Tage danach (gleicher Regelstand egal: nur t0 zählt)."""
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            for tag, kopf in starts:
                (o / f'{tag}.json.gz').write_bytes(gzip.compress(json.dumps({'method': sv.METHOD, **kopf, 'zeilen': [z(i, 100.0, i) for i in range(250)]}).encode()))
            for tag in ('2027-02-10', '2027-02-12', '2027-02-14', '2027-02-16'):
                schreibe(o, tag, [z(i, 100.0 + i / 10, i) for i in range(250)])
            return sv.auswerten(o, splits_von=lambda s: [])

    def test_je_regelstand_getrennt(self):
        """fv_regelstand_getrennt_v1 (P34): jeder Regelstand des Startstands eigene Gruppe; aktuell nur der neueste."""
        neu = sv.FV_REGELN[-1][1]
        doc = self._lauf([('2027-01-10', {'stand': '2026-11-28 05:00 UTC'}), ('2027-01-12', {'fv_regeln': 'stetig_ausreisser_v1'}),
                          ('2027-01-14', {'fv_regeln': neu}), ('2027-01-16', {'fv_regeln': 'erfunden_v9'})])
        h = doc['horizonte']['1M']
        self.assertEqual(h['fv_abstand']['n'], 1000); self.assertIn('gemischt', h['fv_abstand'])
        self.assertEqual(h['fv_abstand_aktuelle_regeln']['n'], 250, 'nur der neueste Regelstand')
        self.assertNotIn('fv_abstand_neue_regeln', h)
        g = h['fv_abstand_je_regelstand']
        self.assertEqual(g['methode'], 'fv_regelstand_getrennt_v1')
        self.assertEqual({k: v['n'] for k, v in g['gruppen'].items()},
                         {'vor_29_11_2026': 250, 'stetig_ausreisser_v1': 250, neu: 250, 'unbekannte_regeln': 250})
        self.assertIn('Mischstand', g['gruppen']['stetig_ausreisser_v1']['mischstand'])
        self.assertNotIn('mischstand', g['gruppen'][neu])
        self.assertEqual([k for k, v in g['gruppen'].items() if v['aktuell']], [neu])
        self.assertIn('rangkorrelation', g['gruppen'][neu])
        self.assertEqual(doc['regeln']['aktueller_regelstand'], neu)

    def test_gruppe_unter_mindestzahl_offen(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            (o / '2027-01-10.json.gz').write_bytes(gzip.compress(json.dumps({'method': sv.METHOD, 'fv_regeln': 'stetig_ausreisser_v1',
                                                                              'zeilen': [z(i, 100.0, i) for i in range(250)]}).encode()))
            (o / '2027-01-11.json.gz').write_bytes(gzip.compress(json.dumps({'method': sv.METHOD, 'fv_regeln': sv.FV_REGELN[-1][1],
                                                                              'zeilen': [z(i, 100.0, i) for i in range(50)]}).encode()))
            schreibe(o, '2027-02-11', [z(i, 101.0, i) for i in range(250)])
            h = sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']
            g = h['fv_abstand_je_regelstand']['gruppen']
            self.assertEqual(g[sv.FV_REGELN[-1][1]], {'n': 50, 'grund': 'zu wenige Werte (unter 200)', 'aktuell': True})
            self.assertEqual(h['fv_abstand_aktuelle_regeln'], {'n': 50, 'grund': 'zu wenige Werte'})

    def test_gespeicherte_kennung_vor_uhrzeit(self):
        """Ein Stand nach der Uhrzeit mit älterer Kennung bleibt in seinem Regelstand."""
        self.assertEqual(sv.regelstand({'stand': '2026-12-17 04:00 UTC', 'fv_regeln': 'stetig_ausreisser_v1'}), 'stetig_ausreisser_v1')
        self.assertEqual(sv.regelstand({'stand': '2026-11-28 04:00 UTC'}), 'vor_29_11_2026')
        self.assertEqual(sv.regelstand({'fv_regeln': 'unbekannt'}), 'unbekannte_regeln')

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_stand_traegt_regelstand(self, _):
        self.assertEqual(sv.stand_aus_universum({'stand': '2026-11-29 04:16 UTC', 'kandidaten': []})['fv_regeln'], 'vor_29_11_2026')
        self.assertEqual(sv.stand_aus_universum({'stand': '2026-11-29 21:30 UTC', 'kandidaten': []})['fv_regeln'], 'stetig_ausreisser_v1')

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_stand_kennung_aus_den_zeilen(self, _):
        """Seit 17.12.2026 (P34): wie im Vorwärtstest; Zeilenkennung vor Uhrzeit, gemischte Kennungen -> unbekannt."""
        neu = sv.FV_REGELN[-1][1]
        s = sv.stand_aus_universum({'stand': '2026-11-29 21:30 UTC', 'kandidaten': [zeile(1, fv_regeln=neu)]})
        self.assertEqual((s['fv_regeln'], s['fv_regeln_quelle']), (neu, 'zeile'))
        s = sv.stand_aus_universum({'stand': '2026-12-17 04:00 UTC', 'kandidaten': [zeile(1, fv_regeln=neu), zeile(2, fv_regeln='stetig_ausreisser_v1')]})
        self.assertEqual((s['fv_regeln'], s['fv_regeln_quelle']), ('unbekannt', 'zeile'))


class ValueTrap(unittest.TestCase):
    """Seit 03.12.2026: Value-Trap-Verdacht im Tagesstand und Messung billig mit gegen ohne Verdacht."""
    def test_felder_nur_aus_gueltiger_zeile(self):
        ok = {'method': 'value_trap_signale_v1', 'scoreContribution': 0, 'anzahl': 2, 'billig': True, 'verdacht': True}
        self.assertEqual(sv.vt_felder(ok), {'vt_verdacht': True, 'vt_billig': True, 'vt_n': 2})
        for kaputt in [None, {**ok, 'method': 'alt'}, {**ok, 'scoreContribution': 3}, {**ok, 'anzahl': '2'}]:
            self.assertEqual(sv.vt_felder(kaputt), {'vt_verdacht': None, 'vt_billig': None, 'vt_n': None})
        self.assertIsNone(sv.vt_felder({**ok, 'verdacht': None})['vt_verdacht'])

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_stand_traegt_verdacht(self, _):
        u = {'stand': '2026-12-03 20:00 UTC', 'kandidaten': [zeile(1, value_trap_pruefung={'method': 'value_trap_signale_v1', 'scoreContribution': 0, 'anzahl': 3, 'billig': True, 'verdacht': True}), zeile(2)]}
        z = {r['s']: r for r in sv.stand_aus_universum(u)['zeilen']}
        self.assertEqual((z['NYSE:T1']['vt_verdacht'], z['NYSE:T1']['vt_n']), (True, 3))
        self.assertIsNone(z['NYSE:T2']['vt_verdacht'])

    def test_messung_mit_gegen_ohne_verdacht(self):
        mit = [({'vt_billig': True, 'vt_verdacht': True}, -0.02)] * 10
        ohne = [({'vt_billig': True, 'vt_verdacht': False}, 0.01)] * 12
        teuer = [({'vt_billig': False, 'vt_verdacht': False}, 0.5)] * 20
        r = sv._value_trap_messung(mit + ohne + teuer)
        self.assertEqual((r['mit_verdacht'], r['ohne_verdacht'], r['mittel_mit'], r['mittel_ohne'], r['abstand']), (10, 12, -0.02, 0.01, -0.03))
        self.assertIn('zu wenige', sv._value_trap_messung(mit[:9] + ohne)['grund'])


class Analystenziel(unittest.TestCase):
    """Seit 13.12.2026: Abstand des Analystenziels als eigenes Signal, nur im Band 0,3- bis 3,5-facher Kurs."""
    def test_band_und_ungueltige_werte(self):
        self.assertEqual(sv.analyst_abstand(120.0, 100.0), 0.2)
        self.assertEqual(sv.analyst_abstand(30.0, 100.0), -0.7)
        self.assertEqual(sv.analyst_abstand(350.0, 100.0), 2.5)
        for ziel, kurs in [(29.9, 100.0), (351.0, 100.0), (0, 100.0), (-5, 100.0), (None, 100.0), ('120', 100.0), (float('nan'), 100.0), (120.0, 0), (True, 100.0)]:
            self.assertIsNone(sv.analyst_abstand(ziel, kurs), (ziel, kurs))

    @mock.patch.object(sv, 'kursart', return_value=SCHLUSS)
    def test_stand_traegt_signal(self, _):
        rows = [zeile(1, target_mean=150.0), zeile(2, target_mean=1000.0), zeile(3)]
        z = {r['s']: r for r in sv.stand_aus_universum({'stand': '2026-12-14 05:00 UTC', 'kandidaten': rows})['zeilen']}
        self.assertEqual((z['NYSE:T1']['analyst_abstand'], z['NYSE:T2']['analyst_abstand'], z['NYSE:T3']['analyst_abstand']), (0.5, None, None))

    def test_auswertung_und_alte_staende_ohne_feld(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i, analyst_abstand=i / 100) for i in range(250)])
            schreibe(o, '2026-02-01', [z(i, 100.0 - i / 10, i) for i in range(250)])
            with mock.patch.object(sv, 'MIN_PAARE', 200):
                h = sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertAlmostEqual(h['analyst_abstand']['rangkorrelation'], -1.0)
            self.assertEqual(h['analyst_abstand']['n'], 250)
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            schreibe(o, '2026-01-01', [z(i, 100.0, i) for i in range(250)])
            schreibe(o, '2026-02-01', [z(i, 101.0, i) for i in range(250)])
            with mock.patch.object(sv, 'MIN_PAARE', 200):
                h = sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertEqual(h['analyst_abstand'], {'n': 0, 'grund': 'zu wenige Werte'}, 'alte Stände ohne Feld: offen')


class AnalystRelativ(unittest.TestCase):
    """Seit 13.12.2026: Abstand des Analystenziels minus Sektormedian (log), aus gespeicherten Feldern bei der Auswertung."""
    def test_sektormedian_und_mindestzahl(self):
        zeilen = {f'A{i}': {'s': f'A{i}', 'sektor': 'Tech', 'analyst_abstand': i / 10} for i in range(11)}
        zeilen.update({f'B{i}': {'s': f'B{i}', 'sektor': 'Bank', 'analyst_abstand': 0.1} for i in range(9)})
        zeilen['C'] = {'s': 'C', 'sektor': None, 'analyst_abstand': 0.2}
        zeilen['D'] = {'s': 'D', 'sektor': 'Tech', 'analyst_abstand': None}
        sv.analyst_relativ(zeilen)
        self.assertAlmostEqual(zeilen['A5']['analyst_abstand_relativ'], 0.0)
        self.assertAlmostEqual(zeilen['A10']['analyst_abstand_relativ'], round(math.log(2.0) - math.log(1.5), 4))
        self.assertLess(zeilen['A0']['analyst_abstand_relativ'], 0)
        self.assertIsNone(zeilen['B0']['analyst_abstand_relativ'], 'Sektor unter 10 Werten: offen')
        self.assertIsNone(zeilen['C']['analyst_abstand_relativ'], 'ohne Sektor: offen')
        self.assertIsNone(zeilen['D']['analyst_abstand_relativ'], 'ohne Abstand: offen')

    def test_optimismus_des_sektors_faellt_heraus(self):
        # Gleiche Rangfolge im Sektor, aber Sektor Y ist durchweg 30 % optimistischer: relativ gleich.
        x = {f'X{i}': {'s': f'X{i}', 'sektor': 'X', 'analyst_abstand': round(0.05 * i, 4)} for i in range(10)}
        y = {f'Y{i}': {'s': f'Y{i}', 'sektor': 'Y', 'analyst_abstand': round(1.3 * (1 + 0.05 * i) - 1, 4)} for i in range(10)}
        sv.analyst_relativ({**x, **y})
        for i in range(10):
            self.assertAlmostEqual(x[f'X{i}']['analyst_abstand_relativ'], y[f'Y{i}']['analyst_abstand_relativ'], places=3)

    def test_auswertung_relativ(self):
        with tempfile.TemporaryDirectory() as d:
            o = pathlib.Path(d)
            # Zwei Sektoren mit verschiedenem Niveau; spätere Rendite folgt dem relativen Abstand im Sektor.
            erst = [z(i, 100.0, i, analyst_abstand=(0.5 if i % 2 else 0.0) + (i // 2) / 1000, sektor='S1' if i % 2 else 'S2') for i in range(250)]
            spaeter = [z(i, 100.0 + (i // 2) / 10, i) for i in range(250)]
            schreibe(o, '2026-01-01', erst); schreibe(o, '2026-02-01', spaeter)
            with mock.patch.object(sv, 'MIN_PAARE', 200):
                h = sv.auswerten(o, splits_von=lambda s: [])['horizonte']['1M']
            self.assertEqual(h['analyst_abstand_relativ']['n'], 250)
            self.assertGreater(h['analyst_abstand_relativ']['rangkorrelation'], 0.95)
            self.assertLess(h['analyst_abstand']['rangkorrelation'], h['analyst_abstand_relativ']['rangkorrelation'])


if __name__ == '__main__':
    unittest.main()


class Mischstand20_12(unittest.TestCase):
    """Seit 20.12.2026: der Regelstand 15.12.–20.12. ist als Mischstand gekennzeichnet."""
    def test_mischstand_bekannt(self):
        self.assertIn('stichtag_5253_v1', sv.MISCHSTAENDE['bewertung_15_12_2026'])
        self.assertNotIn(sv.FV_REGELN[-1][1], sv.MISCHSTAENDE, 'der neueste Regelstand ist nie gemischt')
