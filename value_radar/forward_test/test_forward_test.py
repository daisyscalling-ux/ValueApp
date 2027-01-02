import datetime as dt, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import forward_test as ft


SCHLUSS = {'exchange': 'NYSE', 'price_time': '2026-11-18T21:00:00+00:00', 'price_fetched_at': '2026-11-19T13:00:00+00:00',
           'price_kind': 'schluss', 'price_day': '2026-11-18', 'price_kind_method': 'exchange_close_v1'}
HANDEL = {**SCHLUSS, 'price_time': '2026-11-19T17:00:00+00:00', 'price_fetched_at': '2026-11-19T17:05:00+00:00',
          'price_kind': 'handel', 'price_day': '2026-11-19'}


def zeile(sym, p, fv, z, land='US', isin=None, cur='USD', **o):
    return {'listing_symbol': sym, 'price': p, 'fair_value': fv, 'target_12m': z, 'country': land,
            'isin': isin or 'US' + sym.split(':')[-1].ljust(10, '0'), 'currency': cur, **SCHLUSS, **o}


def universum(stand, kurse, extra=()):
    """kurse: {sym: preis} fuer 25 Markttitel M0..M24 plus Sondertitel extra (fertige Zeilen)."""
    rows = [zeile(f'NYSE:M{i}', kurse.get(f'NYSE:M{i}', 100), None, None) for i in range(25)]
    return {'stand': stand, 'kandidaten': rows + list(extra)}


class Auswahl(unittest.TestCase):
    def test_nur_gegenlaeufig_je_mindestens_5_prozent(self):
        self.assertEqual(ft.gegenlaeufig(zeile('X:A', 100, 86, 112)), (-0.14, 0.12000000000000011))
        self.assertIsNone(ft.gegenlaeufig(zeile('X:A', 100, 96, 120)), 'FV nur -4 %')
        self.assertIsNone(ft.gegenlaeufig(zeile('X:A', 100, 80, 90)), 'gleiche Richtung')
        for fv, z in [(None, 120), (80, None), (0, 120), (80, float('nan')), (True, 120)]:
            self.assertIsNone(ft.gegenlaeufig(zeile('X:A', 100, fv, z)))
        self.assertIsNone(ft.gegenlaeufig(zeile('X:A', None, 80, 120)))

    def test_schnappschuss_mit_identitaet_und_herkunft(self):
        doc = universum('2026-11-19 13:04 UTC', {}, [zeile('XETR:SAP', 200, 172, 260, land='DE', isin='DE0007164600', cur='EUR', playbook='quality')])
        s = ft.schnappschuss(doc, 'value_radar/daten/cf_universum.json', 'aktuell', roh=b'x')
        self.assertEqual(len(s['eintraege']), 1)
        e = s['eintraege'][0]
        self.assertEqual((e['isin'], e['currency'], e['region'], e['oben']), ('DE0007164600', 'EUR', 'Europa ohne GB', 'ziel_12m'))
        self.assertEqual((e['fv_pct'], e['target_pct']), (-14.0, 30.0))
        self.assertEqual(len(s['kurse']), 26)
        self.assertEqual(len(s['quelle']['sha256']), 64)
        self.assertTrue(e['fingerabdruck'])
        with self.assertRaises(ValueError):
            ft.schnappschuss({'stand': 'kaputt', 'kandidaten': []}, 'x', 'aktuell')

    def test_regionen(self):
        self.assertEqual([ft.region(x) for x in ('US', 'United States', 'JP', 'HK', 'GB', 'CH', 'AU', None)],
                         ['USA', 'USA', 'Japan', 'Hongkong', 'Grossbritannien', 'Europa ohne GB', 'sonstige', 'sonstige'])

    def test_speichern_einmal_je_stand(self):
        with tempfile.TemporaryDirectory() as d:
            s = ft.schnappschuss(universum('2026-11-19 13:04 UTC', {}), 'x', 'aktuell')
            self.assertEqual(ft.speichern(s, Path(d)).name, '2026-11-19T1304.json')
            self.assertIsNone(ft.speichern(s, Path(d)), 'vorhandener Stand wird nicht ueberschrieben')
            s2 = ft.schnappschuss(universum('2026-11-19 22:10 UTC', {}), 'x', 'aktuell')
            self.assertIsNone(ft.speichern(s2, Path(d)), 'ein Stand je Kalendertag')
            s3 = ft.schnappschuss(universum('2026-11-20 01:10 UTC', {}), 'x', 'aktuell')
            self.assertTrue(ft.speichern(s3, Path(d)))


def zwei_staende(p1, sonder1=None, markt=110, splits=None, tage=31, kohorte='aktuell', land='US'):
    a = zeile('NYSE:A', 100, 80, 120, land=land)  # FV unten, Ziel oben
    b = dict(sonder1 or zeile('NYSE:A', p1, 80, 120, land=land))
    s0 = ft.schnappschuss(universum('2026-11-19 13:04 UTC', {}, [a]), 'x', kohorte)
    t1 = (dt.datetime(2026, 11, 19, 13, 4) + dt.timedelta(days=tage)).strftime('%Y-%m-%d %H:%M UTC')
    s1 = ft.schnappschuss(universum(t1, {f'NYSE:M{i}': markt for i in range(25)}, [b]), 'x', kohorte)
    jetzt = dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc)
    return ft.auswerten([s1, s0], jetzt=jetzt, splits_von=lambda sym: (splits or {}).get(sym, []))


def einmonat(erg, kohorte='aktuell_vor_29_11_2026'):  # Testdaten vom 19.11. = alte Fair-Value-Regeln
    return next(z for z in erg['ergebnisse'] if z['zeitraum'] == '1M' and z['kohorte'] == kohorte)


class Auswertung(unittest.TestCase):
    def test_marktbereinigt_steigt_ziel_hat_recht(self):
        z = einmonat(zwei_staende(125))     # +25 % bei Markt +10 %: marktbereinigt +13,6 %
        self.assertEqual((z['n'], z['titel'], z['ziel_12m_recht'], z['fair_value_recht']), (1, 1, 1, 0))
        self.assertEqual(z['nach_oben_zeigte']['ziel_12m'], {'stieg': 1, 'fiel': 0})
        self.assertEqual(list(z['nach_methode'].values()), [{'fair_value': 0, 'ziel_12m': 1, 'unentschieden': 0}])

    def test_steigt_absolut_aber_schwaecher_als_markt_fv_hat_recht(self):
        z = einmonat(zwei_staende(104))     # +4 % bei Markt +10 %: marktbereinigt -5,5 %
        self.assertEqual((z['fair_value_recht'], z['ziel_12m_recht']), (1, 0))
        self.assertAlmostEqual(z['median_marktbereinigt_pct'], -5.45, places=2)

    def test_unentschieden_innerhalb_2_prozent(self):
        z = einmonat(zwei_staende(111.5))
        self.assertEqual((z['unentschieden'], z['fair_value_recht'], z['ziel_12m_recht'], z['anteil_fair_value']), (1, 0, 0, None))

    def test_split_bereinigt(self):
        z = einmonat(zwei_staende(25, markt=100, splits={'NYSE:A': [{'date': '2026-12-01', 'ratio': 4}]}))
        self.assertEqual((z['n'], z['unentschieden']), (1, 1), '25 x 4 = 100: keine Bewegung')
        z = einmonat(zwei_staende(25, markt=100, splits={'NYSE:A': [{'date': '2026-11-01', 'ratio': 4}]}))
        self.assertEqual(z['offen'], {'Kurssprung ohne Splitnachweis': 1}, 'Split vor dem Stand zaehlt nicht')

    def test_kurssprung_ohne_split_offen(self):
        self.assertEqual(einmonat(zwei_staende(45, markt=100))['offen'], {'Kurssprung ohne Splitnachweis': 1})

    def test_identitaetsbruch_offen(self):
        self.assertEqual(einmonat(zwei_staende(0, sonder1=zeile('NYSE:A', 110, 80, 120, cur='EUR')))['offen'], {'Waehrung verschieden': 1})
        self.assertEqual(einmonat(zwei_staende(0, sonder1=zeile('NYSE:A', 110, 80, 120, isin='US9999999999')))['offen'], {'ISIN verschieden': 1})
        # P56: geprüfte Korrektur derselben Notierung ist kein Bruch, ohne passende Notierung schon.
        t0, t1 = (dt.datetime(2026, 12, d, tzinfo=dt.timezone.utc) for d in (1, 23))
        a, b = ({'price': p, 'currency': 'USD', 'isin': i} for p, i in ((100, 'US02079K3059'), (110, 'US02079K1079')))
        self.assertAlmostEqual(ft.rendite(a, b, t0, t1, [], 'NASDAQ:GOOG')[0], 0.1)
        self.assertEqual(ft.rendite(a, b, t0, t1, [], 'NASDAQ:GOOGL'), (None, 'ISIN verschieden'))
        self.assertEqual(ft.rendite(a, b, t0, t1, []), (None, 'ISIN verschieden'))
        self.assertEqual(einmonat(zwei_staende(0, sonder1=zeile('NYSE:Z', 110, 80, 120)))['offen'], {'kein spaeterer Kurs': 1})

    def test_region_zu_klein_offen(self):
        self.assertEqual(einmonat(zwei_staende(125, land='JP'))['offen'], {'Region mit weniger als 20 Titeln': 1})

    def test_spaeterer_stand_zu_weit_weg(self):
        erg = zwei_staende(125, tage=45)
        self.assertFalse([z for z in erg['ergebnisse'] if z['zeitraum'] == '1M'])
        self.assertEqual(erg['ohne_passenden_spaeteren_stand'], {'aktuell_vor_29_11_2026 1M': 1})

    def test_nicht_faellig_und_kohorten_getrennt(self):
        erg = zwei_staende(125, kohorte='vorversion')
        self.assertEqual({(z['kohorte'], z['zeitraum']) for z in erg['ergebnisse']}, {('vorversion', '1M')}, '3M noch nicht faellig')

    def test_splitfaktor_robust(self):
        sp = [{'date': '2026-12-01', 'ratio': 2}, {'date': 'kaputt', 'ratio': 3}, {'date': '2026-12-02', 'ratio': -1}, {'date': '2026-12-03'}]
        self.assertEqual(ft.splitfaktor(sp, dt.date(2026, 11, 19), dt.date(2026, 12, 31)), 2)

    def test_splits_nur_fuer_dieselbe_notierung(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, 'NYSE_A.json').write_text(json.dumps({'symbol': 'NASDAQ:A', 'splits': [{'date': '2026-12-01', 'ratio': 2}]}))
            self.assertEqual(ft.splits_laden('NYSE:A', Path(d)), [])
            Path(d, 'NYSE_A.json').write_text(json.dumps({'symbol': 'NYSE:A', 'splits': [{'date': '2026-12-01', 'ratio': 2}]}))
            self.assertEqual(len(ft.splits_laden('NYSE:A', Path(d))), 1)
            self.assertEqual(ft.splits_laden('NYSE:B', Path(d)), [])


class Index(unittest.TestCase):
    def test_index_mit_staenden_und_splits_nach_dem_ersten_stand(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d)
            ft.speichern(ft.schnappschuss(universum('2026-11-19 13:04 UTC', {}, [zeile('NYSE:A', 100, 80, 120)]), 'x', 'aktuell'), ordner / 'staende')
            sp = {'NYSE:A': [{'date': '2026-11-01', 'ratio': 2}, {'date': '2026-12-01', 'ratio': 4}]}
            doc = ft.index_schreiben(ordner, splits_von=lambda s: sp.get(s, []))
            self.assertEqual([(x['datei'], x['kohorte'], x['eintraege']) for x in doc['staende']], [('2026-11-19T1304.json', 'aktuell_vor_29_11_2026', 1)])
            self.assertEqual(len(doc['staende'][0]['sha256']), 64)
            self.assertEqual(doc['splits'], {'NYSE:A': [{'date': '2026-12-01', 'ratio': 4}]}, 'Split vor dem ersten Stand entfaellt')
            self.assertTrue((ordner / 'index.json').exists())


class Schlusskurs(unittest.TestCase):
    def test_nur_geprueft_schlusskurse_als_eintrag(self):
        doc = universum('2026-11-19 17:44 UTC', {}, [zeile('NYSE:A', 100, 80, 120), zeile('NYSE:B', 100, 80, 120, **HANDEL),
                                                    zeile('NYSE:C', 100, 80, 120, price_kind='handel'),
                                                    zeile('NYSE:D', 100, 80, 120, price_kind_method=None)])
        s = ft.schnappschuss(doc, 'x', 'aktuell')
        self.assertEqual([e['listing_symbol'] for e in s['eintraege']], ['NYSE:A'])
        self.assertEqual(s['eintraege'][0]['price_day'], '2026-11-18')
        self.assertEqual(s['gegenlaeufig_ohne_schlusskurs'], {'Abruf während der Handelszeit': 1,
                         'Kursart im Export widerspricht der Nachpruefung': 1, 'Kurs ohne Zeitangabe im Export': 1})
        self.assertEqual(s['kurse']['NYSE:B'][4:], ['handel', '2026-11-19'])
        self.assertEqual((s['schema'], s['method']), (2, 'fv_vs_target_forward_v2'))

    def test_spaeterer_kurs_muss_schluss_sein(self):
        z = einmonat(zwei_staende(0, sonder1=zeile('NYSE:A', 125, 80, 120, **HANDEL)))
        self.assertEqual(z['offen'], {'Kein Schlusskurs': 1})

    def test_schema_1_ist_immer_vorversion(self):
        self.assertEqual(ft.kohorte_von({'schema': 1, 'kohorte': 'aktuell'}), 'vorversion')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2027-02-08 05:00 UTC'}), 'aktuell')
        alt = ft.schnappschuss(universum('2026-11-19 13:04 UTC', {}, [zeile('NYSE:A', 100, 80, 120)]), 'x', 'aktuell')
        alt['schema'] = 1
        for k, v in alt['kurse'].items():
            alt['kurse'][k] = v[:4]
        neu = ft.schnappschuss(universum('2026-12-20 01:00 UTC', {f'NYSE:M{i}': 110 for i in range(25)}, [zeile('NYSE:A', 125, 80, 120)]), 'x', 'aktuell')
        erg = ft.auswerten([alt, neu], jetzt=dt.datetime(2027, 1, 1, tzinfo=dt.timezone.utc), splits_von=lambda s: [])
        self.assertEqual([(z['kohorte'], z['zeitraum'], z['ziel_12m_recht']) for z in erg['ergebnisse']], [('vorversion', '1M', 1)])


class FairValueRegeln(unittest.TestCase):
    """Seit 29.11.2026: Stände vor und nach fv_stetig_v1/methoden_ausreisser_v1 nie mischen, nichts verwerfen."""
    def test_regelstand_nach_zeit(self):
        self.assertEqual(ft.fv_regeln('2026-11-29 04:16 UTC'), 'vor_29_11_2026')
        self.assertEqual(ft.fv_regeln('2026-11-29 14:45 UTC'), 'vor_29_11_2026')
        self.assertEqual(ft.fv_regeln('2026-11-29 21:30 UTC'), 'stetig_ausreisser_v1')
        self.assertEqual(ft.fv_regeln('kaputt'), 'vor_29_11_2026', 'ohne Zeit nie als neue Regeln gezählt')

    def test_kohorten_getrennt_und_fingerabdruck_verschieden(self):
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-11-28 05:16 UTC'}), 'aktuell_vor_29_11_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'vorversion', 'stand': '2026-11-28 05:16 UTC'}), 'vorversion')
        r = zeile('NYSE:A', 100, 80, 120)
        self.assertNotEqual(ft.fingerabdruck(r, '2026-11-28 05:16 UTC')[1], ft.fingerabdruck(r, '2026-11-30 05:16 UTC')[1])
        neu = dict(r, value_inputs={'method': 'value_inputs_v1', 'peg_methode': 'peg_pro_jahr_v1'})
        alt = dict(r, value_inputs={'method': 'value_inputs_v1'})
        self.assertNotEqual(ft.fingerabdruck(neu, '2027-01-14 05:16 UTC')[1], ft.fingerabdruck(alt, '2027-01-14 05:16 UTC')[1], 'PEG pro Jahr (P92)')

    def test_alt_und_neu_nicht_gemischt(self):
        a = zeile('NYSE:A', 100, 80, 120)
        markt = {f'NYSE:M{i}': 110 for i in range(25)}
        alt0 = ft.schnappschuss(universum('2026-11-28 05:00 UTC', {}, [a]), 'x', 'aktuell')
        neu0 = ft.schnappschuss(universum('2026-11-30 05:00 UTC', {}, [a]), 'x', 'aktuell')
        alt1 = ft.schnappschuss(universum('2026-12-31 05:00 UTC', markt, [zeile('NYSE:A', 125, 80, 120)]), 'x', 'aktuell')
        neu1 = ft.schnappschuss(universum('2026-12-31 05:00 UTC', markt, [zeile('NYSE:A', 125, 80, 120)]), 'x', 'aktuell')
        erg = ft.auswerten([alt0, neu0, alt1, neu1], jetzt=dt.datetime(2027, 1, 15, tzinfo=dt.timezone.utc), splits_von=lambda s: [])
        k = sorted((z['kohorte'], z['zeitraum'], z['n']) for z in erg['ergebnisse'])
        self.assertEqual(k, [('aktuell_vor_14_12_2026', '1M', 1), ('aktuell_vor_29_11_2026', '1M', 1)])


class RegelKennung(unittest.TestCase):
    """Seit 14.12.2026 (fv_regeln_kennung_v1): Kennung je Zeile, Schnitt 14.12. 20:24 UTC, gemischte Reihe 29.11.-14.12. getrennt."""
    def test_schnitt_nach_zeit(self):
        self.assertEqual(ft.fv_regeln('2026-12-14 20:23 UTC'), 'stetig_ausreisser_v1')
        self.assertEqual(ft.fv_regeln('2026-12-14 20:24 UTC'), 'bewertung_14_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-14 00:04 UTC'}), 'aktuell_vor_14_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-11-28 05:16 UTC'}), 'aktuell_vor_29_11_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-15 00:30 UTC'}), 'aktuell_vor_15_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-16 00:30 UTC'}), 'aktuell_vor_20_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-20 12:00 UTC'}), 'aktuell_vor_21_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-21 00:00 UTC'}), 'aktuell_vor_22_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-22 19:00 UTC'}), 'aktuell_vor_23_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-23 00:00 UTC'}), 'aktuell_vor_24_12_2026')
        self.assertEqual(ft.kohorte_von({'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-24 00:00 UTC'}), 'aktuell_vor_25_12_2026')

    def test_kennung_der_zeilen(self):
        z = lambda **k: dict(zeile('NYSE:A', 100, 80, 120), **k)
        self.assertEqual(ft.regel_von_zeilen([z()], '2026-12-15 00:30 UTC'), ('bewertung_14_12_2026', 'zeit'))
        self.assertEqual(ft.regel_von_zeilen([z(fv_regeln='bewertung_14_12_2026')] * 2, '2026-12-15 00:30 UTC'), ('bewertung_14_12_2026', 'zeile'))
        self.assertEqual(ft.regel_von_zeilen([z(fv_regeln='bewertung_14_12_2026'), z(fv_regeln='stetig_ausreisser_v1')], 'x'),
                         ('unbekannt', 'zeile'), 'gemischte Kennungen nie zusammenlegen')
        self.assertEqual(ft.regel_von_zeilen([z(fv_regeln='bewertung_99_99_9999')], '2026-12-15 00:30 UTC'), ('unbekannt', 'zeile'))
        self.assertEqual(ft.regel_von_zeilen([z(fv_regeln='bewertung_14_12_2026'), z()], 'x'), ('bewertung_14_12_2026', 'zeile'),
                         'Zeilen ohne Kennung (ohne Fair Value) aendern nichts')

    def test_zeilenkennung_geht_vor_zeit(self):
        u = universum('2026-12-14 21:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='stetig_ausreisser_v1')])
        s = ft.schnappschuss(u, 'x', 'aktuell')
        self.assertEqual((s['fv_regeln'], s['fv_regeln_quelle']), ('stetig_ausreisser_v1', 'zeile'))
        self.assertEqual(ft.kohorte_von(s), 'aktuell_vor_14_12_2026', 'Lauf mit altem Code nach dem Schnitt bleibt in der alten Reihe')
        s2 = ft.schnappschuss(universum('2026-12-16 00:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_15_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s2), 'aktuell_vor_20_12_2026')
        s4 = ft.schnappschuss(universum('2026-12-20 01:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_20_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s4), 'aktuell_vor_21_12_2026', 'Zeilenkennung geht vor der Zeit des Schnitts')
        s5 = ft.schnappschuss(universum('2026-12-20 23:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_21_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s5), 'aktuell_vor_22_12_2026', 'P41: neue Kennung zählt auch vor dem Zeitpunkt des Schnitts als neue Reihe')
        s6 = ft.schnappschuss(universum('2026-12-22 18:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_22_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s6), 'aktuell_vor_23_12_2026', 'P47')
        s7 = ft.schnappschuss(universum('2026-12-22 23:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_23_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s7), 'aktuell_vor_24_12_2026', 'P36')
        s8 = ft.schnappschuss(universum('2026-12-23 12:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_24_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s8), 'aktuell_vor_25_12_2026', 'P49')
        s9 = ft.schnappschuss(universum('2026-12-23 14:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_25_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s9), 'aktuell_vor_26_12_2026', 'P48')
        s10 = ft.schnappschuss(universum('2026-12-23 16:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_26_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s10), 'aktuell_vor_27_12_2026', 'P50')
        s11 = ft.schnappschuss(universum('2026-12-23 18:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_27_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s11), 'aktuell_vor_28_12_2026', 'P51')
        s12 = ft.schnappschuss(universum('2026-12-23 22:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_28_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s12), 'aktuell_vor_29_12_2026', 'P54 Paket 4')
        s13 = ft.schnappschuss(universum('2026-12-24 02:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_29_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s13), 'aktuell_vor_30_12_2026', 'P57')
        s14 = ft.schnappschuss(universum('2026-12-24 02:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_30_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s14), 'aktuell_vor_31_12_2026', 'P58')
        s15 = ft.schnappschuss(universum('2026-12-24 03:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_31_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s15), 'aktuell_vor_01_01_2027', 'P59')
        s16 = ft.schnappschuss(universum('2026-12-24 22:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_01_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s16), 'aktuell_vor_02_01_2027', 'P60')
        s17 = ft.schnappschuss(universum('2026-12-24 23:00 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_02_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s17), 'aktuell_vor_03_01_2027', 'P64')
        s18 = ft.schnappschuss(universum('2026-12-24 23:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_03_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s18), 'aktuell_vor_04_01_2027', 'P65')
        s19 = ft.schnappschuss(universum('2026-12-25 23:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_04_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s19), 'aktuell_vor_05_01_2027', 'P71')
        s20 = ft.schnappschuss(universum('2026-12-26 23:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_05_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s20), 'aktuell_vor_06_01_2027', 'P75')
        s21 = ft.schnappschuss(universum('2026-12-27 23:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_06_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s21), 'aktuell_vor_07_01_2027', 'P79 Bestätigung')
        s22 = ft.schnappschuss(universum('2026-12-27 23:45 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_07_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s22), 'aktuell_vor_08_01_2027', 'P79 neue Aktien')
        s23 = ft.schnappschuss(universum('2026-12-28 23:45 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_08_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s23), 'aktuell_vor_09_01_2027', 'P79 Investec')
        s24 = ft.schnappschuss(universum('2026-12-29 23:45 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_09_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s24), 'aktuell_vor_10_01_2027', 'P82')
        s25 = ft.schnappschuss(universum('2026-12-29 23:50 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_10_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s25), 'aktuell_vor_11_01_2027', 'P80')
        s26 = ft.schnappschuss(universum('2026-12-29 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_11_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s26), 'aktuell_vor_12_01_2027', 'P84')
        s27 = ft.schnappschuss(universum('2026-12-30 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_12_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s27), 'aktuell_vor_13_01_2027', 'P81')
        s28 = ft.schnappschuss(universum('2026-12-31 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_13_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s28), 'aktuell_vor_14_01_2027', 'P86')
        s29 = ft.schnappschuss(universum('2027-01-01 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_14_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s29), 'aktuell_vor_15_01_2027', 'P89 und P90')
        s30 = ft.schnappschuss(universum('2027-01-02 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_15_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s30), 'aktuell_vor_16_01_2027', 'P79')
        s31 = ft.schnappschuss(universum('2027-01-03 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_16_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s31), 'aktuell_vor_17_01_2027', 'P91')
        s32 = ft.schnappschuss(universum('2027-01-04 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_17_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s32), 'aktuell_vor_18_01_2027', 'P82')
        s33 = ft.schnappschuss(universum('2027-01-05 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_18_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s33), 'aktuell_vor_19_01_2027', 'P97')
        s34 = ft.schnappschuss(universum('2027-01-06 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_19_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s34), 'aktuell_vor_20_01_2027', 'P103')
        s35 = ft.schnappschuss(universum('2027-01-07 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_20_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s35), 'aktuell_vor_21_01_2027', 'P95')
        s36 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_21_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s36), 'aktuell_vor_22_01_2027', 'P105')
        s37 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_22_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s37), 'aktuell_vor_23_01_2027', 'P106')
        s38 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_23_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s38), 'aktuell_vor_24_01_2027', 'P107')
        s39 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_24_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s39), 'aktuell_vor_25_01_2027', 'P112')
        s40 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_25_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s40), 'aktuell_vor_26_01_2027', 'P118')
        s41 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_26_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s41), 'aktuell_vor_27_01_2027', 'P123')
        s42 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_27_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s42), 'aktuell_vor_28_01_2027', 'P124')
        s43 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_28_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s43), 'aktuell_vor_29_01_2027', 'P116')
        s44 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_29_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s44), 'aktuell_vor_30_01_2027', 'P109')
        s45 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_30_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s45), 'aktuell_vor_31_01_2027', 'P123 Jahresabschluss')
        s46 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_31_01_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s46), 'aktuell_vor_01_02_2027', 'P120')
        s47 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_01_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s47), 'aktuell_vor_02_02_2027', 'P109 NextEra')
        s48 = ft.schnappschuss(universum('2027-01-08 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_02_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s48), 'aktuell_vor_03_02_2027', 'P90 Pfund-Zins')
        s49 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_03_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s49), 'aktuell_vor_04_02_2027', 'P109 Eigenkapital')
        s50 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_04_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s50), 'aktuell_vor_05_02_2027', 'P136 Yen-Zins')
        s51 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_05_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s51), 'aktuell_vor_06_02_2027', 'P132 Länderaufschlag')
        s52 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_06_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s52), 'aktuell_vor_07_02_2027', 'P137 Zeile wie Bewertung')
        s53 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_07_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s53), 'aktuell_vor_08_02_2027', 'P135 Aktienzahl bei mehreren Gattungen')
        s54 = ft.schnappschuss(universum('2027-01-09 23:55 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_08_02_2027')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s54), 'aktuell', 'P109 Boersenwechsel')
        s3 = ft.schnappschuss(universum('2026-12-16 00:30 UTC', {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln='bewertung_14_12_2026')]), 'x', 'aktuell')
        self.assertEqual(ft.kohorte_von(s3), 'aktuell_vor_15_12_2026', 'Lauf vor dem Merge bleibt trotz spaeterer Zeit in seiner Reihe')
        r = zeile('NYSE:A', 100, 80, 120)
        self.assertNotEqual(ft.fingerabdruck(r, s['stand'], 'stetig_ausreisser_v1')[1], ft.fingerabdruck(r, s['stand'], 'bewertung_14_12_2026')[1])

    def test_unbekannte_kennung_eigene_kohorte(self):
        s = {'schema': 2, 'kohorte': 'aktuell', 'stand': '2026-12-15 00:30 UTC', 'fv_regeln': 'unbekannt'}
        self.assertEqual(ft.kohorte_von(s), 'aktuell_unbekannte_regeln')
        self.assertEqual(ft.kohorte_von(dict(s, kohorte='vorversion')), 'vorversion')

    def test_drei_reihen_nicht_gemischt(self):
        a, markt = zeile('NYSE:A', 100, 80, 120), {f'NYSE:M{i}': 110 for i in range(25)}
        st = [ft.schnappschuss(universum(t, {}, [a]), 'x', 'aktuell') for t in ('2026-11-28 05:00 UTC', '2026-12-01 05:00 UTC', '2026-12-16 05:00 UTC')]
        en = [ft.schnappschuss(universum(t, markt, [zeile('NYSE:A', 125, 80, 120)]), 'x', 'aktuell')
              for t in ('2026-12-31 05:00 UTC', '2027-01-02 05:00 UTC', '2027-01-24 05:00 UTC')]
        erg = ft.auswerten(st + en, jetzt=dt.datetime(2027, 2, 1, tzinfo=dt.timezone.utc), splits_von=lambda s: [])
        k = sorted((z['kohorte'], z['zeitraum'], z['n']) for z in erg['ergebnisse'])
        self.assertEqual(k, [('aktuell_vor_14_12_2026', '1M', 1), ('aktuell_vor_20_12_2026', '1M', 1), ('aktuell_vor_29_11_2026', '1M', 1)])
        g = {z['kohorte']: z['gemischt'] for z in erg['ergebnisse']}
        self.assertIsNone(g['aktuell_vor_29_11_2026'])
        self.assertIn('stichtag_5253_v1', g['aktuell_vor_20_12_2026'])
        self.assertIn('32 Commits', g['aktuell_vor_14_12_2026'])

    def test_gemischte_kohorten_im_index_nur_wenn_vorhanden(self):
        with tempfile.TemporaryDirectory() as d:
            ordner = Path(d)
            for t, k in (('2026-12-18 02:47 UTC', 'bewertung_15_12_2026'), ('2026-12-31 02:47 UTC', 'bewertung_08_02_2027')):
                ft.speichern(ft.schnappschuss(universum(t, {}, [dict(zeile('NYSE:A', 100, 80, 120), fv_regeln=k)]), 'x', 'aktuell'), ordner / 'staende')
            doc = ft.index_schreiben(ordner, splits_von=lambda s: [])
            self.assertEqual([x['kohorte'] for x in doc['staende']], ['aktuell_vor_20_12_2026', 'aktuell'])
            self.assertEqual(list(doc['gemischte_kohorten']), ['aktuell_vor_20_12_2026'], 'nur Reihen mit Staenden')
        for k, v in ft.GEMISCHTE_KOHORTEN.items():
            self.assertRegex(k, r'^aktuell_vor_\d{2}_\d{2}_\d{4}$')
            self.assertTrue(10 <= len(v) <= 400, 'App liest Gruende von 10 bis 400 Zeichen')
        self.assertNotIn('aktuell', ft.GEMISCHTE_KOHORTEN)

    def test_kennung_gleich_app(self):
        ts = (Path(__file__).resolve().parents[1] / 'risk_precompute/src/lib/valuation.ts').read_text()
        import re
        m = re.search(r'export const FV_REGELN_VERSION = "([a-z0-9_]+)"', ts)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), ft.FV_REGELN[-1][1], 'neue App-Regeln brauchen einen neuen Schnitt in FV_REGELN')


class Gleichlaeufig(unittest.TestCase):
    """Seit 30.11.2026: Fair Value und 12M-Ziel zeigen in dieselbe Richtung (je mindestens 5 %)."""
    def test_auswahl(self):
        self.assertEqual(ft.gleichlaeufig(zeile('NYSE:A', 100, 120, 130))[2], 'beide_oben')
        self.assertEqual(ft.gleichlaeufig(zeile('NYSE:A', 100, 80, 90))[2], 'beide_unten')
        for fv, z in ((104, 130), (120, 80), (None, 130), (120, 0)):
            self.assertIsNone(ft.gleichlaeufig(zeile('NYSE:A', 100, fv, z)), (fv, z))
        s = ft.schnappschuss(universum('2026-12-01 05:00 UTC', {}, [zeile('NYSE:A', 100, 120, 130), zeile('NYSE:B', 100, 80, 120),
                                                                   zeile('NYSE:C', 100, 80, 90, **HANDEL)]), 'x', 'aktuell')
        self.assertEqual([(e['listing_symbol'], e['richtung']) for e in s['gleichlaeufig']], [('NYSE:A', 'beide_oben')])
        self.assertEqual([e['listing_symbol'] for e in s['eintraege']], ['NYSE:B'], 'gegenläufige Auswahl unverändert')
        self.assertEqual(s['gleichlaeufig_ohne_schlusskurs'], {'Abruf während der Handelszeit': 1}, 'nur geprüfte Schlusskurse')

    def werte(self, p1_oben, p1_unten, markt=100, land='US'):
        a, b = zeile('NYSE:A', 100, 120, 130, land=land), zeile('NYSE:B', 100, 80, 90, land=land)
        s0 = ft.schnappschuss(universum('2026-12-01 05:00 UTC', {}, [a, b]), 'x', 'aktuell')
        s1 = ft.schnappschuss(universum('2027-01-01 05:00 UTC', {f'NYSE:M{i}': markt for i in range(25)},
                                        [zeile('NYSE:A', p1_oben, 120, 130, land=land), zeile('NYSE:B', p1_unten, 80, 90, land=land)]), 'x', 'aktuell')
        erg = ft.auswerten([s0, s1], jetzt=dt.datetime(2027, 1, 15, tzinfo=dt.timezone.utc), splits_von=lambda s: [])
        return next(z for z in erg['gleichlaeufig_ergebnisse'] if z['zeitraum'] == '1M')

    def test_recht_falsch_marktbereinigt(self):
        z = self.werte(115, 90, markt=105)   # oben +15 % gegen Markt +5 %: recht; unten −10 %: recht
        self.assertEqual((z['n'], z['recht'], z['falsch'], z['unentschieden'], z['anteil_recht']), (2, 2, 0, 0, 1.0))
        self.assertGreater(z['abstand_oben_unten_pp'], 0)
        z = self.werte(104, 116, markt=110)  # oben schwächer als Markt, unten stärker: beide falsch
        self.assertEqual((z['recht'], z['falsch']), (0, 2))
        self.assertEqual(z['nach_richtung'], {'beide_oben': {'recht': 0, 'falsch': 1, 'unentschieden': 0}, 'beide_unten': {'recht': 0, 'falsch': 1, 'unentschieden': 0}})
        self.assertLess(z['abstand_oben_unten_pp'], 0)
        self.assertEqual(self.werte(101, 99)['unentschieden'], 2, 'innerhalb ±2 %: unentschieden')

    def test_offen_mit_grund(self):
        z = self.werte(115, 90, land='JP')
        self.assertEqual((z['n'], z['offen']), (0, {'Region mit weniger als 20 Titeln': 2}))

    def test_nachtragen_aus_der_historie(self):
        import subprocess
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            run = lambda *a: subprocess.run(['git', '-C', str(repo), *a], check=True, capture_output=True)
            run('init', '-q', '-b', 'main'); run('config', 'user.email', 't@t'); run('config', 'user.name', 't')
            u = universum('2026-11-25 06:54 UTC', {}, [zeile('NYSE:A', 100, 120, 130), zeile('NYSE:B', 100, 80, 120)])
            (repo / 'value_radar' / 'daten').mkdir(parents=True)
            (repo / 'value_radar' / 'daten' / 'cf_universum.json').write_text(json.dumps(u))
            run('add', '.'); run('commit', '-qm', 'u'); run('update-ref', 'refs/remotes/origin/main', 'HEAD')
            st = repo / 'staende'
            alt = ft.schnappschuss(u, 'x', 'aktuell')
            for k in ('gleichlaeufig', 'gleichlaeufig_ohne_schlusskurs'):
                alt.pop(k)
            ft.speichern(alt, st)
            ohne = ft.schnappschuss(universum('2026-11-26 06:09 UTC', {}, [zeile('NYSE:B', 100, 80, 120)]), 'x', 'aktuell')
            for k in ('gleichlaeufig', 'gleichlaeufig_ohne_schlusskurs'):
                ohne.pop(k)
            ft.speichern(ohne, st)
            vorher = json.loads((st / '2026-11-25T0654.json').read_text())['eintraege']
            bericht = ft.gleichlaeufig_nachtragen(st, repo)
            self.assertEqual(bericht, {'2026-11-25T0654.json': 1, '2026-11-26T0609.json': 'kein Commit mit diesem Universumsstand'})
            d1 = json.loads((st / '2026-11-25T0654.json').read_text())
            self.assertEqual(d1['eintraege'], vorher, 'gegenläufige Einträge unverändert')
            self.assertEqual(len(d1['gleichlaeufig_nachgetragen']['commit']), 40)
            self.assertEqual(ft.gleichlaeufig_nachtragen(st, repo), {'2026-11-26T0609.json': 'kein Commit mit diesem Universumsstand'}, 'idempotent')


if __name__ == '__main__':
    unittest.main()
