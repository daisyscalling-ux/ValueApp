import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aenderungen as A

UTC = dt.timezone.utc


def zeile(sym='NASDAQ:ADI', **o):
    r = {'listing_symbol': sym, 'name': 'Analog Devices', 'isin': 'US0326541051', 'currency': 'USD', 'price': 300.0, 'fair_value': 180.0,
         'target_12m': 370.0, 'composite': 50, 'quantum': 50, 'kauf_urteil': 'meiden', 'lifecycle_phase': 'mature', 'playbook': 'quality',
         'supplement_annual_end': '2025-11-01', 'eps_forward': None, 'eps_forward_status': 'abgelaufen', 'target_mean': 400.0,
         'eps_trailing': 4.56, 'book_value_ps': 70.0, 'value': 40, 'quality': 60, 'momentum': 50, 'growth': 50, 'health': 60, 'catalyst': 50,
         'score_diagnostics': {'fv_methods': {'core': {'dcf': 104, 'justified_pe': 106}, 'values': {'dcf': 104, 'justified_pe': 106}},
                               'target': {'fundamental': 250, 'analyst': 400, 'momentum': 300}}}
    for k, v in o.items():
        r[k] = v
    return r


def welt(tmp, zeilen, stand):
    d = Path(tmp) / 'daten'
    d.mkdir(exist_ok=True)
    (d / 'cf_universum.json').write_text(json.dumps({'stand': stand, 'kandidaten': zeilen}))
    return d


class Schwellen(unittest.TestCase):
    def test_grenzen(self):
        a = {'fair_value': 100, 'target_12m': 100, 'composite': 50, 'quantum': 50}
        self.assertEqual(A.aenderungen_messen(a, {**a, 'fair_value': 109.9}), [])
        self.assertEqual(A.aenderungen_messen(a, {**a, 'fair_value': 110})[0]['kennzahl'], 'fair_value')
        self.assertEqual(A.aenderungen_messen(a, {**a, 'target_12m': 90})[0]['rel'], -0.1)
        self.assertEqual(A.aenderungen_messen(a, {**a, 'composite': 59.9}), [])
        self.assertEqual(A.aenderungen_messen(a, {**a, 'quantum': 40})[0]['diff'], -10)
        self.assertEqual(A.aenderungen_messen(a, {**a, 'fair_value': None})[0], {'kennzahl': 'fair_value', 'alt': 100, 'neu': None, 'rel': None})
        self.assertEqual(A.aenderungen_messen({**a, 'composite': None}, {**a, 'composite': 90}), [], 'ohne Vorwert kein Sprung')


class Lauf(unittest.TestCase):
    def test_neuer_abschluss_mit_quelle_und_fenster(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = welt(tmp, [zeile(), zeile('NYSE:X', isin='US0000000001')], 'S1')
            (d / 'fundamentals').mkdir()
            (d / 'fundamentals' / 'NASDAQ_ADI.json').write_text(json.dumps({'annual': {'end': '2026-10-31', 'source': 'SEC companyfacts / US-GAAP',
                'source_url': 'https://www.sec.gov/Archives/edgar/data/6281/000000628126000089/', 'published_at': '2026-11-24', 'accession': '0000006281-26-000089'}}))
            self.assertEqual(A.lauf(d, dt.datetime(2026, 11, 25, 7, tzinfo=UTC), 'c1'), 0)
            self.assertEqual(json.loads((d / 'cf_aenderungen.json').read_text())['eintraege'], [], 'erster Lauf: nur Stand')
            neu = zeile(fair_value=504.0, eps_trailing=10.21, supplement_annual_end='2026-10-31', eps_forward=16.7, eps_forward_status=None)
            (d / 'cf_universum.json').write_text(json.dumps({'stand': 'S2', 'kandidaten': [neu, zeile('NYSE:X', isin='US0000000001')]}))
            A.lauf(d, dt.datetime(2026, 11, 26, 7, tzinfo=UTC), 'c2')
            e = json.loads((d / 'cf_aenderungen.json').read_text())
            self.assertEqual((e['method'], e['scoreContribution'], len(e['eintraege'])), (A.METHOD, 0, 1))
            x = e['eintraege'][0]
            self.assertEqual((x['symbol'], x['tag'], x['werte'][0]['kennzahl']), ('NASDAQ:ADI', '2026-11-26', 'fair_value'))
            arten = [g['art'] for g in x['gruende']]
            self.assertEqual(arten[:2], ['neuer_abschluss', 'neuer_konsens'])
            self.assertNotIn('daten', arten, 'Gewinn je Aktie gehört zum neuen Abschluss, keine Datenkorrektur')
            q = x['gruende'][0]['quelle']
            self.assertEqual((q['veroeffentlicht'], q['accession']), ('2026-11-24', '0000006281-26-000089'))
            # gleicher Universumsstand: nichts zu tun; nach 8 Tagen fällt der Eintrag aus dem Fenster
            self.assertEqual(A.lauf(d, dt.datetime(2026, 11, 26, 9, tzinfo=UTC), 'c2'), 0)
            (d / 'cf_universum.json').write_text(json.dumps({'stand': 'S3', 'kandidaten': [neu, zeile('NYSE:X', isin='US0000000001')]}))
            A.lauf(d, dt.datetime(2026, 12, 4, 7, tzinfo=UTC), 'c3')
            self.assertEqual(json.loads((d / 'cf_aenderungen.json').read_text())['eintraege'], [])

    def test_gepruefte_gattungs_isin_bleibt_vergleichbar(self):
        alt = A.schnappschuss({'stand': 'a', 'kandidaten': [zeile()]}, 'm1', 'c1', dt.datetime(2026, 11, 27, tzinfo=UTC))
        ref = dict(isin='US9999999999', listing_reference_status='applied', listing_reference_original={'isin': 'US0326541051'},
                   listing_reference_reviewed_at='2026-11-28', listing_reference_sources=['https://registers.esma.europa.eu/x'])
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, **ref)]}, 'm1', 'c2', dt.datetime(2026, 11, 28, tzinfo=UTC))
        self.assertEqual(len(A.vergleichen(alt, neu, lambda s: None, '2026-11-28')), 1)
        ref['listing_reference_original'] = {'isin': 'US0000000001'}
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, **ref)]}, 'm1', 'c2', dt.datetime(2026, 11, 28, tzinfo=UTC))
        self.assertEqual(A.vergleichen(alt, neu, lambda s: None, '2026-11-28'), [], 'Ausgangs-ISIN passt nicht')

    def test_rechenweg_nur_wenn_der_titel_betroffen_ist(self):
        # seit 29.11.2026: Codeänderung allein ist kein Grund; nur mit geänderten Methodenwerten oder Gewichten dieses Titels
        fm = lambda dcf, w=0.4: {'fv_methods': {'core': {'dcf': dcf, 'justified_pe': 106}, 'values': {'dcf': dcf, 'justified_pe': 106}, 'weights': {'dcf': w, 'justified_pe': 0.3}},
                                 'target': {'fundamental': 250, 'analyst': 400, 'momentum': 300}}
        t = dt.datetime(2026, 11, 28, tzinfo=UTC)
        alt = A.schnappschuss({'stand': 'a', 'kandidaten': [zeile(score_diagnostics=fm(104))]}, 'code1', 'c1', t)
        arten = lambda neu: [g['art'] for e in A.vergleichen(alt, neu, lambda s: None, '2026-11-29') for g in e['gruende']]
        gleich = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, score_diagnostics=fm(104))]}, 'code2', 'c2', t)
        self.assertNotIn('methode', arten(gleich), 'Code geändert, Werte gleich: kein Rechenweg-Grund')
        wert = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, score_diagnostics=fm(150))]}, 'code2', 'c2', t)
        self.assertIn('methode', arten(wert))
        gewicht = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, score_diagnostics=fm(104, 0.2))]}, 'code2', 'c2', t)
        self.assertIn('methode', arten(gewicht), 'wirksames Gewicht geändert')
        ohne_code = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, score_diagnostics=fm(150))]}, 'code1', 'c2', t)
        self.assertNotIn('methode', arten(ohne_code))
        konsens = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, target_mean=500.0, score_diagnostics=fm(150))]}, 'code2', 'c2', t)
        self.assertNotIn('methode', arten(konsens), 'neuer Konsens erklärt die Änderung')

    def test_andere_notierung_und_gruende(self):
        alt = A.schnappschuss({'stand': 'a', 'kandidaten': [zeile()]}, 'm1', 'c1', dt.datetime(2026, 11, 24, tzinfo=UTC))
        # andere ISIN: nicht vergleichbar
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(isin='US9999999999', fair_value=500)]}, 'm1', 'c2', dt.datetime(2026, 11, 25, tzinfo=UTC))
        self.assertEqual(A.vergleichen(alt, neu, lambda s: None, '2026-11-25'), [])
        # Methode geändert + Kernmethoden gewechselt + Kurs
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=250, price=340, score_diagnostics={'fv_methods': {'core': {'ev_ebitda': 250}, 'values': {'ev_ebitda': 250}}, 'target': {}})]},
                              'm2', 'c2', dt.datetime(2026, 11, 25, tzinfo=UTC))
        g = A.vergleichen(alt, neu, lambda s: None, '2026-11-25')[0]['gruende']
        arten = [x['art'] for x in g]
        self.assertIn('methode', arten); self.assertIn('kernmethoden', arten); self.assertIn('kurs', arten)
        self.assertTrue(g[arten.index('methode')]['quelle']['url'].endswith('/compare/c1...c2'))
        self.assertIn('+ EV/EBITDA', g[arten.index('kernmethoden')]['text'])
        # nichts erkennbar
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=200)]}, 'm1', 'c2', dt.datetime(2026, 11, 25, tzinfo=UTC))
        self.assertEqual(A.vergleichen(alt, neu, lambda s: None, '2026-11-25')[0]['gruende'], [{'art': 'unbekannt', 'text': 'Grund nicht erkannt', 'quelle': None}])

    def test_datenkorrektur_und_quelle_nur_bei_passendem_stichtag(self):
        alt = A.schnappschuss({'stand': 'a', 'kandidaten': [zeile()]}, 'm', 'c', dt.datetime(2026, 11, 24, tzinfo=UTC))
        neu = A.schnappschuss({'stand': 'b', 'kandidaten': [zeile(fair_value=230, book_value_ps=97, share_count_basis='alle_gattungen')]}, 'm', 'c', dt.datetime(2026, 11, 25, tzinfo=UTC))
        t = A.vergleichen(alt, neu, lambda s: None, 'x')[0]['gruende'][0]
        self.assertEqual(t['art'], 'daten'); self.assertIn('Buchwert je Aktie 70.0 → 97', t['text']); self.assertIn('alle_gattungen', t['text'])
        g = A.gruende('NASDAQ:ADI', zeile(), zeile(supplement_annual_end='2026-10-31'), None, None, None, None, {'annual': {'end': '2025-11-01', 'source_url': 'https://x'}})
        self.assertIsNone(g[0]['quelle'], 'Quelle nur, wenn der Stichtag der Ergänzungsdatei passt')
        g = A.gruende('NASDAQ:ADI', zeile(), zeile(supplement_annual_end='2026-10-31'), None, None, None, None, {'annual': {'end': '2026-10-31', 'source_url': 'http://unsicher'}})
        self.assertIsNone(g[0]['quelle'], 'nur https')

    def test_phasen_mit_gleichen_gewichten_sind_kein_grund(self):
        art = lambda neu: [x['art'] for x in A.gruende('NASDAQ:ADI', zeile(), zeile(lifecycle_phase=neu), None, None, None, None, None)]
        self.assertNotIn('phase', art('capital_return'))
        self.assertNotIn('phase', art('operating_leverage'))
        self.assertIn('phase', art('decline'))

    def test_schutzregel_als_grund(self):
        # seit 19.12.2026 (Micron 18./19.12.: Schutzregel griff wieder, Liste zeigte „Grund nicht erkannt“)
        t = dt.datetime(2026, 12, 19, tzinfo=UTC)
        ks = lambda g, ka=None, fv_ohne=503.99, m='zyklus_korrektur_schutz_v1': {'methode': m, 'richtung': 'senkt', 'fv_ohne': fv_ohne, 'geschuetzt': g,
                                                                              'gesenkt': ['pb'], 'angehoben': [], 'kbv_ausfall': ka}
        v1 = {'methode': 'korrektur_schutz_kbv_ausfall_v1', 'tragend': ['ev_ebitda', 'epv']}
        v2 = lambda a, f: {'methode': 'korrektur_schutz_kbv_ausfall_v2', 'tragend': ['ev_ebitda', 'epv'], 'faktor': f, 'anteil': a}
        snap = lambda fv, **o: A.schnappschuss({'stand': 's', 'kandidaten': [zeile(fair_value=fv, playbook='cyclical', **o)]}, 'm', 'c', t)
        texte = lambda a, b: [g['text'] for e in A.vergleichen(a, b, lambda s: None, '2026-12-19') for g in e['gruende'] if g['art'] == 'schutzregel']
        arten = lambda a, b: [g['art'] for e in A.vergleichen(a, b, lambda s: None, '2026-12-19') for g in e['gruende']]
        # Micron: Ausnahme (v1, ohne Anteil) entfällt, Schutz greift → genau ein Grund, nicht mehr „unbekannt“
        a, b = snap(658.81, fv_korrektur_schutz=ks(False, v1)), snap(503.99, fv_korrektur_schutz=ks(True))
        self.assertEqual(texte(a, b), ['Schutzregel Zykliker-Korrekturen greift: Ausnahme bei ausgefallenem Buchwert entfallen, die zweitstärkste eigene Methode '
                                       'trägt zu wenig; Fair Value auf den Vergleichswert ohne Korrekturen begrenzt (es gilt 503.99)'])
        self.assertEqual(arten(a, b), ['schutzregel'])
        # umgekehrt, mit Teilanteil (v2)
        self.assertEqual(texte(b, snap(562.5, fv_korrektur_schutz=ks(False, v2(0.395, 0.479)))),
                         ['Schutzregel Zykliker-Korrekturen greift nicht mehr (Ausnahme bei ausgefallenem Buchwert zu 40 %)'])
        # Anteil ändert sich um ≥ 10 Pp.; unter 10 Pp. kein Grund
        c = snap(600, fv_korrektur_schutz=ks(False, v2(0.5, 0.5)))
        self.assertEqual(texte(c, snap(520, fv_korrektur_schutz=ks(False, v2(0.42, 0.484)))), [])
        self.assertEqual(texte(c, snap(520, fv_korrektur_schutz=ks(False, v2(0.3, 0.46)))),
                         ['Ausnahme bei ausgefallenem Buchwert 50 % → 30 %; zweitstärkste eigene Methode Faktor 0.5 → 0.46'])
        # Schutz ohne vorherige Ausnahme; Finanzwert-Methode benennt Finanzwerte
        self.assertEqual(texte(snap(600, fv_korrektur_schutz=ks(False, m='finanz_korrektur_schutz_v1')), snap(500, fv_korrektur_schutz=ks(True, m='finanz_korrektur_schutz_v1'))),
                         ['Schutzregel Finanzwert-Korrekturen greift; Fair Value auf den Vergleichswert ohne Korrekturen begrenzt (es gilt 503.99)'])
        # Zyklusmitte-Schutz
        zm = lambda g: {'methode': 'zyklus_mitte_v1', 'angewandt': True, 'richtung': 'abwaerts', 'fv_ohne': 400.0, 'geschuetzt': g}
        self.assertEqual(texte(snap(600, fv_zyklus_mitte=zm(False)), snap(400, fv_zyklus_mitte=zm(True))), ['Zyklusmitte-Schutz greift (es gilt 400.0)'])
        self.assertEqual(texte(snap(400, fv_zyklus_mitte=zm(True)), snap(600, fv_zyklus_mitte=zm(False))), ['Zyklusmitte-Schutz greift nicht mehr'])
        # alter Stand ohne Schutzfelder (vor 19.12.2026) oder fehlende Felder: kein Grund, nichts geraten
        alt_ohne = snap(658.81); del alt_ohne['zeilen']['NASDAQ:ADI']['schutz']
        self.assertEqual(texte(alt_ohne, b), [])
        self.assertEqual(texte(snap(658.81), b), [])
        self.assertEqual(texte(snap(658.81, fv_korrektur_schutz='kaputt'), b), [])
        # Schnappschuss: Felder geprüft
        s = A._schutz({'fv_korrektur_schutz': ks(False, v2('x', None)), 'fv_zyklus_mitte': {'angewandt': False, 'geschuetzt': True}})
        self.assertEqual(s, {'korrektur': {'geschuetzt': False, 'anteil': None, 'faktor': None, 'fv_ohne': 503.99, 'finanz': False}, 'zyklus': None})

    def test_aktueller_stand_je_eintrag(self):
        stand = {'universumStand': '2026-12-23 23:36 UTC', 'zeilen': {'NYSE:ANET': {'currency': 'USD', 'price': 231.83, 'fair_value': 235.28, 'kauf_urteil': 'beobachten'},
                                                                      'NYSE:X': {'currency': 'EUR', 'price': 1, 'fair_value': None, 'kauf_urteil': 'Daten prüfen'}}}
        alt = {'symbol': 'NYSE:ANET', 'waehrung': 'USD', 'kurs': 226.3, 'aktuell': {'kurs': 1}}
        e = A.aktuell_nachtragen([alt, {'symbol': 'NYSE:X', 'waehrung': 'USD', 'aktuell': {'kurs': 1}}, {'symbol': 'NYSE:WEG', 'waehrung': 'USD', 'aktuell': {'kurs': 1}},
                                  {'symbol': 'NYSE:X', 'waehrung': 'EUR'}], stand)
        self.assertEqual(e[0]['aktuell'], {'stand': '2026-12-23 23:36 UTC', 'kurs': 231.83, 'fair_value': 235.28, 'urteil': 'beobachten'})
        self.assertEqual((e[0]['kurs'], alt['aktuell']), (226.3, {'kurs': 1}), 'Eintrag und Eingabe unverändert')
        self.assertNotIn('aktuell', e[1], 'andere Währung')
        self.assertNotIn('aktuell', e[2], 'Titel fehlt im Lauf')
        self.assertIsNone(e[3]['aktuell']['fair_value'])

    def test_ohne_universum(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(A.lauf(Path(tmp)), 1)


if __name__ == '__main__':
    unittest.main()
